#!/usr/bin/env python3
"""Explicit native AVX2 diagnostic versus immutable independently controlled DSO streams."""
import argparse,hashlib,json,pathlib,subprocess,tempfile
SHA="9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
p=argparse.ArgumentParser()
for k in ("binary","model","hosted-negative","controlled-full","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
p.add_argument("--binary-sha",required=True);a=p.parse_args()
assert not a.output.exists() and sha(a.binary)==a.binary_sha and sha(a.model)==SHA
host=json.loads(a.hosted_negative.read_text());ctrl=json.loads(a.controlled_full.read_text())
assert host["frozen_model_sha256"]==SHA and not host["exact_generation_parity"] and ctrl["model_sha256"]==SHA and ctrl["model_unchanged"]
reference={r["plugin"]:r["ids"] for r in ctrl["rows"]};assert reference["haswell"]==host["reference_ids"] and reference["zen4"]==host["actual_ids"]
r={"messages":[{"role":"user","content":"What is 1+1? Answer briefly."}],"enable_thinking":True,"add_generation_prompt":True}
report={"binary_sha256":a.binary_sha,"model_sha256":SHA,"hosted_negative_sha256":sha(a.hosted_negative),"controlled_full_sha256":sha(a.controlled_full),"scope":"Separate explicit AVX2 candidate same actual pinned model, frozen 18 prompt IDs and cap112. Compare exact independent controlled Haswell stream; separate ordinary Zen4 baseline preserved. Hosted automatic comparator failure remains unchanged.","runs":[]}
def persist():a.output.write_text(json.dumps(report,indent=2)+"\n")
persist()
with tempfile.TemporaryDirectory() as t:
    path=pathlib.Path(t)/"request.json";path.write_text(json.dumps(r))
    for verb,backend in (("qwen3-reasoning","zen4"),("qwen3-reasoning-avx2","haswell")):
        run=subprocess.run([a.binary,verb,a.model,SHA,path,"512","112"],capture_output=True,timeout=300)
        data=json.loads(run.stdout) if run.returncode==0 else None
        ids=data["token_ids"] if data else []
        want=reference[backend]
        row={"verb":verb,"reference_backend":backend,"exit":run.returncode,"stderr":run.stderr.decode(errors="replace"),"native":data,"expected_ids":want,
             "exact_ids":ids==want,"common_prefix":next((i for i,(x,y)in enumerate(zip(ids,want))if x!=y),min(len(ids),len(want))),"expected_count":len(want)}
        report["runs"].append(row);persist()
        print(json.dumps({"verb":verb,"actual_count":len(ids),"expected_count":len(want),"common_prefix":row["common_prefix"],"exact_ids":row["exact_ids"],"finish":data and data["finish_reason"]}),flush=True)
    # Exact explicit context and model-digest guards, before mapping.
    for bad in ([a.binary,"qwen3-reasoning-avx2",a.model,SHA,path,"513","112"],[a.binary,"qwen3-reasoning-avx2",a.model,"0"*64,path,"512","112"]):
        err=subprocess.run(bad,capture_output=True,timeout=60);assert err.returncode==2 and not err.stdout
assert sha(a.model)==SHA and sha(a.binary)==a.binary_sha
report["unchanged"]=True;report["refusals"]=2;report["qualified_matched_avx2"]=all(x["exact_ids"] for x in report["runs"]);persist()
