#!/usr/bin/env python3
"""Predeclared small answer tasks and exact matched serial performance observations."""
import argparse, hashlib, json, math, os, secrets, socket, statistics, subprocess, tempfile, time, urllib.request
from pathlib import Path
from verify_dense_reference_score import SHA,FLAGS,digest,identity
TASKS=[
    {"id":"arithmetic","prompt":"Reply with exactly one integer and no explanation: 17 plus 25.","answer":"42","kind":"literal","steps":12},
    {"id":"factual","prompt":"Answer with only the country name, no punctuation: What country has Tokyo as its capital?","answer":"Japan","kind":"literal","steps":12},
    {"id":"sentiment","prompt":"Classify the sentiment as POSITIVE or NEGATIVE. Output only the label. Review: The delivery arrived three days late, and the screen was cracked.","answer":"NEGATIVE","kind":"literal","steps":12},
    {"id":"json","prompt":"Return only a valid JSON object with keys status and count and values ok and 2. Do not use Markdown.","answer":{"status":"ok","count":2},"kind":"json","steps":24},
    {"id":"extract","prompt":"Read this fictional project memo. The Monday workshop is postponed because the projector needs repair. The new meeting is Thursday at noon with the design team. The organizer wrote a synthetic four-digit access code 7319 in the memo, while the room is numbered 24 and the budget is 1800. Output only the four-digit access code.","answer":"7319","kind":"literal","steps":12}
]
REPEATS=2
# Separate completion-budget protocol; authored before any completion run.
THINK_END=124902
EOS=124900
COMPLETION_CAP=64
def check_answer(t,text):
    text=text.strip()
    if t["kind"]=="literal":return text==t["answer"]
    try:
        obj=json.loads(text)
        return isinstance(obj,dict) and set(obj)=={"status","count"} and obj["status"]=="ok" and type(obj["count"]) is int and obj["count"]==2
    except (ValueError,TypeError):return False

