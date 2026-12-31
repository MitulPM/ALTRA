#!/usr/bin/env python3
"""Independent NumPy full Tiny graph, explicit derived linear RoPE and context budgets."""
import os
for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):os.environ[key]="1"
import hashlib,json,math,struct,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse,rewrite
from verify_reference_score import tensor
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
LIMIT=.005 # existing independent Tiny full-logit threshold; not quality claim
M=1024*1024
def digest(raw):return hashlib.sha256(raw).hexdigest()
def oracle(W,prompt,factor,context,selected,steps):
    K=np.zeros((6,context,6,48),np.float32);V=K.copy();pos=0
    def norm(x,w):return x/np.sqrt(np.mean(x*x,dtype=np.float32)+np.float32(1e-5))*w
    def rot(z):
        q=z.reshape(6,48).copy()
        # Independent linear position mapping (position/factor) before
        # frequency exponent, deliberately use fractional positions.
        angle=(float(pos)/factor)*np.power(10000.0,-2*np.arange(24,dtype=np.float64)/48)
        c,s=np.cos(angle),np.sin(angle)
        a=q[:,::2].astype(np.float64);b=q[:,1::2].astype(np.float64)
        q[:,::2]=(a*c-b*s).astype(np.float32);q[:,1::2]=(a*s+b*c).astype(np.float32)
        return q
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
    refs={}
    for tok in prompt:
        logits=forward(tok)
        if pos in selected:refs[pos]=logits.copy()
    ids=[]
    for i in range(steps):
        nxt=int(np.argmax(logits));ids.append(nxt)
        if nxt==2 or i+1==steps:break
        logits=forward(nxt)
    return refs,ids
def expected_plan(size,ctx):
    state=math.ceil(ctx/16)*6*288*16*8
    scratch=16*M+(288*20+768*6+32000*3+ctx*4)*8
    return {"mapped_weight_reserve_bytes":size,"kv_reserved_bytes":state,"recurrent_reserved_bytes":0,"state_reserved_bytes":state,"scratch_reserved_bytes":scratch,"headroom_bytes":256*M,"host_total_reserve_bytes":size+state+scratch+256*M,"streamed_weight_path":False}
