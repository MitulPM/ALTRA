#!/usr/bin/env python3
"""Actual paired ordinary typed chat prefill; exact state and first-logit parity."""
import argparse,hashlib,json,pathlib,re,statistics,subprocess,time
from verify_qwen_task_quality import TASKS,SHA,grade
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
p=argparse.ArgumentParser()
for k in ("binary","model","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
p.add_argument("--binary-sha",required=True);p.add_argument("--task-id",choices=["arithmetic","retrieval"]);p.add_argument("--arithmetic",choices=["q8zen4","q8compat"],default="q8zen4")
a=p.parse_args();assert not a.output.exists() and sha(a.model)==SHA and sha(a.binary)==a.binary_sha
M=[a.arithmetic+"-measure",a.arithmetic+"-prefill"]
# Exact independent reference outputs from predeclared S54 q8compat quality witness.
# This is the previously measured b13368 witness identity, not a fresh comparator run.
FROZEN_COMPAT={"arithmetic":[19,17,151645],"retrieval":[22,17,21,151645]}
report={"binary_sha256":a.binary_sha,"model_sha256":SHA,"protocol_sha256":sha(__file__),"task_protocol_sha256":sha(pathlib.Path(__file__).with_name("verify_qwen_task_quality.py")),"context":384,"arithmetic":a.arithmetic,
"scope":"Two matched same-binary fresh-process samples per mode/task, alternating order; internal prompt prefill only excludes model admission, digest export and decoding; wall reported descriptively, OS cache uncontrolled. Same numeric policy and exact state/token proof, not broader model quality or competitor speed.", "tasks":[]}
def persist():a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
for tid in ("arithmetic","retrieval"):
    if a.task_id and a.task_id!=tid:continue
    task=next(t for t in TASKS if t[0]==tid);args=["system",task[2],"user",task[3]]
    tokens=list(map(int,subprocess.check_output([a.binary,"qwen-chat-tokenize",a.model,"generate",*args],timeout=120).split()))
    assert 0<len(tokens)<384-task[5]
    row={"id":tid,"prompt_ids":tokens,"prompt_tokens":len(tokens),"budget":task[5],"runs":[]}
    report["tasks"].append(row);persist()
    for order in (M,list(reversed(M))):
        for mode in order:
            begin=time.monotonic_ns()
            r=subprocess.run([a.binary,"qwen-chat-ids",a.model,"384",str(task[5]),mode,*args],capture_output=True,timeout=600)
            elapsed=time.monotonic_ns()-begin
            text=r.stderr.decode();m=re.search(r"Qwen2 prefill_ns=(\d+) first_logits_f32le_sha256=([a-f0-9]{64}) kv_raw_sha256=([a-f0-9]{64}) nonterminal_logits_skipped=(\d+)",text)
            f=re.search(r"Qwen2 finish=(\w+) generated_tokens=(\d+) state_position=(\d+)",text)
            assert r.returncode==0 and m and f,(mode,text)
            ids=list(map(int,r.stdout.splitlines()));assert ids and int(f[2])==len(ids)
            result={"mode":mode,"prefill_ns":int(m[1]),"first_logits_sha256":m[2],"kv_raw_sha256":m[3],"skipped":int(m[4]),"ids":ids,"finish":f[1],"position":int(f[3]),"wall_ns":elapsed}
            row["runs"].append(result);persist();print(json.dumps(result),flush=True)
            assert result["skipped"]==(len(tokens)-1 if mode==M[1] else 0)
    runs=row["runs"]
    key=lambda x:(x["first_logits_sha256"],x["kv_raw_sha256"],x["ids"],x["finish"],x["position"])
    row["exact_state_logits_and_output"]=all(key(x)==key(runs[0]) for x in runs)
    assert row["exact_state_logits_and_output"],row
    if a.arithmetic=="q8compat":
        frozen=FROZEN_COMPAT[tid]
        decoded=subprocess.check_output([a.binary,"qwen-detokenize",a.model,"skip",*map(str,runs[0]["ids"])],timeout=120).decode("utf8")
        row["frozen_reference_ids"]=frozen
        row["decoded_answer"]=decoded
        row["exact_frozen_reference_complete_answer"]=runs[0]["ids"]==frozen and runs[0]["finish"]=="eos" and grade(decoded,task[4])
        assert row["exact_frozen_reference_complete_answer"],row

    row["median_prefill_ns"]={mode:statistics.median(x["prefill_ns"] for x in runs if x["mode"]==mode) for mode in M}
    row["paired_median_speed_ratio"]=row["median_prefill_ns"][M[0]]/row["median_prefill_ns"][M[1]]
    persist()
for mode in M:
    r=subprocess.run([a.binary,"qwen-chat-ids","/does-not-exist.gguf","385","1",mode,"user","x"],capture_output=True,timeout=60)
    assert r.returncode==2 and not r.stdout
assert sha(a.model)==SHA and sha(a.binary)==a.binary_sha
report["unchanged"]=True;report["overcap_refusals"]=2;persist()
