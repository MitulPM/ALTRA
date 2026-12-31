#!/usr/bin/env python3
"""Predeclared 160-token Haswell completion, separate from frozen 112-cap negative."""
import argparse,hashlib,json,pathlib,re,subprocess,tempfile
SHA="9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
PLUGIN_SHA="7ab1392367056d0cedb1295921cc2ede1008a1a09e737c9145587a2387d4b225"
TASKS=[
 {"id":"same-1+1","question":"What is 1+1? Answer briefly.","answer":"2","equation":"1+1=2"},
 {"id":"distinct-2+3","question":"What is 2+3? Answer briefly.","answer":"5","equation":"2+3=5"},
]
CAP=160
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def grade(text,t):
    # Brief arithmetic answer only; no silent reasoning stripping, missing EOS,
    # or tolerance. Normalize surrounding/internal whitespace and final period.
    if not isinstance(text,str):return False
    clean=re.sub(r"\s+","",text.strip())
    return clean in {t["answer"],t["answer"]+".",t["equation"],t["equation"]+"."}
p=argparse.ArgumentParser()
for k in ("binary","consumer","model","haswell-plugin","controlled-full","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
p.add_argument("--binary-sha",required=True);p.add_argument("--task-id",choices=[t["id"]for t in TASKS]);a=p.parse_args()
assert not a.output.exists() and sha(a.binary)==a.binary_sha and sha(a.model)==SHA and sha(a.haswell_plugin)==PLUGIN_SHA
old=json.loads(a.controlled_full.read_text());assert old["model_sha256"]==SHA and old["model_unchanged"]
old_ids=next(r["ids"]for r in old["rows"]if r["plugin"]=="haswell");assert len(old_ids)==112 and old_ids[-1] not in (151645,151643)
report={"binary_sha256":a.binary_sha,"model_sha256":SHA,"consumer_sha256":sha(a.consumer),"protocol_sha256":sha(__file__),"plugin_sha256":PLUGIN_SHA,"old_112_negative_sha256":sha(a.controlled_full),
"scope":"Separate predeclared cap160, genuine Haswell explicit official comparator and explicit native AVX2; same original math and one distinct math prompt, exact tokenized prompt and generation, independently decoded final answer only after genuine closing marker and EOS. Old 112-cap incomplete result remains immutable. No broad model quality/default/speed claim.",
"context":512,"max_new_tokens":CAP,"corpus":TASKS,"tasks":[]}
def persist():a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
persist()
with tempfile.TemporaryDirectory() as t:
    req=pathlib.Path(t)/"request.json"
    for task in TASKS:
        if a.task_id and task["id"]!=a.task_id:continue
        question=task["question"]
        # Reference deliberately explicit CPU DSO selection, not automatic ISA.
        r=subprocess.run([str(a.consumer.resolve()),str(a.model.resolve()),str(a.haswell_plugin.resolve()),question],capture_output=True,timeout=300)
        rlog=r.stderr.decode(errors="replace");assert r.returncode==0 and "devices=1" in rlog and "loaded CPU backend from "+str(a.haswell_plugin.resolve()) in rlog
        ref=json.loads(r.stdout)
        ref_bytes=bytes.fromhex(ref["answer_bytes_hex"])
        try:ref_text=ref_bytes.decode("utf8")
        except UnicodeDecodeError:ref_text=None
        req.write_text(json.dumps({"messages":[{"role":"user","content":question}],"enable_thinking":True,"add_generation_prompt":True}))
        n=subprocess.run([str(a.binary.resolve()),"qwen3-reasoning-avx2",str(a.model.resolve()),SHA,str(req),"512",str(CAP)],capture_output=True,timeout=300)
        native=json.loads(n.stdout) if n.returncode==0 else None
        ids=native.get("token_ids",[])if native else []
        reference_pass=ref["answer_complete"] and ref["reasoning_state"]=="closed" and ref["finish_reason"]=="eos" and grade(ref_text,task)
        native_pass=bool(native and native["final_answer_complete"] and native["reasoning_state"]=="closed" and native["finish_reason"]=="eos" and grade(native["text"],task))
        prompt_match=bool(native and native["prompt_ids"]==ref["prompt_ids"])
        token_match=ids==ref["token_ids"]
        old_prefix_preserved=(ids[:112]==old_ids and ref["token_ids"][:112]==old_ids) if task["id"]=="same-1+1" else None
        row={"id":task["id"],"reference":ref,"reference_text":ref_text,"reference_plugin_registration":[x for x in rlog.splitlines()if "loaded CPU backend" in x or "explicit comparator CPU" in x],
             "native":native,"native_exit":n.returncode,"native_stderr":n.stderr.decode(errors="replace"),"prompt_match":prompt_match,"exact_output_ids":token_match,"exact_answer_text":bool(native and native["text"]==ref_text),
             "common_prefix":next((i for i,(x,y)in enumerate(zip(ids,ref["token_ids"]))if x!=y),min(len(ids),len(ref["token_ids"]))),
             "native_pass":native_pass,"reference_pass":bool(reference_pass),"old_prefix_preserved":old_prefix_preserved}
        report["tasks"].append(row);persist()
        print(json.dumps({"id":task["id"],"prompt_match":prompt_match,"ids":len(ids),"reference_ids":len(ref["token_ids"]),"exact_output_ids":token_match,"native_answer":native and native["text"],"reference_answer":ref_text,"native_pass":native_pass,"reference_pass":reference_pass,"old_prefix_preserved":old_prefix_preserved}),flush=True)
assert sha(a.binary)==a.binary_sha and sha(a.model)==SHA and sha(a.haswell_plugin)==PLUGIN_SHA
report["unchanged"]=True;report["summary"]={"tasks":len(report["tasks"]),"native_pass":sum(r["native_pass"]for r in report["tasks"]),"reference_pass":sum(r["reference_pass"]for r in report["tasks"]),"exact_output_ids":sum(r["exact_output_ids"]for r in report["tasks"]),"all_predeclared_tasks_pass":len(report["tasks"])==len(TASKS) and all(r["native_pass"] and r["reference_pass"] and r["exact_output_ids"] and r["exact_answer_text"] and r["prompt_match"] and r["old_prefix_preserved"] is not False for r in report["tasks"])}
persist();print(report["summary"])
