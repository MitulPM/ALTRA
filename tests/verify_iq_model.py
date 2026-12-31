#!/usr/bin/env python3
"""Independent actual activation-weighted IQ packing and native Llama graph proof.

Official pinned GGML quantize_chunk is external test oracle ONLY; no ALTRA IQ
encoder is claimed. Genuine measured model FFN-down activation second moments
supply importance vectors; derived quantizations are not publisher artifacts.
"""
import argparse, hashlib, json, struct
from pathlib import Path
import subprocess, tempfile, time
from verify_whole_model_quantization import (TINY,FORMATS,sha,read,decoder,independent_logits,C,np)
from verify_gguf_defensive_admission import parse,enc
EXTRA={19:(256,50,"iq1_s"),29:(256,56,"iq1_m"),16:(256,66,"iq2_xxs"),17:(256,74,"iq2_xs"),
       22:(256,82,"iq2_s"),18:(256,98,"iq3_xxs"),21:(256,110,"iq3_s"),20:(32,18,"iq4_nl"),23:(256,136,"iq4_xs")}
FORMATS.update(EXTRA)
CALIBRATION=[1,9038,2501,263,931,29892,727,471]

def activation_moments(W,prompt):
    """Independent forward using actual source Q8 values; capture real gate
    activation passed to each FFN-down projection, sum squared values."""
    K=np.zeros((6,128,6,48),np.float32);V=K.copy();pos=0
    moments=np.zeros((6,768),np.float64)
    def norm(x,w):return x/np.sqrt(np.mean(x*x)+np.float32(1e-5))*w
    def rot(z):
        q=z.reshape(6,48).copy();theta=np.float32(pos)/np.power(np.float32(10000),np.arange(24,dtype=np.float32)/24)
        c,s=np.cos(theta),np.sin(theta);a=q[:,::2].copy();b=q[:,1::2].copy()
        q[:,::2]=a*c-b*s;q[:,1::2]=a*s+b*c;return q
    for tok in prompt:
        x=W["token_embd.weight"][tok].copy()
        for layer in range(6):
            p=f"blk.{layer}.";z=norm(x,W[p+"attn_norm.weight"])
            q=rot(W[p+"attn_q.weight"]@z);K[layer,pos]=rot(W[p+"attn_k.weight"]@z);V[layer,pos]=(W[p+"attn_v.weight"]@z).reshape(6,48)
            score=np.einsum("hd,thd->th",q,K[layer,:pos+1])/np.sqrt(np.float32(48))
            a=np.exp(score-score.max(0));a/=a.sum(0)
            y=np.einsum("th,thd->hd",a,V[layer,:pos+1]).reshape(288)
            x+=W[p+"attn_output.weight"]@y
            z=norm(x,W[p+"ffn_norm.weight"]);g=W[p+"ffn_gate.weight"]@z;u=W[p+"ffn_up.weight"]@z
            a=g/(1+np.exp(-g))*u;moments[layer]+=a.astype(np.float64)**2
            x+=W[p+"ffn_down.weight"]@a
        pos+=1
    assert np.isfinite(moments).all()
    return moments/len(prompt)

def importance(moments):
    # Actual squared activation mean, strictly positive floor and normalized
    # per layer to avoid invalid zero/nonfinite importance.
    mean=moments.mean();assert mean>0
    return (np.maximum(moments,mean*1.e-6)/mean).astype(np.float32)