def prepare(binary,server,model):
    flags=FLAGS[:];flags[flags.index("-ub")+1]="1"
    flags+=["--jinja","--no-prefill-assistant","--no-reasoning-preserve"]
    with tempfile.TemporaryFile() as log:
        sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
        proc=subprocess.Popen([server,'-m',model,'--host','127.0.0.1','--port',str(port),'--api-key',key,*flags],stdout=log,stderr=log)
        op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def request(path,payload=None):
            req=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=None if payload is None else json.dumps(payload).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
            with op.open(req,timeout=120) as f:return json.load(f)
        try:
            for _ in range(300):
                try:
                    if request('/health')['status']=='ok':break
                except Exception:pass
                if proc.poll() is not None:
                    log.seek(0);raise RuntimeError(log.read().decode(errors='replace')[-3000:])
                time.sleep(.2)
            else:raise RuntimeError('startup timeout')
            rows=[]
            for t in TASKS:
                rendered=request('/apply-template',{'messages':[{'role':'user','content':t['prompt']}],'add_generation_prompt':True})['prompt']
                ref=request('/tokenize',{'content':rendered,'add_special':False,'parse_special':True})['tokens']
                n=list(map(int,subprocess.check_output([binary,'lfm-chat-tokenize',model,'user',t['prompt']],timeout=60).split()))
                # LFM pinned template starts BOS; canonical tokenizer policy
                # admits one initial BOS, not a duplicate.
                canonical=[124894,*ref] if ref and ref[0]!=124894 else ref
                assert canonical==n,(t["id"],len(ref),len(n),ref[:7],n[:7])
                assert len(n)+t["steps"]<=129
                rows.append(dict(task=t,prompt_ids=n,official_ids=ref,template_bos_canonicalized=canonical!=ref,rendered_sha256=hashlib.sha256(rendered.encode()).hexdigest()))
                print('prompt',t['id'],len(n),flush=True)
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    return dict(schema=1,model_sha256=SHA,predeclared_tasks=TASKS,repeats=REPEATS,comparator_identity=identity(server),template_flags=flags,rows=rows)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--binary',required=True,type=Path);p.add_argument('--server',required=True,type=Path);p.add_argument('--model',required=True,type=Path);p.add_argument('--cache',required=True,type=Path);p.add_argument('--prepare',action='store_true');p.add_argument('--cache-sha');p.add_argument('--c-consumer',type=Path);p.add_argument('--output',type=Path);p.add_argument('--quality-only',action='store_true');p.add_argument('--completion-budget',action='store_true');p.add_argument('--task-id',action='append',choices=[t['id'] for t in TASKS])
    a=p.parse_args();assert digest(a.model)==SHA
    if a.prepare:
        assert not a.cache.exists();data=prepare(a.binary,a.server,a.model)
        with a.cache.open("x") as f:json.dump(data,f,indent=2)
        print("task_cache_sha256",digest(a.cache));return
    assert a.cache_sha and digest(a.cache)==a.cache_sha and a.c_consumer and a.output
    data=json.loads(a.cache.read_text());assert data["predeclared_tasks"]==TASKS and data["repeats"]==REPEATS and data["model_sha256"]==SHA and data["comparator_identity"]==identity(a.server)
    mode="json" if a.quality_only else "benchmark"
    def timed(cmd,cwd=None):
        start=time.monotonic_ns();r=subprocess.run(cmd,cwd=cwd,capture_output=True,timeout=240);end=time.monotonic_ns()
        assert r.returncode==0,(cmd[:3],r.returncode,r.stderr[-1000:])
        d=json.loads(r.stdout);d.pop("first_logits_f32le_hex",None);d["external_process_wall_ns"]=end-start;return d
    records=[]
    selected=[v for v in data["rows"] if not a.task_id or v["task"]["id"] in a.task_id]
    for item in selected:
        t=item["task"];ids=item["prompt_ids"]
        steps=min(COMPLETION_CAP,129-len(ids)) if a.completion_budget else t["steps"]
        if a.completion_budget:assert ids[-1]==124901 and steps>t["steps"]
        assert list(map(int,subprocess.check_output([a.binary,'lfm-chat-tokenize',a.model,'user',t['prompt']],timeout=60).split()))==ids
        pair=[]
        for i in range(1 if a.quality_only else REPEATS):
            cmds={
              "native":([a.binary,'lfm-run-ids-zen4',a.model,SHA,str(steps),mode,*map(str,ids)],None),
              "reference":([a.c_consumer,a.model,str(steps),*map(str,ids)],a.server.parent)
            }
            order=("native","reference") if i%2==0 else ("reference","native")
            lanes={}
            for k in order:lanes[k]=timed(*cmds[k])
            n=lanes["native"];r=lanes["reference"]
            assert n["context"]==r["context"]==128 and n["prompt_tokens"]==r["prompt_tokens"]==len(ids) and n["requested_tokens"]==r["requested_tokens"]==steps
            for lane in (n,r):
                generated=lane["generated_ids"];assert 0<len(generated)<=steps
                text=subprocess.check_output([a.binary,'lfm-detokenize-policy',a.model,'skip',*map(str,generated)],timeout=60).decode("utf-8")
                lane["complete_decoded_text"]=text
                if a.completion_budget:
                    raw_text=subprocess.check_output([a.binary,'lfm-detokenize-policy',a.model,'include',*map(str,generated)],timeout=60).decode("utf-8")
                    closed=generated.count(THINK_END)==1 and generated[-1]==EOS
                    final_ids=generated[generated.index(THINK_END)+1:-1] if closed else []
                    final_text=subprocess.check_output([a.binary,'lfm-detokenize-policy',a.model,'skip',*map(str,final_ids)],timeout=60).decode("utf-8") if final_ids else ""
                    lane["complete_decoded_with_controls"]=raw_text;lane["emitted_complete_answer_channel"]=closed;lane["final_answer_text"]=final_text
                    lane["answer_passed"]=closed and check_answer(t,final_text)
                else:lane["answer_passed"]=check_answer(t,text)
            pair.append(dict(repeat=i,order=order,raw_first_logits_exact=n["first_logits_f32le_sha256"]==r["first_logits_f32le_sha256"],all_greedy_ids_exact=n["generated_ids"]==r["generated_ids"],finish_reason_equal=n["finish_reason"]==r["finish_reason"],native=n,reference=r))
        qualified=all(x["raw_first_logits_exact"] and x["all_greedy_ids_exact"] and x["finish_reason_equal"] and x["native"]["answer_passed"] and x["reference"]["answer_passed"] for x in pair)
        performance=None
        if qualified and not a.quality_only:
            performance={}
            for key in ("external_process_wall_ns","setup_ns","prefill_ns","decode_loop_ns"):
                nv=statistics.median(x["native"][key] for x in pair);rv=statistics.median(x["reference"][key] for x in pair)
                performance[key]={"native_median_ns":nv,"reference_median_ns":rv,"reference_over_native":rv/nv if nv>0 else None}
        records.append(dict(task=t,prompt_tokens=len(ids),effective_output_budget=steps,quality_and_answer_qualified=qualified,performance_only_if_quality_qualified=performance,pairs=pair))
        print(t["id"],"prompt",len(ids),"quality",qualified,"answer",repr(pair[0]["native"].get("final_answer_text",pair[0]["native"]["complete_decoded_text"])),flush=True)
    result=dict(schema=1,binary_sha256=digest(a.binary),model_sha256=SHA,c_test_consumer_sha256=digest(a.c_consumer),task_cache_sha256=digest(a.cache),scope="small predeclared synthetic chat task accuracy; matched explicit serial CPU mode; fresh processes uncontrolled OS cache; model-resident prefill/decode not warm process reuse",quality_only=a.quality_only,completion_budget=a.completion_budget,completion_budget_cap=COMPLETION_CAP if a.completion_budget else None,selected_task_ids=[v["task"]["id"] for v in selected],actual_tasks=len(records),actual_exact_and_answer_passed=sum(r["quality_and_answer_qualified"]for r in records),whole_model_quality_gate_passed=False,default_changed=False,original_unchanged=digest(a.model)==SHA,records=records)
    with a.output.open("x") as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="records"}))
if __name__=="__main__":main()
