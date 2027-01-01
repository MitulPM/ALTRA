#!/usr/bin/env python3
"""Independent full Tiny scalar graph with a positional causal key mask.
No model-quality, arbitrary mask, redaction, compressed KV, or GPU claim.
"""
import os
for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):os.environ[key]="1"
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
from verify_reference_score import tensor

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
LIMIT=.005 # unchanged independent full-Tiny-logit tolerance
def digest(raw):return hashlib.sha256(raw).hexdigest()
def oracle(W,prompt,mask,ctx,steps):
    # Dense independent key-index execution. Hidden positions keep their
    # original rotary index but do not appear in softmax or value reductions.
    K=np.zeros((6,ctx,6,48),np.float32);V=K.copy();pos=0
    def norm(x,w):return x/np.sqrt(np.mean(x*x,dtype=np.float32)+np.float32(1e-5))*w
    def rot(z):
        q=z.reshape(6,48).copy()
        angle=pos*np.power(10000.,-2*np.arange(24,dtype=np.float64)/48)
        c,s=np.cos(angle),np.sin(angle)
        a=q[:,::2].astype(np.float64);b=q[:,1::2].astype(np.float64)
        q[:,::2]=(a*c-b*s).astype(np.float32);q[:,1::2]=(a*s+b*c).astype(np.float32)
        return q
    def forward(tok):
        nonlocal pos
        x=W["token_embd.weight"][tok].copy()
        keys=[i for i in range(pos+1) if i>=len(mask) or mask[i]=="1"]
        for layer in range(6):
            p=f"blk.{layer}.";z=norm(x,W[p+"attn_norm.weight"])
            q=rot(W[p+"attn_q.weight"]@z);K[layer,pos]=rot(W[p+"attn_k.weight"]@z);V[layer,pos]=(W[p+"attn_v.weight"]@z).reshape(6,48)
            scores=np.einsum("hd,thd->th",q,K[layer,keys])/np.sqrt(np.float32(48))
            a=np.exp(scores-scores.max(0));a/=a.sum(0)
            y=np.einsum("th,thd->hd",a,V[layer,keys]).reshape(288)
            x+=W[p+"attn_output.weight"]@y
            z=norm(x,W[p+"ffn_norm.weight"]);g=W[p+"ffn_gate.weight"]@z;u=W[p+"ffn_up.weight"]@z
            x+=W[p+"ffn_down.weight"]@(g/(1+np.exp(-g))*u)
        pos+=1
        return W["output.weight"]@norm(x,W["output_norm.weight"])
    for tok in prompt:logits=forward(tok)
    first=logits.copy();ids=[]
    for i in range(steps):
        n=int(np.argmax(logits));ids.append(n)
        if n==2 or i+1==steps:break
        logits=forward(n)
    return first,ids,pos

