import argparse,ctypes,hashlib,json,math,os,subprocess,tempfile
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
from verify_whole_model_quantization import decoder,FORMATS
p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--tiny',type=Path,required=True);p.add_argument('--reference-library',type=Path,required=True);p.add_argument('--qwen',type=Path);a=p.parse_args()
TINY='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';QWEN='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
lib=ctypes.CDLL(str(a.reference_library))
def hs(x):return hashlib.sha256(x).hexdigest()
def call(*args,ok=True):
    r=subprocess.run(list(map(str,args)),capture_output=True,timeout=300)
    assert (r.returncode==0)==ok,(args,r.returncode,r.stderr[-1200:])
    if not ok:assert not r.stdout
    return r.stdout
def check(path,expected):
    raw=path.read_bytes();assert hs(raw)==expected
    _,ts,_,_,base,_=parse(raw)
    doc=json.loads(call(a.binary,'llama-role-audit',path,expected,16))
    assert doc['tensor_count']==len(ts) and doc['all_required_roles_validated'] and not doc['physical_device_equivalence']
    count=0;roles=set()
    for t in doc['tensors']:
        name=t['name'];dims,code,off=ts[name];el,size,_=FORMATS[code];cols=dims[0];rows=math.prod(dims)//cols;stride=cols//el*size
        assert t['type_code']==code and t['raw_rank']==len(dims) and t['logical_cols']==cols and t['logical_rows']==rows and t['packed_row_bytes']==stride
        assert t['tensor_payload_bytes']==rows*stride
        assert [x['row'] for x in t['rows']]==([0] if rows==1 else [0,rows-1])
        roles.add(t['role'])
        for r in t['rows']:
            start=base+off+r['row']*stride;packed=raw[start:start+stride]
            values=decoder(lib,code,(cols,),packed).astype('<f4',copy=False);values[values==0]=0
            assert r['packed_sha256']==hs(packed) and r['decoded_f32_sha256']==hs(values.tobytes()),(name,r)
            count+=1
    assert len({t['name'] for t in doc['tensors']})==len(ts)
    assert hs(path.read_bytes())==expected
    return {'artifact_sha256':expected,'tensors':len(ts),'exact_rows':count,'roles':sorted(roles)}
results=[check(a.tiny,TINY)]
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp);mixed=d/'mixed.gguf'
    call(a.binary,'quantize-mixed',a.tiny,mixed,TINY,'allow-lossy','llama.cpp-b13368-Q4_K_M-tiny')
    results.append(check(mixed,hs(mixed.read_bytes())))
    raw=a.tiny.read_bytes()
    # Structurally legal tensor name replacements (identical wire length);
    # ordinary graph role compiler must not mistake them for known roles.
    for before,after in [(b'blk.0.ffn_gate.weight',b'blk.0.exp_gate.weight'),(b'blk.0.attn_q.weight',b'blk.0.proj_q.weight'),(b'blk.0.attn_norm.weight',b'blk.0.attn_scal.weight')]:
        assert len(before)==len(after)
        bad=d/'bad.gguf';changed=raw.replace(before,after,1);assert changed!=raw;bad.write_bytes(changed)
        call(a.binary,'inspect-gguf',bad)
        call(a.binary,'llama-role-audit',bad,hs(changed),16,ok=False)
    call(a.binary,'llama-role-audit',a.tiny,'0'*64,16,ok=False)
if a.qwen:results.append(check(a.qwen,QWEN))
print(json.dumps({'binary_sha256':hs(a.binary.read_bytes()),'reference_library_sha256':hs(a.reference_library.read_bytes()),'actual':results,'unsupported_role_refusals':3,'wrong_digest_refused':True,'scope':'admitted CPU decoder graph layouts; physical backend and actual MoE/projector support separate'},indent=2))
