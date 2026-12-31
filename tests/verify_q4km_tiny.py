import argparse,hashlib,json,os,subprocess,tempfile,math
from pathlib import Path
from verify_gguf_defensive_admission import parse
p=argparse.ArgumentParser()
p.add_argument('--altra',type=Path,required=True);p.add_argument('--tiny',type=Path,required=True);p.add_argument('--reference-quantize',type=Path,required=True)
a=p.parse_args();sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';recipe='llama.cpp-b13368-Q4_K_M-tiny'
raw=a.tiny.read_bytes();assert hashlib.sha256(raw).hexdigest()==sha
def call(*args,ok=True,env=None):
    q=subprocess.run(list(map(str,args)),capture_output=True,timeout=180,env=env)
    assert (q.returncode==0)==ok,(args,q.stderr[-1000:])
    return q
types={0:(1,4),6:(32,22),8:(32,34),12:(256,144),14:(256,210)}
_,old,_,_,oldbase,_=parse(raw)
with tempfile.TemporaryDirectory() as d:
    local=Path(d)/'native.gguf'; ref=Path(d)/'reference.gguf'
    env=dict(os.environ,LD_LIBRARY_PATH=str(a.reference_quantize.parent))
    plan=json.loads(call(a.altra,'quantize-mixed-plan',a.tiny,sha,'allow-lossy',recipe).stdout)
    assert plan['changed_tensors']==41 and not plan['payload_written']
    call(a.reference_quantize,'--allow-requantize',a.tiny,ref,'Q4_K_M',1,env=env)
    receipt=json.loads(call(a.altra,'quantize-mixed',a.tiny,local,sha,'allow-lossy',recipe).stdout)
    assert receipt['changed_tensors']==41 and receipt['recipe_sha256']==plan['recipe_sha256']
    native,official=local.read_bytes(),ref.read_bytes(); _,nt,_,_,nb,_=parse(native);_,rt,_,_,rb,_=parse(official)
    assert nt.keys()==rt.keys()==old.keys()
    same=0;mismatches=[];rank_padding=[]
    for name,(dims,code,offset) in nt.items():
        # Upstream writer serializes rank-4 singleton tails; native converter preserves source rank.
        rdims,rcode,_=rt[name]
        assert rcode==code and rdims[:len(dims)]==dims and all(n==1 for n in rdims[len(dims):]),(name,rt[name][:2],(dims,code))
        if rdims!=dims:rank_padding.append(name)
        n=math.prod(dims);block,size=types[code];length=n//block*size
        a0=native[nb+offset:nb+offset+length];b0=official[rb+rt[name][2]:rb+rt[name][2]+length]
        if a0!=b0:mismatches.append(name)
        else:same+=1
        if old[name][1]==code:assert a0==raw[oldbase+old[name][2]:oldbase+old[name][2]+length]
    assert not mismatches,mismatches
    # S38 admits exact logical trailing-singleton role dimensions.
    padded_ids=call(a.altra,'llama-run-ids',ref,16,2,'scalar',1,306,1724)
    padded_score=call(a.altra,'llama-score-ids',ref,16,'scalar',1,306,1724)
    from verify_whole_model_quantization import decoder, independent_logits
    import ctypes as C
    import numpy as np
    libpath=a.reference_quantize.parent/'libggml-base.so'
    lib=C.CDLL(str(libpath))
    W={}
    for name,(dims,code,off) in nt.items():
        n=math.prod(dims);block,size=types[code];length=n//block*size
        W[name]=decoder(lib,code,dims,official[rb+rt[name][2]:rb+rt[name][2]+length])
    oracle,ids=independent_logits(W,[1,306,1724])
    r=call(a.altra,'llama-run-ids',local,16,2,'scalar',1,306,1724)
    native_ids=list(map(int,r.stdout.split()))
    assert native_ids==ids==list(map(int,padded_ids.stdout.split())) and len(ids)==2
    score=call(a.altra,'llama-score-ids',local,16,'scalar',1,306,1724)
    assert score.stdout==padded_score.stdout
    native_logits=np.array([float(line.split()[1]) for line in score.stdout.decode().splitlines()],dtype=np.float32)
    assert native_logits.shape==oracle.shape and np.isfinite(native_logits).all()
    err=float(np.max(np.abs(native_logits-oracle)))
    assert err<=.005,err
    call(a.altra,'quantize-mixed',a.tiny,Path(d)/'refused.gguf','0'*64,'allow-lossy',recipe,ok=False)
    call(a.altra,'quantize-mixed',a.tiny,Path(d)/'refused.gguf',sha,'allow-lossy','6:^token_embd.weight$',ok=False)
    print(json.dumps({'binary_sha256':hashlib.sha256(a.altra.read_bytes()).hexdigest(),'reference_quantizer_sha256':hashlib.sha256(a.reference_quantize.read_bytes()).hexdigest(),'reference_ggml_sha256':hashlib.sha256(libpath.read_bytes()).hexdigest(),'all_57_exact_packed_tensor_bytes':same,'changed_41':True,'upstream_singleton_rank_padding':rank_padding,'tokens':native_ids,'independent_logits_max_abs':err,'official_raw_rank_admitted_exact':True,'native_recipe_sha':receipt['recipe_sha256'],'source_unchanged':hashlib.sha256(a.tiny.read_bytes()).hexdigest()==sha,'scope':'exact Tiny, no imatrix, not UD or universal recipe'},indent=2))
