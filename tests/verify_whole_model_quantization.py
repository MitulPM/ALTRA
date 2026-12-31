#!/usr/bin/env python3
"""Independent full selected-row GGML reference comparison + real mixed-model inference.

The source is the locally pinned official TinyStories Q8_0 GGUF. The external
b13368 official GGML CPU reference library is used only in this test process.
It is never loaded by ALTRA. Q8_1 and Q8_K are activation/intermediate codecs,
not admitted GGUF model weight recipes. This is explicitly lossy re-quantization
of an already quantized source, not a quality-equivalence or benchmark claim.
"""
import argparse, ctypes as C, hashlib, json, math, os
from pathlib import Path
import subprocess, tempfile
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
os.environ.setdefault("OMP_NUM_THREADS","1")
import numpy as np
from verify_gguf_defensive_admission import parse

TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
# Exact element/byte layout from pinned GGML wire formats.
FORMATS={0:(1,4,"f32"),2:(32,18,"q4_0"),3:(32,20,"q4_1"),6:(32,22,"q5_0"),7:(32,24,"q5_1"),
         8:(32,34,"q8_0"),9:(32,36,"q8_1"),10:(256,84,"q2_K"),11:(256,110,"q3_K"),
         12:(256,144,"q4_K"),13:(256,176,"q5_K"),14:(256,210,"q6_K"),15:(256,292,"q8_K")}
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def h(x):return hashlib.sha256(x).hexdigest()
def size(dims,code):
    el,by,_=FORMATS[code];assert dims[0]%el==0
    return math.prod(dims)//el*by

def read(raw,ts,base,name):
    dims,code,off=ts[name]
    return raw[base+off:base+off+size(dims,code)]

def decoder(lib,code,dims,packed):
    if code==0:return np.frombuffer(packed,dtype="<f4").reshape(tuple(reversed(dims))).copy()
    _,_,name=FORMATS[code]
    vals=np.empty(math.prod(dims),dtype=np.float32)
    raw=np.frombuffer(packed,dtype=np.uint8).copy()
    f=getattr(lib,"dequantize_row_"+name);f.argtypes=[C.c_void_p,C.c_void_p,C.c_int64];f.restype=None
    f(raw.ctypes.data,vals.ctypes.data,len(vals))
    assert np.isfinite(vals).all()
    return vals.reshape(tuple(reversed(dims)))

