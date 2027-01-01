#!/usr/bin/env python3
"""Actual Linux pre-map draft shape and unsupported-device/fallback refusal.

The shape control derives from exact publisher Tiny weights; no generation
or arbitrary model, no runtime dependency, no parent artifact mutation.
Inotify counts open/close pairs, independently separating the known single
header read from a subsequent model-file open. This is not syscall tracing
or a universal claim about OS mapping semantics.
"""
import argparse,ctypes,hashlib,json,os,platform,struct,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
IN_OPEN=0x20;IN_CLOSE_NOWRITE=0x10;IN_CLOSE_WRITE=0x8;IN_Q_OVERFLOW=0x4000
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(a):
    assert platform.system()=='Linux'
    B=a.binary.resolve(strict=True);M=a.target.resolve(strict=True)
    assert sha(M)==SHA
    h=sha(B); raw=M.read_bytes(); assert len(raw)==26671328
    md,ts,table,end,base,_=parse(raw);assert len(ts)==57
    role='output.weight';dims,code,offset=ts[role];assert dims==(288,32000) and code in (0,8)
    prefix=struct.pack('<Q',len(role))+role.encode()+struct.pack('<I',2)
    loc=raw.find(prefix,table,end);assert loc>=table and raw.find(prefix,loc+1,end)==-1
    pos=loc+len(prefix);assert struct.unpack_from('<QQ',raw,pos)==dims
    changed=bytearray(raw);struct.pack_into('<QQ',changed,pos,*reversed(dims))
    altered_md,altered_ts,_,_,altered_base,_=parse(changed)
    assert md==altered_md and base==altered_base and altered_ts[role]==(tuple(reversed(dims)),code,offset)
    assert all(ts[k]==altered_ts[k] for k in ts if k!=role) and changed[base:]==raw[base:]
    rows=[]
    with tempfile.TemporaryDirectory(prefix='altra-draft-shape-preflight-') as td:
        td=Path(td);target=td/'target.gguf';draft=td/'wrong-shape.gguf';target.write_bytes(raw);draft.write_bytes(changed)
        dsha=sha(draft);assert sha(target)==SHA and dsha!=SHA
        structural=subprocess.run([str(B),'inspect-gguf',str(draft)],capture_output=True,timeout=30)
        assert structural.returncode==0 and structural.stdout
        # Both files are exact private case copies. No unrelated process
        # should access them during this bounded observation.
        lib=ctypes.CDLL(None,use_errno=True)
        lib.inotify_add_watch.argtypes=(ctypes.c_int,ctypes.c_char_p,ctypes.c_uint32)
        f=lib.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC);assert f>=0
        w={}
        for name,p in [('target',target),('draft',draft)]:
            wd=lib.inotify_add_watch(f,os.fsencode(p),IN_OPEN|IN_CLOSE_NOWRITE|IN_CLOSE_WRITE);assert wd>=0
            w[wd]=name
        def witness(name,argv,reason,expected_counts):
            r=subprocess.run([str(B),*map(str,argv)],capture_output=True,timeout=30)
            assert r.returncode==2 and not r.stdout and reason in r.stderr,(name,r.returncode,r.stdout[:100],r.stderr[:400])
            events=[]
            while True:
                try: data=os.read(f,4096)
                except BlockingIOError: break
                at=0
                while at<len(data):
                    wd,mask,_,n=struct.unpack_from('iIII',data,at);at+=16+n
                    assert not mask&IN_Q_OVERFLOW and wd in w and not mask&IN_CLOSE_WRITE
                    events.append((w[wd],mask))
                assert at==len(data)
            counts={k:{'opens':sum(n==k and bool(m&IN_OPEN) for n,m in events),'read_closes':sum(n==k and bool(m&IN_CLOSE_NOWRITE) for n,m in events)} for k in ('target','draft')}
            assert all(counts[k]=={'opens':n,'read_closes':n} for k,n in expected_counts.items()),(name,counts,events)
            assert b'ALTRA draft-state ' not in r.stderr
            rows.append({'case':name,'exit':2,'stdout_bytes':0,'actual_file_events':counts,'stderr_sha256':hashlib.sha256(r.stderr).hexdigest(),'expected_fixed_diagnostic':reason.decode()})
        base=['generate','--model',target,'--sha256',SHA,'--context',128,'--max-tokens',1,'--spec-type','separate','--draft-model',draft,'--draft-sha256',dsha,'--draft-depth',1]
        ids=['--ids',1]
        direct=['tiny-draft-verify',target,SHA,draft,dsha,128,1,1,0,'cpu',1,'f32','q8-header-exact',1024**3,'refuse',1]
        try:
            for q in ('q8-header-exact','q8-tokenizer-exact','q4k-converted-ffn-down'):
                reason=b'converted-draft-header-before-model-map' if q.startswith('q4k-') else b'draft-shape-or-tokenizer-before-model-map'
                witness(q,base+['--draft-quant',q]+ids,reason,{'target':1,'draft':1})
            witness('ordinary-physical-gpu-refusal',base+['--draft-device','gpu']+ids,b'incompatible-draft-controls',{'target':0,'draft':0})
            changed_fallback=direct.copy();changed_fallback[14]='cpu'
            witness('explicit-nonrefuse-fallback',changed_fallback,b'manual-draft-constraints',{'target':0,'draft':0})
        finally:os.close(f)
        assert sha(target)==SHA and sha(draft)==dsha
    assert sha(M)==SHA and sha(B)==h
    return {'qualified':True,'source_revision':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'binary_sha256':h,'target_sha256':SHA,'shape_variant_sha256':dsha,'exact_structural_inspection_succeeded':True,'mutated_role':role,'expected_shape':list(dims),'actual_shape':list(reversed(dims)),'source_payload_unchanged':True,'source_artifacts_unchanged':True,'cases':rows,'no_native_generation_claimed':True,'physical_gpu_execution_claimed':False,'scope':'observed one header open/close per file, no second model load opening; exact source guard before map; no syscall-tracing claim'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('binary','target','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    result={'qualified':False}
    try:result=run(a)
    finally:
        with a.output.open('x') as f:json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
        print(json.dumps(result,sort_keys=True))