def pack(lib,code,vals,weights):
    cols=vals.shape[1];rows=vals.shape[0];el,by,_=EXTRA[code]
    raw=np.ascontiguousarray(vals,dtype=np.float32);w=np.ascontiguousarray(weights,dtype=np.float32)
    assert w.shape==(cols,) and np.isfinite(w).all() and (w>0).all() and cols%el==0
    out=np.empty(rows*cols//el*by,np.uint8)
    n=lib.ggml_quantize_chunk(code,raw.ctypes.data,out.ctypes.data,0,rows,cols,w.ctypes.data)
    assert n==out.nbytes
    return out.tobytes()

def derive(path,raw,md,ts,base,align,packed,code):
    keep=[k for k in md if k!="general.file_type"]
    header=b"GGUF"+struct.pack("<IQQ",3,len(ts),len(keep))+b"".join(raw[md[k][2]:md[k][3]] for k in keep)
    items=[];offset=0
    for name,(dims,c,_) in ts.items():
        data=packed.get(name)
        if data is None:data=read(raw,ts,base,name)
        else:c=code
        off=(offset+align-1)//align*align
        header+=enc(8,name)+struct.pack("<I",len(dims))+b"".join(struct.pack("<Q",x) for x in dims)+struct.pack("<IQ",c,off)
        items.append((off,data));offset=off+len(data)
    header+=bytes((-len(header))%align)
    with path.open("wb") as f:
        f.write(header);at=0
        for off,data in items:f.write(bytes(off-at));f.write(data);at=off+len(data)
        f.write(bytes((-at)%align))

def verify(binary,tiny,reference,reference_sha):
    assert sha(tiny)==TINY and sha(reference)==reference_sha
    lib=C.CDLL(str(reference))
    for f,restype in [("ggml_type_name",C.c_char_p),("ggml_type_size",C.c_size_t),("ggml_blck_size",C.c_int64),("ggml_quantize_requires_imatrix",C.c_bool)]:
        fn=getattr(lib,f);fn.argtypes=[C.c_int];fn.restype=restype
    lib.ggml_quantize_chunk.argtypes=[C.c_int,C.c_void_p,C.c_void_p,C.c_int64,C.c_int64,C.c_int64,C.c_void_p]
    lib.ggml_quantize_chunk.restype=C.c_size_t;lib.ggml_quantize_free.argtypes=[];lib.ggml_quantize_free.restype=None
    for c,(el,by,name) in EXTRA.items():
        assert lib.ggml_type_name(c).decode()==name and lib.ggml_type_size(c)==by and lib.ggml_blck_size(c)==el
    raw=tiny.read_bytes();md,ts,_,_,base,align=parse(raw)
    roles=[f"blk.{i}.ffn_down.weight" for i in range(6)]
    assert all(ts[n][0]==(768,288) for n in roles)
    W={n:decoder(lib,c,dims,read(raw,ts,base,n)) for n,(dims,c,_) in ts.items()}
    moments=activation_moments(W,CALIBRATION)
    weights={n:importance(moments[i]) for i,n in enumerate(roles)}
    imp_sha=hashlib.sha256(b"".join(weights[n].astype("<f4").tobytes() for n in roles)).hexdigest()
    def invoke(*args,ok=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=180)
        if ok:assert p.returncode==0,(args[0],p.returncode,p.stderr[-800:])
        else:assert p.returncode!=0 and not p.stdout,(args[0],p.returncode,p.stdout[-200:])
        return p
    results=[];refusals=[];prompt=[1,9038,2501]
    registry={r["code"]:r for r in json.loads(invoke("quant-formats").stdout)["codes"]}
    assert all(registry[c]["scoped_graph_role"]=="llama-ffn-down-reference-only" for c in EXTRA)
    with tempfile.TemporaryDirectory(prefix="altra-iq-model-") as work:
        d=Path(work);candidate=d/"mixed.gguf"
        for code,(_,_,name) in EXTRA.items():
            try:
                start=time.monotonic()
                # Actual pinned official importance-aware pack of each full
                # selected tensor, not synthesized codebook bytes.
                packed={n:pack(lib,code,W[n],weights[n]) for n in roles}
                elapsed=time.monotonic()-start
                # Record causal weighted effect against an explicit flat
                # importance comparator for at least one genuine source row.
                flat=pack(lib,code,W[roles[0]][:1],np.ones(768,np.float32))
                weighted=pack(lib,code,W[roles[0]][:1],weights[roles[0]])
                # Official pack should be deterministic for exact same inputs.
                assert weighted==packed[roles[0]][:len(weighted)]
                derive(candidate,raw,md,ts,base,align,packed,code)
            finally:lib.ggml_quantize_free()
            dst=candidate.read_bytes();_,dt,_,_,db,_=parse(dst);digest=sha(candidate)
            proof=json.loads(invoke("quant-tensor-proof",candidate,digest,*roles).stdout)
            assert proof["model_sha256"]==digest and proof["finite_fp32_canonical_zero"] and not proof["whole_model_validated"]
            verified={x["name"]:x for x in proof["tensors"]};assert len(verified)==6
            expectedW=W.copy();rows=0
            for n,(dims,c,_) in ts.items():
                got=read(dst,dt,db,n);assert dt[n][0]==dims
                if n in roles:
                    assert dt[n][1]==code and got==packed[n]
                    expectedW[n]=decoder(lib,code,dims,got);canonical=expectedW[n].copy();canonical[canonical==0]=0
                    r=verified[n];assert r["type_code"]==code and r["rows"]==288 and r["columns"]==768
                    assert r["packed_sha256"]==hashlib.sha256(got).hexdigest()
                    assert r["decoded_f32_sha256"]==hashlib.sha256(canonical.astype("<f4").tobytes()).hexdigest(),(code,n,"native decoder disagrees")
                    rows+=r["rows"]
                else:assert dt[n][1]==c and got==read(raw,ts,base,n)
            want,ids=independent_logits(expectedW,prompt)
            scores=[x.split() for x in invoke("llama-score-ids",candidate,32,"scalar",*prompt).stdout.splitlines()]
            assert len(scores)==32000 and [int(x[0]) for x in scores]==list(range(32000))
            actual=np.array([float(x[1]) for x in scores],np.float32)
            delta=float(np.max(np.abs(want-actual)));assert np.isfinite(actual).all() and delta<0.003,(code,delta)
            actual_ids=list(map(int,invoke("llama-run-ids",candidate,32,2,"scalar",*prompt).stdout.split()))
            assert actual_ids==ids
            invoke("llama-run-ids",candidate,32,2,"q8a",*prompt,ok=False);refusals.append(f"specialized-q8-{code}")
            results.append({"code":code,"type":name,"official_requires_imatrix":bool(lib.ggml_quantize_requires_imatrix(code)),"actual_importance_used":True,
                            "first_row_weighted_differs_from_flat":weighted!=flat,"rows":rows,"decoded_elements":rows*768,"model_sha256":digest,
                            "whole_model_logit_count":32000,"max_abs_logit_error":delta,"ids":actual_ids,"all_decoded_digests_match":True,"all_other_tensors_exact":True})
            candidate.unlink();assert sha(tiny)==TINY
        # IQ4_NL 32-element block is shape-compatible with attention, still
        # refused by the scoped FFN-down graph-role admission contract.
        c=20;n="blk.0.attn_q.weight"
        try:block=pack(lib,c,W[n],np.ones(288,np.float32))
        finally:lib.ggml_quantize_free()
        derive(candidate,raw,md,ts,base,align,{n:block},c);invoke("llama-run-ids",candidate,32,2,"scalar",*prompt,ok=False);candidate.unlink();refusals.append("attention-role")
    assert sha(tiny)==TINY and any(r["first_row_weighted_differs_from_flat"] for r in results)
    return {"schema":1,"source_sha256":TINY,"reference_sha256":reference_sha,"calibration_raw_ids_sha256":hashlib.sha256(struct.pack("<"+"I"*len(CALIBRATION),*CALIBRATION)).hexdigest(),
            "actual_activation_samples":len(CALIBRATION),"importance_sha256":imp_sha,"formats":results,"refusals":refusals,"original_unchanged":True,
            "scope":"native CPU scoped derived IQ Llama FFN-down execution; importance-aware encoder is independent official test reference, not native encoder/recipe or publisher IQ checkpoint"}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("altra","tiny","reference-library"):p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--reference-sha",required=True);a=p.parse_args()
    print(json.dumps(verify(a.altra.resolve(),a.tiny.resolve(),a.reference_library.resolve(),a.reference_sha),indent=2))