def encoder(lib,code,vals):
    n=vals.size;el,by,name=FORMATS[code];assert n%el==0
    vals=np.ascontiguousarray(vals,dtype=np.float32)
    out=np.empty(n//el*by,dtype=np.uint8)
    f=getattr(lib,"quantize_row_"+name+"_ref");f.argtypes=[C.c_void_p,C.c_void_p,C.c_int64];f.restype=None
    f(vals.ctypes.data,out.ctypes.data,n)
    return out.tobytes()

def independent_logits(W,prompt):
    # Independent NumPy forward of this exact supported Llama shape; all
    # tensors decoded by pinned GGML reference (F32 norms directly).
    K=np.zeros((6,128,6,48),np.float32);V=K.copy();pos=0
    def norm(x,w):return x/np.sqrt(np.mean(x*x)+np.float32(1e-5))*w
    def rot(z):
        q=z.reshape(6,48).copy();theta=np.float32(pos)/np.power(np.float32(10000),np.arange(24,dtype=np.float32)/24)
        c,s=np.cos(theta),np.sin(theta);a=q[:,::2].copy();b=q[:,1::2].copy()
        q[:,::2]=a*c-b*s;q[:,1::2]=a*s+b*c;return q
    def forward(tok):
        nonlocal pos
        x=W["token_embd.weight"][tok].copy()
        for layer in range(6):
            p=f"blk.{layer}.";z=norm(x,W[p+"attn_norm.weight"])
            q=rot(W[p+"attn_q.weight"]@z);K[layer,pos]=rot(W[p+"attn_k.weight"]@z);V[layer,pos]=(W[p+"attn_v.weight"]@z).reshape(6,48)
            score=np.einsum("hd,thd->th",q,K[layer,:pos+1])/np.sqrt(np.float32(48))
            a=np.exp(score-score.max(0));a/=a.sum(0)
            y=np.einsum("th,thd->hd",a,V[layer,:pos+1]).reshape(288)
            x+=W[p+"attn_output.weight"]@y
            z=norm(x,W[p+"ffn_norm.weight"]);g=W[p+"ffn_gate.weight"]@z;u=W[p+"ffn_up.weight"]@z
            x+=W[p+"ffn_down.weight"]@(g/(1+np.exp(-g))*u)
        pos+=1
        return W["output.weight"]@norm(x,W["output_norm.weight"])
    logits=None
    for tok in prompt:logits=forward(tok)
    ids=[]
    for _ in range(2):
        nxt=int(np.argmax(logits));ids.append(nxt)
        if nxt==2:break
        first_logits=logits if len(ids)==1 else first_logits
        logits=forward(nxt)
    return first_logits if ids[0]!=2 else logits,ids

def verify(binary,tiny,reference,reference_sha):
    assert sha(tiny)==TINY and sha(reference)==reference_sha
    lib=C.CDLL(str(reference));raw=tiny.read_bytes()
    md,ts,_,_,base,_=parse(raw)
    assert len(ts)==57
    projected=[n for n,(dims,code,off) in ts.items() if code==8 and n.startswith("blk.") and len(dims)==2]
    downs=[n for n in projected if n.endswith(".ffn_down.weight")]
    assert len(downs)==6 and all(ts[n][0]==(768,288) for n in downs)
    # Full selected rows and actual entire graph, no one-block/sampled oracle.
    srcW={n:decoder(lib,code,dims,read(raw,ts,base,n)) for n,(dims,code,_) in ts.items()}
    def invoke(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=240)
        assert (r.returncode==0 if ok else r.returncode==2),(args[0],r.returncode,r.stderr[-600:],r.stdout[-200:])
        if not ok:assert not r.stdout
        return r
    results=[];prompt=[1,9038,2501]
    with tempfile.TemporaryDirectory(prefix="altra-mixed-quant-") as work:
        d=Path(work)
        for code in (2,3,6,7,10,11,12,13,14):
            # All six FFN-down roles; additionally all Q projection roles for
            # baseline 32-wide formats. Norm, embedding, output remain exact.
            names=downs+[n for n in projected if n.endswith(".attn_q.weight")] if code<10 else downs
            out=d/"candidate.gguf"
            receipt=json.loads(invoke("requantize-gguf",tiny,out,TINY,code,"allow-lossy",*names).stdout)
            assert receipt["output_sha256"]==sha(out) and receipt["changed_tensors"]==len(names) and receipt["preserved_tensors"]==57-len(names)
            assert receipt["output_verified"] and receipt["durable"] and not receipt["runtime_validated"] and not receipt["quality_validated"]
            dst=out.read_bytes();meta,td,_,_,b,_=parse(dst)
            assert set(td)==set(ts)
            assert meta["altra.requant.source_sha256"][0]==8
            W=srcW.copy();total=0;packed_hash=hashlib.sha256()
            for n,(dims,c,_) in ts.items():
                assert td[n][0]==dims
                actual=read(dst,td,b,n)
                if n in names:
                    expected=encoder(lib,code,srcW[n]);assert td[n][1]==code and len(expected)==len(actual)
                    assert expected==actual,(code,n,"native GGML packed-byte mismatch",next(i for i,(x,y) in enumerate(zip(expected,actual)) if x!=y))
                    W[n]=decoder(lib,code,dims,actual)
                    packed_hash.update(actual);total+=dims[1]
                else:assert td[n][1]==c and actual==read(raw,ts,base,n)
            want,expected_ids=independent_logits(W,prompt)
            score=invoke("llama-score-ids",out,32,"scalar",*prompt)
            lines=[x.split() for x in score.stdout.splitlines()]
            assert len(lines)==32000 and [int(x[0]) for x in lines]==list(range(32000))
            actual=np.array([float(x[1]) for x in lines],np.float32)
            error=float(np.max(np.abs(want-actual)))
            assert np.isfinite(actual).all() and error<0.003,(code,error)
            ids=list(map(int,invoke("llama-run-ids",out,32,2,"scalar",*prompt).stdout.split()))
            assert ids==expected_ids,(code,ids,expected_ids)
            results.append({"type":FORMATS[code][2],"code":code,"exact_packed_rows":total,"selected_tensors":names,"packed_sha256":packed_hash.hexdigest(),
                            "output_sha256":receipt["output_sha256"],"output_bytes":out.stat().st_size,"all_unchanged_tensors_exact":True,
                            "logits":len(actual),"max_abs_logit_error":error,"generation_ids":ids})
            out.unlink();assert sha(tiny)==TINY
        refusals=[]
        for code,role in [(10,"blk.0.attn_q.weight"),(10,"token_embd.weight"),(2,"blk.0.ffn_norm.weight"),(9,downs[0]),(15,downs[0])]:
            invoke("requantize-gguf",tiny,d/"refused.gguf",TINY,code,"allow-lossy",role,ok=False)
            assert not (d/"refused.gguf").exists();refusals.append([code,role])
        # The existing Q8_1/Q8_K row encoders are activation codecs only.
        # Compare real source rows independently against reference exact bytes.
        activation=[]
        for code in (9,15):
            row=srcW[downs[0]][0]
            r=invoke("quantize-row",code,*map(str,row))
            expected=encoder(lib,code,row)
            # quantize-row wire shape is hex; accept no loose parsing.
            obj=json.loads(r.stdout)
            assert bytes.fromhex(obj["payload_hex"])==expected
            activation.append({"code":code,"role":"intermediate row only","values":len(row),"exact_packed_sha256":h(expected)})
    assert sha(tiny)==TINY
    return {"schema":1,"source_sha256":TINY,"reference_library_sha256":reference_sha,"whole_model_targets":results,
            "activation_row_exact":activation,"refusals":refusals,"original_unchanged":True,
            "scope":"Derived mixed real TinyStories models, independent pinned GGML exact packed bytes and NumPy whole graph logits; CPU scalar, no GPU/backend/quality/speed claim"}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("altra","tiny","reference-library"):p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--reference-sha",required=True);a=p.parse_args()
    print(json.dumps(verify(a.altra.resolve(),a.tiny.resolve(),a.reference_library.resolve(),a.reference_sha),indent=2))
