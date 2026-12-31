#!/usr/bin/env python3
"""Actual pinned CPU autoregressive and reference-aligned score/state witness.

One streamed independent comparator run per prompt retains all vocabulary
distributions without storing huge JSON batches in memory. Model processes
are sequential; native forced replay is independent from free generation.
"""
import argparse,gzip,hashlib,json,math,secrets,socket,struct,subprocess,tempfile,time,urllib.request
from pathlib import Path
from verify_dense_reference_score import SHA,VOCAB,FLAGS,BASE,identity,digest,metrics,lognorm

PROMPTS={"bos":[124894],"hello":[124894,35808],"raw-mixed":[124894,1,10,16,22,229,25,358]}
STEPS=8
KL=1e-12
LP=2e-6
EXPECTED_SERVER="83e9fb9dc312deff07f9fc13b8d1d1bba6c0f4831e0120f48ce020832ab2b006"
def sha(b):return hashlib.sha256(b).hexdigest()
def best(v):return max(range(len(v)),key=lambda i:(v[i],-i))
def main(a):
    model=a.model.resolve();binary=a.binary.resolve();server=a.server.resolve()
    assert digest(model)==SHA and digest(server)==EXPECTED_SERVER and not a.output.exists()
    a.vectors.mkdir(mode=0o700,parents=False,exist_ok=False)
    report={"schema":1,"status":"incomplete","binary_sha256":digest(binary),"model_sha256":SHA,"comparator":identity(server),"comparator_flags":FLAGS,
            "sampling":BASE,"predeclared_bounds":{"reference_to_native_kl":KL,"normalized_logprob_max_abs":LP},
            "scope":"three public raw-ID prompts, actual streamed reference free generation, native free and separate teacher-forced replay; exact local committed-state digest only, not reference-state equivalence or broad task quality",
            "requested_steps":STEPS,"default_changed":False,"whole_model_quality_gate_passed":False,"cases":[]}
    def save():a.output.write_text(json.dumps(report,indent=2)+"\n")
    def vector(name,raw):
        path=a.vectors/(name+".gz")
        with path.open("xb") as f:
            with gzip.GzipFile(fileobj=f,filename="",mode="wb",mtime=0) as z:z.write(raw)
        return {"file":path.name,"raw_sha256":sha(raw),"gzip_sha256":digest(path),"raw_bytes":len(raw)}
    save()
    def call(*args,ok=True):
        r=subprocess.run([binary,"lfm-contract-generate",*map(str,args)],capture_output=True,timeout=300)
        assert (r.returncode==0 if ok else r.returncode==2),(r.returncode,r.stderr[-2500:],r.stdout[:500])
        if not ok:assert not r.stdout
        return json.loads(r.stdout) if ok else None
    missing=a.vectors/"nonexistent.gguf"
    for args in ((missing,"0"*64,"free",8,1,124894),(missing,SHA,"unknown",8,1,124894),
                 (missing,SHA,"free",17,1,124894),(missing,SHA,"free",8,2,124894),
                 (missing,SHA,"free",8,1,128000),(missing,SHA,"replay",2,1,124894,124900,1),
                 (missing,SHA,"free",8,122,*([1]*122))):
        call(*args,ok=False)
    report["pre_model_refusals"]=7;save()
    ref_rows={}
    with tempfile.TemporaryFile() as log:
        sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
        proc=subprocess.Popen([server,"-m",model,"--host","127.0.0.1","--port",str(port),"--api-key",key,*FLAGS],stdout=log,stderr=log)
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));url=f"http://127.0.0.1:{port}"
        def request(path,payload=None):
            req=urllib.request.Request(url+path,data=None if payload is None else json.dumps(payload).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+key})
            return opener.open(req,timeout=180)
        try:
            for _ in range(300):
                if proc.poll() is not None:log.seek(0);raise RuntimeError(log.read()[-4000:].decode(errors="replace"))
                try:
                    with request("/health") as f:
                        if json.load(f).get("status")=="ok":break
                except OSError:pass
                time.sleep(.2)
            else:raise RuntimeError("reference startup timed out")
            for name,prompt in PROMPTS.items():
                rec={"name":name,"prompt_ids":prompt,"reference_ids":[],"reference_rows":[]};report["cases"].append(rec);save()
                scores=[];finished=False
                with request("/completion",{**BASE,"prompt":prompt,"n_predict":STEPS,"n_probs":VOCAB,"post_sampling_probs":False,"stream":True}) as f:
                    while True:
                        line=f.readline(64*1024*1024+1)
                        if not line:break
                        assert len(line)<=64*1024*1024
                        if not line.startswith(b"data: "):continue
                        payload=line[6:].strip()
                        if payload==b"[DONE]":continue
                        event=json.loads(payload)
                        if event.get("stop"):
                            assert not event.get("tokens") and event.get("tokens_predicted")==len(scores)
                            rec["reference_finish_type"]=event.get("stop_type");finished=True;break
                        ids=event.get("tokens");entries=event.get("completion_probabilities")
                        assert isinstance(ids,list) and len(ids)==1 and len(entries)==1
                        token=ids[0];assert 0<=token<VOCAB and entries[0]["id"]==token
                        values=[None]*VOCAB
                        assert len(entries[0]["top_logprobs"])==VOCAB
                        for e in entries[0]["top_logprobs"]:
                            i=e["id"];v=e["logprob"];assert 0<=i<VOCAB and values[i] is None and math.isfinite(v);values[i]=v
                        assert all(v is not None for v in values) and best(values)==token
                        count=len(scores);rec["reference_ids"].append(token)
                        rec["reference_rows"].append({"prefix_ids":prompt+rec["reference_ids"][:-1],"greedy_id":token,"vector":vector(f"{name}-reference-{count}",struct.pack(f"<{VOCAB}d",*values))})
                        scores.append(values);save()
                assert finished and 0<len(scores)<=STEPS and (len(scores)==STEPS or rec["reference_ids"][-1]==124900)
                ref_rows[name]=scores;save()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
    # The reference process is gone before any native mapping is admitted.
    assert digest(model)==SHA
    for rec in report["cases"]:
        name=rec["name"];prompt=rec["prompt_ids"];reference_ids=rec["reference_ids"];scores=ref_rows.pop(name)
        runs={}
        for mode,steps,ids in (("free",STEPS,prompt),("replay",len(reference_ids),prompt+reference_ids)):
            native=call(model,SHA,mode,steps,len(prompt),*ids)
            assert native["artifact_sha256"]==SHA and native["context"]==128 and native["workers"]==1 and native["requested_tokens"]==steps and native["prompt_tokens"]==len(prompt)
            assert native["teacher_forced"]==(mode=="replay") and native["source_unchanged"] and not native["default_changed"] and not native["whole_model_quality_gate_passed"]
            generated=native["generated_or_replayed_ids"];assert 0<len(generated)<=steps and len(native["predictions"])==len(generated)
            if mode=="replay":assert generated==reference_ids
            assert native["finish_reason"]==("eos" if generated[-1]==124900 else "length")
            assert len(generated)==steps or generated[-1]==124900
            rows=[]
            for i,(tok,entry) in enumerate(zip(generated,native["predictions"])):
                pred=entry["prediction"];pos=len(prompt)+i
                assert pred["position"]==pos and pred["target_id"]==tok and pred["input_id"]==(prompt[-1] if i==0 else generated[i-1])
                assert entry["state_bytes"]==(8*pos*512*2+30*2*2048)*4 and len(entry["state_sha256"])==64
                raw=bytes.fromhex(pred["logits_f32le_hex"]);assert len(raw)==VOCAB*4 and sha(raw)==pred["logits_f32le_sha256"]
                values=struct.unpack(f"<{VOCAB}f",raw);assert all(map(math.isfinite,values)) and best(values)==pred["greedy_id"]
                if mode=="free":assert tok==pred["greedy_id"]
                lp,_=lognorm(values);assert abs(lp[tok]-pred["target_log_probability"])<1e-7
                row={"prefix_ids":prompt+generated[:i],"token_id":tok,"native_greedy_id":pred["greedy_id"],"state_sha256":entry["state_sha256"],"state_bytes":entry["state_bytes"],"vector":vector(f"{name}-{mode}-{i}",raw)}
                if mode=="replay" or (i<len(scores) and generated[:i]==reference_ids[:i]):
                    q=metrics(scores[i],values);q.pop("reference_target_log_probability");q.pop("native_target_log_probability")
                    row.update(q);row["reference_greedy_id"]=reference_ids[i]
                    row["strict_numeric_pass"]=(pred["greedy_id"]==reference_ids[i] and q["reference_to_native_kl"]<=KL and q["normalized_logprob_max_abs"]<=LP)
                rows.append(row)
            runs[mode]={"ids":generated,"rows":rows};rec["native"]=runs;save()
        rec["free_exact_ids"]=runs["free"]["ids"]==reference_ids
        paired=0
        for free,replay in zip(runs["free"]["rows"],runs["replay"]["rows"]):
            if free["prefix_ids"]!=replay["prefix_ids"]:break
            assert free["state_sha256"]==replay["state_sha256"] and free["vector"]["raw_sha256"]==replay["vector"]["raw_sha256"]
            paired+=1
        rec["identical_native_commit_and_score_boundaries"]=paired
        rec["full_reference_distribution_gate_passed"]=all(row["strict_numeric_pass"] for row in runs["replay"]["rows"])
        rec["scoped_passed"]=rec["free_exact_ids"] and paired==len(reference_ids) and rec["full_reference_distribution_gate_passed"];save()
    assert digest(model)==SHA and digest(binary)==report["binary_sha256"]
    report["source_unchanged"]=True
    report["actual_reference_steps"]=sum(len(x["reference_ids"]) for x in report["cases"])
    report["actual_aligned_logprob_values"]=VOCAB*report["actual_reference_steps"]
    report["scoped_passed"]=all(r["scoped_passed"] for r in report["cases"]) and report["actual_reference_steps"]==len(PROMPTS)*STEPS
    report["status"]="passed-scoped" if report["scoped_passed"] else "held"
    save()
    print(json.dumps({k:report[k] for k in ("status","actual_reference_steps","actual_aligned_logprob_values","scoped_passed","whole_model_quality_gate_passed")}))
    return 0 if report["scoped_passed"] else 2
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("binary","model","server","output","vectors"):p.add_argument("--"+key,required=True,type=Path)
    raise SystemExit(main(p.parse_args()))
