#!/usr/bin/env python3
"""Predeclared deterministic task rubric, official Qwen2.5-0.5B Q8, exact reference.

This tests task completion, not just matching IDs. No generated code execution,
no fuzzy retries; incomplete or wrong answers remain negative results.
"""
import argparse, hashlib, json, os, pathlib, re, socket, subprocess, tempfile, time, urllib.request
SHA = "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
# Real synthetic facts; no outside knowledge necessary for long retrieval.
records = "\n".join(f"Record {i:02}: [{name}] color {color}; archive {n}; state {state}."
    for i,(name,color,n,state) in enumerate([
    ("ALDER","red",183,"closed"),("BIRCH","cream",319,"waiting"),("CEDAR","blue",479,"open"),
    ("DOGWOOD","grey",167,"closed"),("ELM","gold",802,"open"),("FIR","black",617,"waiting"),
    ("GINKGO","pink",931,"closed"),("HAZEL","green",726,"open"),("IVY","silver",244,"closed"),
    ("JUNIPER","white",563,"waiting"),("KAPOK","orange",401,"open"),("LARCH","violet",952,"closed")],1))
TASKS=[
 ("arithmetic","math", "Answer with only the number.", "What is 6 times 7?", "42", 12),
 ("factual","factual", "Answer with only the country name in English.", "In which country is Tokyo?", "Japan", 12),
 ("hindi","multilingual Hindi", "केवल एक संख्या लिखें।", "दो और तीन का योग कितना है?", "5", 12),
 ("chinese","multilingual Chinese", "只回答一个汉字，不要解释。", "红色和黄色混合后是什么颜色？只回答首个汉字。", "橙", 12),
 ("code","code comprehension (no execution)", "Answer with only the printed number.", "Python: x = [2, 4, 6]\nprint(x[1] + x[2])", "10", 12),
 ("json","structured JSON", "Output only a JSON object without code fences.", 'Return an object with keys "status" (string "ok") and "count" (integer 2).', {"status":"ok","count":2}, 32),
 ("retrieval","longer synthetic retrieval", "Answer with only the archive number of the requested record.", records+"\nWhat is the archive number for HAZEL?", "726", 12),
]
def sha(path):
    with open(path,"rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def grade(text, expected):
    # Exact case-sensitive answer except surrounding Unicode whitespace.
    # Strict JSON object/keys/types (booleans are not integers), no duplicate fields.
    if isinstance(expected,str): return text.strip()==expected
    def distinct(pairs):
        out={}
        for k,v in pairs:
            if k in out: raise ValueError("duplicate key")
            out[k]=v
        return out
    try:
        obj=json.loads(text,object_pairs_hook=distinct)
        return type(obj) is dict and set(obj)==set(expected) and all(type(obj[k]) is type(v) and obj[k]==v for k,v in expected.items())
    except (ValueError,TypeError): return False

def main():
    p=argparse.ArgumentParser()
    for field in ("binary","server","model","output"):p.add_argument("--"+field,required=True,type=pathlib.Path)
    p.add_argument("--binary-sha",required=True)
    p.add_argument("--task-id",choices=[t[0] for t in TASKS])
    p.add_argument("--mode",choices=["q8zen4","q8compat","q8a","scalar","fast","q8serial-swiglu"],default="q8zen4")
    a=p.parse_args()
    a.binary=a.binary.resolve();a.server=a.server.resolve();a.model=a.model.resolve()
    assert sha(a.binary)==a.binary_sha and sha(a.model)==SHA
    assert not a.output.exists()
    ver=subprocess.check_output([a.server,"--version"],stderr=subprocess.STDOUT).decode()
    assert re.search(r"\b13368\b",ver),ver
    s=socket.socket();s.bind(("127.0.0.1",0));port=s.getsockname()[1];s.close()
    base=f"http://127.0.0.1:{port}"
    def query(route,obj=None):
        req=urllib.request.Request(base+route,data=None if obj is None else json.dumps(obj,ensure_ascii=False).encode(),headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=600) as f:return json.load(f)
    # Reserve 384 context; all tasks preflight against same cap. Serial physical ubatch1;
    # this is a separate reference condition, not an altered previous microbatch LP gate.
    cap=384
    cmd=[str(a.server),"-m",str(a.model),"--host","127.0.0.1","--port",str(port),"-ngl","0",
         "-t","1","-tb","1","-np","1","-c",str(cap),"-b","32","-ub","1","--offline",
         "--no-prefill-assistant","--no-reasoning-preserve","--no-context-shift","--no-cache-prompt",
         "-ctk","f32","-ctv","f32","-fa","off"]
    report={"binary_sha256":a.binary_sha,"model_sha256":SHA,"reference_version":ver,
      "reference_executable_sha256":sha(a.server),"protocol_sha256":sha(__file__),"effective":{"context":cap,"mode":a.mode,"cpu_workers":1,"reference_ubatch":1,"kv":"f32","temperature":0,"seed":1},
      "corpus":TASKS,"tasks":[],"scope":"Exact case-sensitive string or strict JSON answer, plus actual EOS; no retries/rubric tuning or code execution. Native vs reference raw completion IDs must match independently. Former LP gate remains negative. No broad model, performance or long-context semantic quality claim."}
    def persist():
        a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    persist()
    log=tempfile.TemporaryFile()
    proc=subprocess.Popen(cmd,stdout=log,stderr=log,cwd=a.server.parent)
    try:
        for attempt in range(300):
            if proc.poll() is not None: raise RuntimeError("reference startup failure")
            try:
                if query("/health").get("status")=="ok":break
            except Exception:pass
            time.sleep(.2)
        else:raise RuntimeError("reference startup timeout")
        # Sequential inference; reference process stays resident but idle during native.
        for tid,kind,system,user,want,budget in TASKS:
            if a.task_id is not None and tid!=a.task_id:continue
            messages=[{"role":"system","content":system},{"role":"user","content":user}]
            args=["system",system,"user",user]
            prompt=query("/apply-template",{"messages":messages,"add_generation_prompt":True})["prompt"]
            tokens=query("/tokenize",{"content":prompt,"add_special":False,"parse_special":True})["tokens"]
            native_prompt=subprocess.check_output([a.binary,"qwen-chat-tokenize",a.model,"generate",*args],timeout=120)
            ids=list(map(int,native_prompt.splitlines()))
            assert ids==tokens and len(ids)+budget<=cap
            if tid=="retrieval":assert len(ids)>=192
            expected=query("/completion",{"prompt":tokens,"n_predict":budget,"temperature":0,"top_k":0,"top_p":1,"min_p":0,"repeat_penalty":1,"seed":1,"cache_prompt":False,"return_tokens":True})
            # Execute native ordinary chat, then decode its exact emitted IDs. Not a fresh generation.
            start=time.monotonic()
            generated=subprocess.run([a.binary,"qwen-chat-ids",a.model,str(cap),str(budget),a.mode,*args],capture_output=True,timeout=600)
            wall=time.monotonic()-start
            actual=list(map(int,generated.stdout.splitlines())) if generated.returncode==0 else []
            native_bytes=subprocess.check_output([a.binary,"qwen-detokenize",a.model,"skip",*map(str,actual)],timeout=120) if actual else b""
            try: native_text=native_bytes.decode("utf8");native_utf8=True
            except UnicodeDecodeError: native_text=None;native_utf8=False
            n_finish=re.search(r"Qwen2 finish=(eos|length)",generated.stderr.decode(errors="replace"))
            ref_finish=expected.get("stop_type")
            # The HTTP API returns exact EOS in this pinned build, as in verified legacy test.
            refids=expected.get("tokens",[])
            native_eos=bool(n_finish and n_finish.group(1)=="eos" and actual and actual[-1]==151645)
            reference_eos=bool(expected.get("stopped_eos") or ref_finish=="eos")
            row={"id":tid,"kind":kind,"prompt_tokens":len(ids),"prompt_ids":ids,"prompt_match":True,
                "expected_answer":want,"max_new_tokens":budget,"native_ids":actual,"native_text":native_text,"native_bytes_hex":native_bytes.hex(),"native_utf8":native_utf8,
                "native_exit":generated.returncode,"native_diagnostics":generated.stderr.decode(errors="replace"),
                "native_eos":native_eos,"reference_ids":refids,"reference_text":expected.get("content"),
                "reference_eos":reference_eos,"reference_stop_type":ref_finish,
                "reference_timings":expected.get("timings"),"native_wall_seconds":wall,
                "exact_token_ids":actual==refids and bool(actual),"exact_decoded_text":native_utf8 and native_text==expected.get("content"),
                "native_pass":generated.returncode==0 and native_eos and native_utf8 and grade(native_text,want),
                "reference_pass":reference_eos and grade(expected.get("content") or "",want)}
            report["tasks"].append(row);persist()
            print(json.dumps({k:row[k] for k in ("id","prompt_tokens","native_text","reference_text","native_eos","reference_eos","native_pass","reference_pass","exact_token_ids")},ensure_ascii=False),flush=True)
        report["summary"]={"tasks":len(report["tasks"]),"native_pass":sum(x["native_pass"] for x in report["tasks"]),
            "reference_pass":sum(x["reference_pass"] for x in report["tasks"]),
            "exact_token_ids":sum(x["exact_token_ids"] for x in report["tasks"]),
            "all_task_quality_gate_passed":len(report["tasks"])==len(TASKS) and all(x["native_pass"] and x["reference_pass"] and x["exact_token_ids"] and x["exact_decoded_text"] for x in report["tasks"])}
        assert sha(a.model)==SHA and sha(a.binary)==a.binary_sha
        report["original_unchanged"]=True
        persist();print(json.dumps(report["summary"]),flush=True)
    finally:
        proc.terminate()
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        log.close()
if __name__=="__main__":main()