def verify(binary,tiny):
    binary,tiny=map(lambda p:Path(p).resolve(strict=True),(binary,tiny))
    raw=tiny.read_bytes();assert digest(raw)==TINY
    md,ts,_,_,base,_=parse(raw);W={k:tensor(raw,base,v) for k,v in ts.items()}
    keys=["llama.context_length","llama.rope.scaling.type","llama.rope.scaling.factor","llama.rope.scaling.original_context_length"]
    drop=tuple(k for k in keys if k in md)
    def invoke(*args,ok=True,expect_stdout=False):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=360)
        assert (p.returncode==0)==ok,(args[:5],p.returncode,p.stdout[:300],p.stderr[:600])
        if not ok and not expect_stdout:assert not p.stdout
        return p.stdout
    def budget(path,sha,mode,ctx,prompt,out,policy,ok=True):
        return json.loads(invoke("context-budget",path,sha,mode,ctx,prompt,out,policy,ok=ok,expect_stdout=True))
    def derived(factor,original=128,declared=None,kind="linear",include_original=True):
        n=128*factor if declared is None else declared
        fields=[(keys[0],4,n),(keys[1],8,kind),(keys[2],6,float(factor))]
        if include_original:fields.append((keys[3],4,original))
        return rewrite(raw,fields,drop=drop)
    results=[]
    with tempfile.TemporaryDirectory(prefix="altra-linear-rope-") as d:
        artifact=Path(d)/"derived-tiny.gguf"
        prompt=([1,306,1724]*44)[:130]
        selected=[1,3,17,129,130]
        for factor in (2,4):
            body=derived(factor);artifact.write_bytes(body);sha=digest(body)
            packed,tensors,_,_,newbase,_=parse(body)
            assert tensors==ts and body[newbase:]==raw[base:] and sha!=TINY
            policy=f"linear:{factor}"
            ctx=160
            report=budget(artifact,sha,"scalar",ctx,len(prompt),3,policy)
            assert report["status"]=="estimated-fit" and report["artifact_digest_verified"] and report["catalog_id"] is None
            assert report["artifact_sha256"]==sha and report["rope_effective"]=="linear" and report["rope_model_scaling_factor"]==factor
            assert report["rope_original_context"]==128 and report["model_declared_context"]==128*factor and report["engine_mode_context_cap"]==8192
            assert report["metadata_and_mode_cap"]==128*factor and report["allocation_context_if_admitted"]==ctx
            assert report["requested_plan"]==expected_plan(len(body),ctx)
            available=report["available_host_upper_bound_bytes"]
            limit=0
            for n in range(1,128*factor+1):
                if expected_plan(len(body),n)["host_total_reserve_bytes"]>available:break
                limit=n
            assert report["max_fitting_context"]==limit and report["max_fitting_plan"]==expected_plan(len(body),limit)
            assert not any(report[k] for k in ("weights_mapped","inference_run","runtime_admitted","input_truncated","context_reset","rope_extrapolation_supported","long_context_quality_verified"))
            too=budget(artifact,sha,"scalar",128*factor+1,len(prompt),3,policy,False)
            assert too["reason"]=="context-exceeds-model-mode-cap" and not too["weights_mapped"]
            budget_short=budget(artifact,sha,"scalar",len(prompt),len(prompt),3,policy,False)
            assert budget_short["reason"]=="prompt-plus-output-exceeds-context"
            assert budget(artifact,TINY,"scalar",ctx,len(prompt),3,policy,False)["reason"]=="artifact-digest-mismatch"
            assert budget(artifact,sha,"scalar",ctx,len(prompt),3,f"linear:{4 if factor==2 else 2}",False)["reason"]=="unsupported-model-rope-scaling"
            # The old ordinary inference and old unscaled policy still refuse
            # a structurally valid explicitly scaled artifact.
            assert budget(artifact,sha,"scalar",ctx,len(prompt),3,"original",False)["reason"]=="unsupported-model-rope-scaling"
            invoke("llama-run-ids",artifact,ctx,1,"scalar",1,ok=False)
            invoke("generate","--model",artifact,"--sha256",sha,"--context",ctx,"--max-tokens",1,"--ids",1,ok=False)
            doc=json.loads(invoke("llama-rope-score",artifact,sha,policy,ctx,",".join(map(str,selected)),*prompt))
            assert doc["rope_effective"]=="linear" and doc["rope_factor"]==factor and doc["original_context"]==128
            assert doc["wrong_rope_state_refused"] and doc["committed_positions"]==len(prompt)
            assert doc["reserved_kv_bytes"]==expected_plan(len(body),ctx)["kv_reserved_bytes"]
            assert doc["allocated_kv_bytes"]==expected_plan(len(body),len(prompt))["kv_reserved_bytes"]
            assert doc["no_truncation"] and doc["no_context_reset"] and not doc["long_context_quality_verified"]
            assert [x["position"] for x in doc["positions"]]==selected
            refs,expected=oracle(W,prompt,factor,ctx,selected,3)
            rows=[]
            for row in doc["positions"]:
                position=row["position"];actual_raw=bytes.fromhex(row["logits_f32le_hex"])
                assert digest(actual_raw)==row["logits_sha256"] and len(actual_raw)==32000*4
                actual=np.frombuffer(actual_raw,dtype="<f4");ref=refs[position]
                err=float(np.max(np.abs(actual-ref)))
                assert np.isfinite(actual).all() and err<=LIMIT,(factor,position,err)
                native=int(np.argmax(actual));reference=int(np.argmax(ref))
                assert row["argmax"]==native
                rows.append({"position":position,"logits":len(actual),"max_abs_error":err,"native_argmax":native,"oracle_argmax":reference,"argmax_equal":native==reference})
            run=json.loads(invoke("llama-rope-run",artifact,sha,policy,ctx,3,*prompt))
            assert run["wrong_rope_state_refused"] and run["no_truncation"] and run["no_context_reset"]
            assert run["token_ids"]==expected,(factor,run["token_ids"],expected)
            results.append({"factor":factor,"derived_sha256":sha,"original_context":128,"declared_scaled_context":128*factor,"tested_allocation_context":ctx,"actual_prompt_count":len(prompt),"same_tensor_payload":True,"positions":rows,"actual_generation_ids":run["token_ids"],"independent_oracle_generation_ids":expected,"all_sampled_argmax_equal":all(x["argmax_equal"] for x in rows),"memory_fit_exact":True,"wrong_rope_state_refused":True})
            artifact.unlink()
        # Reject unsupported policy before any model path is opened.
        invalid=budget("/definitely/nonexistent/linear.gguf",TINY,"scalar",128,1,1,"yarn",False)
        assert invalid["reason"]=="unsupported-rope-policy"
        invoke("llama-rope-run","/definitely/nonexistent/linear.gguf",TINY,"yarn",128,1,1,ok=False)
        invoke("llama-rope-run",tiny,TINY,"linear:2",128,1,1,ok=False)
        for bad in (derived(2,include_original=False),derived(2,declared=257),derived(2,kind="yarn")):
            artifact.write_bytes(bad)
            assert budget(artifact,digest(bad),"scalar",160,3,1,"linear:2",False)["reason"]=="unsupported-model-rope-scaling"
            invoke("llama-rope-run",artifact,digest(bad),"linear:2",160,1,1,ok=False)
            artifact.unlink()
    assert digest(tiny.read_bytes())==TINY
    return {"schema":1,"binary_sha256":digest(binary.read_bytes()),"source_tiny_sha256":TINY,"actual_independent_full_graph":results,"oracle_logit_absolute_error_limit":LIMIT,"explicit_linear_factors":[2,4],"beyond_original_position_observed":[129,130],"default_unscaled_and_unsupported_policy_refused":True,"mismatched_metadata_digest_and_cap_refused":True,"original_artifact_unchanged":True,"publisher_scaled_artifact_claimed":False,"long_context_semantic_quality_verified":False}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