def verify(binary,model):
    binary,model=(Path(p).resolve(strict=True) for p in (binary,model))
    raw=model.read_bytes();assert digest(raw)==SHA
    _,ts,_,_,base,_=parse(raw);W={k:tensor(raw,base,v) for k,v in ts.items()}
    bd=digest(binary.read_bytes())
    def invoke(*args,refuse=False):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=180)
        if refuse:assert r.returncode==2 and not r.stdout,(args[:6],r.returncode,r.stdout[:100],r.stderr[:600])
        else:assert r.returncode==0,(args[:6],r.returncode,r.stdout[:100],r.stderr[:600])
        return r.stdout
    def call(ids,mask,ctx,steps,refuse=False,path=model,sha=SHA):
        out=invoke("llama-masked-run",path,sha,ctx,steps,mask,*ids,refuse=refuse)
        return None if refuse else json.loads(out)
    cases=[]
    def check(ids,mask,ctx,steps):
        r=call(ids,mask,ctx,steps)
        logits,expected,pos=oracle(W,ids,mask,ctx,steps)
        data=bytes.fromhex(r["prompt_logits_f32le_hex"]);actual=np.frombuffer(data,dtype="<f4")
        assert digest(data)==r["prompt_logits_sha256"] and len(actual)==32000
        error=float(np.max(np.abs(actual-logits)))
        assert np.isfinite(actual).all() and error<=LIMIT,(mask,error)
        assert r["token_ids"]==expected and int(np.argmax(actual))==int(np.argmax(logits)),(mask,r["token_ids"],expected)
        assert r["mask_sha256"]==digest(mask.encode()) and r["prompt_key_mask"]==mask
        assert r["model_sha256"]==SHA and r["mode"]=="scalar" and r["K_precision"]==r["V_precision"]=="f32"
        assert r["context"]==ctx and r["committed_positions"]==pos
        assert r["pages"]==(pos+15)//16
        assert r["allocated_kv_payload_bytes"]==r["pages"]*6*288*16*8
        assert r["reserved_kv_payload_bytes"]==((ctx+15)//16)*6*288*16*8
        assert r["position_preserved"] and not any(r[k] for k in ("cache_export_supported","masked_values_removed_from_storage","privacy_redaction"))
        cases.append(dict(mask=mask,prompt=ids,context=ctx,steps=steps,actual_tokens=expected,
                          independent_max_logit_error=error,compared_logits=len(actual),committed_positions=pos,
                          actual_kv_bytes=r["allocated_kv_payload_bytes"],kv_sha256=r["raw_kv_sha256"]))
        return r
    ids=([1,306,1724]*6)[:17]
    full=check(ids,"1"*17,24,4)
    ordinary=invoke("llama-score-ids",model,24,"scalar",*ids)
    ordinary_vals=np.array([float(row.split()[1]) for row in ordinary.splitlines()],np.float32)
    actual=np.frombuffer(bytes.fromhex(full["prompt_logits_f32le_hex"]),dtype="<f4")
    assert np.array_equal(actual,ordinary_vals)
    assert full["token_ids"]==list(map(int,invoke("llama-run-ids",model,24,4,"scalar",*ids).split()))
    mask="10101"*3+"11"
    sparse=check(ids,mask,24,4)
    assert sparse["prompt_logits_sha256"]!=full["prompt_logits_sha256"]
    modified=ids.copy()
    for i in range(len(mask)):
        if mask[i]=="0":modified[i]=2501
    changed=check(modified,mask,24,4)
    # Changed hidden source content is still resident (not erased), but
    # cannot affect visible query output across any attention layer.
    assert changed["prompt_logits_f32le_hex"]==sparse["prompt_logits_f32le_hex"]
    assert changed["token_ids"]==sparse["token_ids"] and changed["raw_kv_sha256"]!=sparse["raw_kv_sha256"]
    assert call(ids,mask,24,4)==sparse # deterministic real cache payload replay
    check([1,306,1724],"110",8,4) # masked final query, still retains residual token
    check([1],"1",1,1)
    neg=[
        ([1,306],"01",8,1,model,SHA),([1,306],"00",8,1,model,SHA),
        ([1,306],"1",8,1,model,SHA),([1,306],"111",8,1,model,SHA),
        ([1,306],"1x",8,1,model,SHA),([1,306],"1é",8,1,model,SHA),
        ([1,32000],"11",8,1,model,SHA),([1,306],"11",1,1,model,SHA),
        ([1,306],"11",2,2,model,SHA),([1,306],"11",129,1,model,SHA),
        ([1,306],"11",8,17,model,SHA),([1,306],"11",8,0,model,SHA),
        ([1,306],"11",8,1,model,"0"*64),
    ]
    with tempfile.TemporaryDirectory() as d:
        fake=Path(d)/"fake.gguf"
        with fake.open("wb") as f:f.truncate(len(raw))
        symlink=Path(d)/"link.gguf";symlink.symlink_to(model)
        neg.extend([([1],"1",2,1,fake,SHA),([1],"1",2,1,symlink,SHA)])
        for prompt,m,c,s,p,h in neg:call(prompt,m,c,s,refuse=True,path=p,sha=h)
    assert digest(model.read_bytes())==SHA and digest(binary.read_bytes())==bd
    return dict(schema=1,binary_sha256=bd,model_sha256=SHA,independent_full_graph_cases=cases,
        independent_logit_error_limit=LIMIT,full_mask_default_exact=True,hidden_content_invariance_exact=True,
        hidden_content_still_resident=True,deterministic_raw_paged_state_exact=True,refusals=len(neg),
        original_model_and_binary_unchanged=True,cache_export_supported=False,privacy_redaction=False)
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
