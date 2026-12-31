#!/usr/bin/env python3
"""Additional actual S15 scoped stochastic workload and unsupported-mode witness."""
import argparse,importlib.util,json,subprocess,hashlib
from pathlib import Path
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
p=argparse.ArgumentParser()
for k in ("binary","model","repository","output"):p.add_argument("--"+k,type=Path,required=True)
a=p.parse_args()
spec=importlib.util.spec_from_file_location("independent_law",a.repository/"tests/verify_stochastic_model.py")
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
assert sha(a.model)==v.TINY
def invoke(*args,ok=True):
    r=subprocess.run([str(a.binary),*map(str,args)],capture_output=True,timeout=120)
    assert (r.returncode==0)==ok,(args[:8],r.returncode,r.stderr[-1000:])
    if not ok:assert not r.stdout
    return r
# Distinct actual raw-token workloads, not fabricated probability fixture.
workloads=[[1,9038,2501],[1,9038,2501,9038,2501],[1,306,1724,306,1724]]
results=[]
for prompt in workloads:
    rows=json.loads(invoke("llama-stochastic",a.model,v.TINY,32,2,42,"speculative","trace",*prompt).stdout)
    seed=42;ids=[];accepts=0;rejects=0;max_cdf=0
    for row in rows["rows"]:
        _,p,e=v.actual_mass(row,"target");_,q,d=v.actual_mass(row,"draft");max_cdf=max(max_cdf,e,d)
        seed,prop,accept,token=v.spec(seed,p,q,v.prepare(p,q))
        assert row["proposal"]==prop and row["accepted"]==accept and row["emitted"]==token and row["rng_after"]==seed
        ids.append(token);accepts+=accept;rejects+=not accept
    assert rows["token_ids"]==ids and rows["rng_final"]==seed and rows["target_replay_exact"] and rows["draft_replay_exact"]
    summary=json.loads(invoke("llama-stochastic",a.model,v.TINY,32,2,42,"speculative","summary",*prompt).stdout)
    assert summary["token_ids"]==ids and summary["rng_final"]==seed and not summary["rows"]
    results.append(dict(prompt_ids=prompt,ids=ids,accepted=accepts,rejected=rejects,max_independent_cdf_error_bins=max_cdf))
# Ordinary stochastic + speculation is explicitly unsupported, before model I/O.
base=["generate","--model","/definitely/nonexistent-altra-model.gguf","--sha256",v.TINY,"--context",32,"--max-tokens",2]
refusals=[]
for mode in ("lookup","lookup-suffix","lookup-repeat","lookup-adaptive","separate"):
    args=["--spec-type",mode,"--draft-depth",2,"--temperature","0.7"]
    if mode=="separate":args+=["--draft-model","/definitely/nonexistent-altra-draft.gguf","--draft-sha256","1"*64]
    r=invoke(*base,*args,"--ids",1,ok=False)
    assert r.returncode==2 and b"raw-id-scope" in r.stderr,(mode,r.stderr)
    refusals.append({"mode":mode,"exit":r.returncode,"stderr":r.stderr.decode(errors="replace")[-600:]})
assert sha(a.model)==v.TINY
result=dict(schema=1,binary_sha256=sha(a.binary),model_sha256=v.TINY,actual_distinct_model_workloads=results,ordinary_stochastic_speculation_refusals=refusals,
            exact_integer_law_replayed=True,actual_target_draft_state_replay=True,original_weights_unchanged=True,physical_gpu_or_speed_claimed=False)
a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,sort_keys=True))
