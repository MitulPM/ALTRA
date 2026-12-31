#!/usr/bin/env python3
"""Actual pinned Tiny logits with deterministic disposable exact F32 LoRA adapters."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def sha_bytes(b):return hashlib.sha256(b).hexdigest()
def adapter(path,a,b,**changes):
    md={"schema":"altra-lora-v1","base_sha256":SHA,"target":"output.weight","rank":str(a.shape[0]),"alpha":"2",**changes}
    ar=a.astype("<f4").tobytes();br=b.astype("<f4").tobytes()
    h={"__metadata__":md,"output.lora_A.weight":{"dtype":"F32","shape":list(a.shape),"data_offsets":[0,len(ar)]},"output.lora_B.weight":{"dtype":"F32","shape":list(b.shape),"data_offsets":[len(ar),len(ar)+len(br)]}}
    raw=json.dumps(h,separators=(",",":")).encode();raw+=b" "*(-len(raw)%8);path.write_bytes(struct.pack("<Q",len(raw))+raw+ar+br)
    return {"path":str(path),"sha256":digest(path),"scale_bp":10000}
def verify(binary,model):
    assert digest(model)==SHA
    def native(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(args[:2],r.returncode,r.stdout[:200],r.stderr[-1000:])
        if not ok:assert not r.stdout;return
        return json.loads(r.stdout)
    def score(tokens):
        r=native("reference-score",model,SHA,1,"full",*tokens,0)["positions"][-1]
        logits=bytes.fromhex(r["logits_f32le_hex"]);hidden=bytes.fromhex(r["activations"][-1]["f32le_hex"])
        assert sha_bytes(logits)==r["logits_f32le_sha256"]
        return np.frombuffer(logits,dtype="<f4"),np.frombuffer(hidden,dtype="<f4")
    pre=[1,263];longer=[1,263,931]
    base={tuple(t):score(t) for t in [pre,longer]}
    with tempfile.TemporaryDirectory(prefix="altra-tiny-lora-") as d:
        d=Path(d);a1=(np.sin(np.arange(2*288,dtype=np.float64)*.37)*.08).astype(np.float32).reshape(2,288)
        b1=(np.cos(np.arange(32000*2,dtype=np.float64)*.11)*.21).astype(np.float32).reshape(32000,2);b1[17]=[4,-4]
        a2=(np.cos(np.arange(3*288,dtype=np.float64)*.19)*.11).astype(np.float32).reshape(3,288)
        b2=(np.sin(np.arange(32000*3,dtype=np.float64)*.071)*.2).astype(np.float32).reshape(32000,3);b2[123]=[-3,2,4]
        p1=d/"a.safetensors";p2=d/"b.safetensors";one=adapter(p1,a1,b1);two=adapter(p2,a2,b2,alpha="3")
        originals={p1:digest(p1),p2:digest(p2)}
        spec=d/"request.json"
        def request(rows,ok=True,expected=None,base_sha=SHA):
            spec.write_text(json.dumps({"schema":1,"requests":rows},separators=(",",":")))
            return native("tiny-lora-run",model,base_sha,spec,expected or digest(spec),ok=ok)
        def row(ids,ad):return {"input_ids":ids,"adapter":ad}
        rows=[row(pre,None),row(pre,one),row(longer,one),row(longer,{**one,"scale_bp":5000}),row(longer,two),row(longer,None)]
        res=request(rows);assert res["model_sha256"]==SHA and res["request_sha256"]==digest(spec) and not res["persistent_cache"] and not res["base_mutation"] and not res["adapter_merge"]
        rs=res["requests"];assert len(rs)==6
        assert [x["state_reset"] for x in rs]==[True,True,False,True,True,True]
        assert [x["identity_changed"] for x in rs]==[False,True,False,True,True,True]
        assert [x["reused_prompt_tokens"] for x in rs]==[0,0,2,0,0,0] and [x["state_epoch"] for x in rs]==[1,2,2,3,4,5]
        proof=[];obs=[]
        for i,(r,s) in enumerate(zip(rs,rows)):
            x,h=base[tuple(s["input_ids"])]
            y=np.frombuffer(bytes.fromhex(r["logits_f32le_hex"]),dtype="<f4");obs.append(y)
            hidden=np.frombuffer(bytes.fromhex(r["final_activation_f32le_hex"]),dtype="<f4")
            assert np.array_equal(h,hidden) and r["base_logits_sha256"]==sha_bytes(x.tobytes()) and r["logits_sha256"]==sha_bytes(y.tobytes()) and r["position"]==len(s["input_ids"])
            ad=s["adapter"]
            if ad is None:
                ref=x;assert r["adapter"] is None and np.array_equal(x,y)
            else:
                aa,bb,alpha=(a1,b1,2) if ad["sha256"]==one["sha256"] else (a2,b2,3)
                ratio=(alpha/aa.shape[0])*(ad["scale_bp"]/10000)
                ref=(x.astype(np.float64)+ratio*(bb.astype(np.float64)@(aa.astype(np.float64)@h.astype(np.float64)))).astype(np.float32)
                assert r["adapter"]==dict(sha256=ad["sha256"],rank=aa.shape[0],alpha=alpha,scale_bp=ad["scale_bp"],target="output.weight")
                assert np.max(np.abs(y-x))>0.001
            err=float(np.max(np.abs(y-ref)));assert err<2e-5 and r["greedy_id"]==int(np.argmax(ref))
            proof.append(dict(index=i,prompt=s["input_ids"],adapter_sha=None if ad is None else ad["sha256"],scale_bp=None if ad is None else ad["scale_bp"],max_abs=err,changed_logits=int(np.count_nonzero(y!=x)),greedy=r["greedy_id"],state_reset=r["state_reset"],state_epoch=r["state_epoch"],reused=r["reused_prompt_tokens"]))
        # Exact new process replay of same full owner request. Then compare cached
        # prefix extension versus fresh replay and post-removal versus raw base.
        assert request(rows)==res
        fresh=request([row(longer,one)])["requests"][0]
        assert fresh["logits_sha256"]==rs[2]["logits_sha256"] and fresh["reused_prompt_tokens"]==0
        zero=request([row(longer,{**one,"scale_bp":0})])["requests"][0]
        assert zero["logits_sha256"]==rs[5]["logits_sha256"]
        x=base[tuple(longer)][0].astype(np.float64)
        assert np.max(np.abs((obs[2].astype(np.float64)-x)-2*(obs[3].astype(np.float64)-x)))<2e-5
        errors=[
            [row(pre,{**one,"sha256":"0"*64})],[row(pre,{**one,"scale_bp":20001})],
            [row([32000],one)],[row([],one)],[row([1]*9,one)],
            [row(pre,one)]*7,[row(pre,{**one,"unexpected":True})],[row(pre,one),row(longer,{**two,"sha256":"0"*64})]
        ]
        for r in errors:request(r,ok=False)
        request(rows,expected="0"*64,ok=False);request(rows,base_sha="0"*64,ok=False)
        bad=d/"bad.safetensors"
        for config in [{"target":"blk.0.attn_q.weight"},{"base_sha256":"0"*64},{"rank":"3"},{"alpha":"17"},{"unsupported":"x"}]:
            wrong=adapter(bad,a1,b1,**config);request([row(pre,wrong)],ok=False)
        nonfinite=a1.copy();nonfinite[0,0]=np.nan;wrong=adapter(bad,nonfinite,b1);request([row(pre,wrong)],ok=False)
        excessive=a1.copy();excessive[0,0]=17;wrong=adapter(bad,excessive,b1);request([row(pre,wrong)],ok=False)
        link=d/"link";link.symlink_to(p1);request([row(pre,{**one,"path":str(link)})],ok=False)
        assert all(digest(p)==h for p,h in originals.items())
    assert digest(model)==SHA
    return dict(schema=1,binary_sha256=digest(binary),base_sha256=SHA,profile="tiny-output-head-lora-v1",adapters=2,requests=6,compared_logits=6*32000,max_abs=max(x["max_abs"] for x in proof),actual_prefix_cache_reused_tokens=2,adapter_scale_switch_remove_reset=True,restart_repeat_exact=True,zero_scale_exact_base=True,scale_linearity=True,refusals=18,owner_manifest_and_source_unchanged=True,adapter_weights="disposable deterministic F32, not trained",semantic_quality_qualified=False,proofs=proof)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("altra","model","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=verify(a.altra.resolve(),a.model.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
