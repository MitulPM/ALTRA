#!/usr/bin/env python3
"""Independent NumPy scalar math oracle for actual pinned TinyStories Q8_0."""
import os
for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):os.environ[key]="1"
import argparse,hashlib,json,math,struct,subprocess,tempfile,shutil
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
LOGIT_ABS_LIMIT=.005
LAYER_ABS_LIMIT=.003
LOGPROB_ABS_LIMIT=.005
def hs(v):return hashlib.sha256(v).hexdigest()
def tensor(raw,base,t):
    dims,typ,off=t;n=math.prod(dims);off+=base
    if typ==0:return np.frombuffer(raw,dtype="<f4",count=n,offset=off).copy().reshape(dims[::-1])
    assert typ==8 and n%32==0
    blocks=np.frombuffer(raw,np.uint8,count=n//32*34,offset=off).reshape(-1,34)
    scale=np.ascontiguousarray(blocks[:,:2]).view("<f2").astype(np.float32)
    return (blocks[:,2:].view(np.int8).astype(np.float32)*scale).reshape(dims[::-1])
def oracle(W,ids):
    K=np.zeros((6,128,6,48),np.float32);V=K.copy()
    def norm(x,w):return x/np.sqrt(np.mean(x*x,dtype=np.float32)+np.float32(1e-5))*w
    def rot(z,pos):
        q=z.reshape(6,48).copy()
        theta=np.float32(pos)/np.power(np.float32(10000),np.arange(24,dtype=np.float32)/24)
        c,s=np.cos(theta),np.sin(theta);a=q[:,::2].copy();b=q[:,1::2].copy()
        q[:,::2]=a*c-b*s;q[:,1::2]=a*s+b*c;return q
    outputs=[]
    for pos,tok in enumerate(ids[:-1]):
        x=W["token_embd.weight"][tok].copy();acts=[x.copy()]
        for layer in range(6):
            p=f"blk.{layer}.";z=norm(x,W[p+"attn_norm.weight"])
            q=rot(W[p+"attn_q.weight"]@z,pos);K[layer,pos]=rot(W[p+"attn_k.weight"]@z,pos);V[layer,pos]=(W[p+"attn_v.weight"]@z).reshape(6,48)
            sc=np.einsum("hd,thd->th",q,K[layer,:pos+1])
            sc/=np.sqrt(np.float32(48));a=np.exp(sc-sc.max(0));a/=a.sum(0)
            y=np.einsum("th,thd->hd",a,V[layer,:pos+1]).reshape(288)
            x+=W[p+"attn_output.weight"]@y
            z=norm(x,W[p+"ffn_norm.weight"]);g=W[p+"ffn_gate.weight"]@z;u=W[p+"ffn_up.weight"]@z
            x+=W[p+"ffn_down.weight"]@(g/(1+np.exp(-g))*u)
            acts.append(x.copy())
        final=norm(x,W["output_norm.weight"]);acts.append(final.copy())
        outputs.append((W["output.weight"]@final,acts))
    return outputs
def metric_prob(v,target):
    x=v.astype(np.float64);high=x.max();z=high+np.log(np.exp(x-high).sum())
    rank=1+int(np.count_nonzero((x>x[target])|((x==x[target])&(np.arange(len(x))<target))))
    lp=float(x[target]-z)
    return rank,lp,z
def exact_vec(obj,hex_field,count,hash_field):
    raw=bytes.fromhex(obj[hex_field]);assert len(raw)==count*4 and hs(raw)==obj[hash_field]
    return np.frombuffer(raw,dtype="<f4").copy()
def main():
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("tiny",type=Path)
    a=p.parse_args();b=a.binary.resolve();m=a.tiny.resolve();raw=m.read_bytes();assert hs(raw)==SHA
    md,ts,_,_,base,_=parse(raw);kind,value,*_=md["tokenizer.ggml.tokens"]
    assert kind==9 and struct.unpack_from("<IQ",value)==(8,32000)
    vocab_sha=hs(value);W={k:tensor(raw,base,v) for k,v in ts.items()}
    def call(*args,ok=True):
        r=subprocess.run([str(b),"reference-score",*map(str,args)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(r.returncode,r.stdout[:300],r.stderr[:300])
        if not ok:assert not r.stdout
        return r.stdout
    cases=[[1,9038,2501,263],[1,306,1724,5]]
    checks=[];all_top_exact=True;all_oracle_ranks_exact=True
    for ids in cases:
        data=call(m,SHA,8,"full",*ids);doc=json.loads(data)
        assert data==call(m,SHA,8,"full",*ids)
        summary=json.loads(call(m,SHA,8,"summary",*ids))
        assert doc["artifact_sha256"]==SHA and doc["vocabulary_count"]==32000 and doc["vocabulary_metadata_value_sha256"]==vocab_sha
        assert doc["teacher_forced"] and not doc["numeric_comparison_performed"] and not doc["quality_gate_passed"] and doc["full_logits_exported"]
        assert not summary["full_logits_exported"] and len(doc["positions"])==len(ids)-1
        refs=oracle(W,ids);nll=[]
        for i,(row,(ref,acts)) in enumerate(zip(doc["positions"],refs)):
            tgt=ids[i+1];assert row["position"]==i+1 and row["input_id"]==ids[i] and row["target_id"]==tgt
            native=exact_vec(row,"logits_f32le_hex",32000,"logits_f32le_sha256")
            assert np.isfinite(native).all()
            nr,nlp,nz=metric_prob(native,tgt);rr,rlp,rz=metric_prob(ref,tgt)
            assert row["target_rank"]==nr and abs(row["target_log_probability"]-nlp)<1e-8
            assert math.isclose(row["target_probability"],math.exp(nlp),abs_tol=1e-10,rel_tol=1e-7)
            assert math.isclose(row["target_logit"],float(native[tgt]),rel_tol=1e-7,abs_tol=1e-6)
            ni=np.lexsort((np.arange(32000),-native))[:8];ri=np.lexsort((np.arange(32000),-ref))[:8]
            assert [r["id"] for r in row["top_k"]]==ni.tolist() and row["greedy_id"]==int(ni[0])
            for r in row["top_k"]:
                j=r["id"];lp=float(native[j])-nz
                assert math.isclose(r["logit"],float(native[j]),rel_tol=1e-7,abs_tol=1e-6)
                assert abs(r["log_probability"]-lp)<1e-8
                assert math.isclose(r["probability"],math.exp(lp),abs_tol=1e-10,rel_tol=1e-7)
            max_logit=float(np.max(np.abs(native-ref)));assert max_logit<=LOGIT_ABS_LIMIT
            lpe=abs(nlp-rlp);assert lpe<=LOGPROB_ABS_LIMIT
            stages=["embedding"]+[f"layer-{j}-post-ffn-residual" for j in range(6)]+["final-norm"]
            assert [r["stage"] for r in row["activations"]]==stages
            assert len({r["f32le_sha256"] for r in row["activations"]})==8
            layer_err=[]
            for r,v in zip(row["activations"],acts):
                x=exact_vec(r,"f32le_hex",288,"f32le_sha256")
                err=float(np.max(np.abs(x-v)));assert err<=LAYER_ABS_LIMIT
                layer_err.append(err)
            sr=dict(summary["positions"][i]);assert sr.pop("logits_f32le_hex") is None
            rrw=dict(row);rrw.pop("logits_f32le_hex");assert sr==rrw
            nll.append(-nlp)
            checks.append({"input_id":ids[i],"target_id":tgt,"raw_logits_compared":32000,"max_logit_absolute_error":max_logit,"logit_rmse":float(np.sqrt(np.mean((native.astype(np.float64)-ref.astype(np.float64))**2))),"target_logprob_absolute_error":lpe,"native_rank":nr,"numpy_rank":rr,"top8_exact":ni.tolist()==ri.tolist(),"max_activation_errors":dict(zip(stages,layer_err))})
            all_top_exact &= ni.tolist()==ri.tolist();all_oracle_ranks_exact &= nr==rr
        assert abs(doc["mean_nll"]-float(np.mean(nll)))<1e-8 and math.isclose(doc["perplexity"],math.exp(float(np.mean(nll))),rel_tol=1e-7)
        for i,row in enumerate(doc["positions"]):
            ordinary=subprocess.run([str(b),"run-ids",str(m),"1",*map(str,ids[:i+1])],capture_output=True,timeout=120)
            assert ordinary.returncode==0 and ordinary.stdout==f'{row["greedy_id"]}\n'.encode(),(ordinary.returncode,ordinary.stderr[:500],ordinary.stdout)
    low=json.loads(call(m,SHA,1,"summary",1,9038))["positions"][0]
    high=json.loads(call(m,SHA,32,"summary",1,9038))["positions"][0]
    assert len(low["top_k"])==1 and len(high["top_k"])==32 and low["top_k"][0]==high["top_k"][0]
    assert low["logits_f32le_sha256"]==high["logits_f32le_sha256"]
    for args in [(m,"0"*64,8,"full",1,2),(m,SHA,0,"full",1,2),(m,SHA,33,"full",1,2),(m,SHA,8,"bad",1,2),(m,SHA,8,"full",1),(m,SHA,8,"full",1,32000),(m,SHA,8,"full",*range(10))]:call(*args,ok=False)
    with tempfile.TemporaryDirectory() as td:
        wrong=Path(td)/"mutated.gguf";shutil.copyfile(m,wrong)
        with wrong.open("r+b") as f:f.seek(-1,2);v=f.read(1);f.seek(-1,2);f.write(bytes([v[0]^1]))
        call(wrong,SHA,8,"full",1,2,ok=False)
    assert hs(m.read_bytes())==SHA
    print(json.dumps({"status":"pass","binary_sha256":hs(b.read_bytes()),"artifact_sha256":SHA,"vocabulary_metadata_value_sha256":vocab_sha,"vocabulary_count":32000,"positions":checks,"all_top8_exact":all_top_exact,"all_oracle_ranks_exact":all_oracle_ranks_exact,"limits":{"logit_max_abs":LOGIT_ABS_LIMIT,"layer_max_abs":LAYER_ABS_LIMIT,"target_logprob_abs":LOGPROB_ABS_LIMIT},"deterministic_repeat_exact":True,"ordinary_scalar_greedy_exact":True,"summary_full_fingerprints_equal":True,"negative_cases":8,"valid_top_k_boundaries":[1,32],"original_unchanged":True,"quality_gate_claim":False}))
if __name__=="__main__":main()
