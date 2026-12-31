"""Exact b13368 Q4_K_M upstream singleton-ranked container graph proof."""
import argparse, hashlib, json, os, subprocess, tempfile, struct, math
from pathlib import Path
from verify_gguf_defensive_admission import parse
p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--tiny',type=Path,required=True);p.add_argument('--reference-quantize',type=Path,required=True);a=p.parse_args()
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def sha(b):return hashlib.sha256(b).hexdigest()
def call(*args,ok=True,env=None):
    r=subprocess.run(list(map(str,args)),capture_output=True,timeout=180,env=env)
    assert (r.returncode==0)==ok,(args,r.returncode,r.stderr[-1000:])
    if not ok:assert not r.stdout
    return r.stdout
raw=a.tiny.read_bytes();assert sha(raw)==SHA
types={0:(1,4),6:(32,22),8:(32,34),12:(256,144),14:(256,210)}
def mutate_shape(raw,name,new_dims):
    _,ts,table,_,_,_=parse(raw);out=bytearray(raw);pos=table
    for t in ts:
        n=struct.unpack_from('<Q',raw,pos)[0];pos+=8
        actual=raw[pos:pos+n].decode();pos+=n
        rank=struct.unpack_from('<I',raw,pos)[0];pos+=4
        if actual==name:
            assert rank==len(new_dims) and math.prod(ts[t][0])==math.prod(new_dims)
            struct.pack_into('<'+'Q'*rank,out,pos,*new_dims)
            return bytes(out)
        pos+=rank*8+4+8
    raise AssertionError(name)
with tempfile.TemporaryDirectory() as d:
    d=Path(d);native=d/'native.gguf';reference=d/'reference.gguf';recipe='llama.cpp-b13368-Q4_K_M-tiny'
    env=dict(os.environ,LD_LIBRARY_PATH=str(a.reference_quantize.parent))
    call(a.reference_quantize,'--allow-requantize',a.tiny,reference,'Q4_K_M',1,env=env)
    call(a.binary,'quantize-mixed',a.tiny,native,SHA,'allow-lossy',recipe)
    nr,rr=native.read_bytes(),reference.read_bytes()
    _,nt,_,_,nb,_=parse(nr);_,rt,_,_,rb,_=parse(rr)
    padded=0
    for name,(dims,code,off) in nt.items():
        rd,rc,ro=rt[name];assert rc==code and rd[:len(dims)]==dims and all(x==1 for x in rd[len(dims):])
        if rd!=dims:padded+=1
        block,size=types[code];n=math.prod(dims)//block*size
        assert nr[nb+off:nb+off+n]==rr[rb+ro:rb+ro+n]
    assert padded==57  # all upstream descriptors have explicit singleton tails
    ids=[];logits=[]
    for model in [native,reference]:
        ids.append(call(a.binary,'llama-run-ids',model,16,2,'scalar',1,306,1724))
        logits.append(call(a.binary,'llama-score-ids',model,16,'scalar',1,306,1724))
    assert ids[0]==ids[1]==b'471\n278\n'
    assert logits[0]==logits[1] and len(logits[0].splitlines())==32000
    assert sha(reference.read_bytes())==sha(rr) and sha(native.read_bytes())==sha(nr)
    # Same total element count, byte lengths, raw offsets and supported dtype:
    # structurally legal yet role-incompatible non-singleton rearrangements.
    for name,dims in [('token_embd.weight',(288,1,32000,1)),('blk.0.attn_q.weight',(288,1,288,1)),('output_norm.weight',(144,2,1,1))]:
        bad=d/'invalid.gguf';changed=mutate_shape(rr,name,dims);bad.write_bytes(changed)
        assert parse(changed)[1][name][0]==dims
        call(a.binary,'inspect-gguf',bad)
        call(a.binary,'llama-run-ids',bad,16,2,'scalar',1,306,1724,ok=False)
    print(json.dumps({'binary_sha256':sha(a.binary.read_bytes()),'source_sha256':SHA,'official_output_sha256':sha(rr),'native_output_sha256':sha(nr),'exact_packed_tensors':57,'upstream_padded_descriptors':padded,'native_and_official_same_32000_logits_bytes':True,'native_and_official_tokens':[471,278],'nonlogical_shape_refusals':3,'raw_descriptors_preserved':True},indent=2))
