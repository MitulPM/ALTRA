#!/usr/bin/env python3
"""Actual closed-label likelihoods vs identical official Qwen2.5 model, not classification accuracy."""
import argparse,hashlib,json,math,subprocess,socket,tempfile,time,urllib.request
from pathlib import Path
SHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
SIZE=675710816
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,server,model):
    assert model.stat().st_size==SIZE and digest(model)==SHA
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def req(path,payload=None):
        q=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if payload is None else json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
        with op.open(q,timeout=120) as res:return json.load(res)
    def native(*args,ok=True):
        result=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=240)
        if ok:
            assert result.returncode==0,(args,result.returncode,result.stderr[-400:]);return json.loads(result.stdout)
        assert result.returncode!=0 and not result.stdout
    def tok(text):return req("/tokenize",{"content":text,"add_special":False,"parse_special":True})["tokens"]
    def prob(ids,target):
        for count in (256,4096):
            r=req("/completion",{"prompt":ids,"n_predict":1,"temperature":0,"top_k":0,"top_p":1,"min_p":0,"repeat_penalty":1,"seed":1,"cache_prompt":False,"return_tokens":True,"n_probs":count,"post_sampling_probs":False})
            p=r["completion_probabilities"][0]
            match=[x for x in p["top_logprobs"] if x["id"]==target]
            if len(match)==1:return match[0]["logprob"],p["id"]
        raise AssertionError(("reference target absent",target))
    argv=[server,"-m",model,"--host","127.0.0.1","--port",str(port),"-ngl","0","-t","1","-tb","1","-np","1","-c","256","-b","32","-ub","32","--offline","--no-prefill-assistant","--no-reasoning-preserve","--no-context-shift","--no-cache-prompt","-ctk","f32","-ctv","f32","-fa","off"]
    records=[];strict_failures=[]
    with tempfile.TemporaryFile() as log:
        child=subprocess.Popen(argv,stdout=log,stderr=log)
        try:
            for _ in range(200):
                try:
                    if req("/health").get("status")=="ok":break
                except Exception:pass
                assert child.poll() is None
                time.sleep(.2)
            else:raise RuntimeError("startup timeout")
            for question,labels in [("My card was charged twice. Choose the department.",["billing","technical support"]),("Order number is 123. Is the number supplied?",["yes","no"])]:
                receipt=native("qwen-classify",model,SHA,256,question,*labels)
                instruction="Return exactly one permitted label: "+", ".join(labels)+"."
                rendered=f"<|im_start|>system\n{instruction}<|im_end|>\n<|im_start|>user\n{question}<|im_end|>\n<|im_start|>assistant\n"
                ids=tok(rendered)
                assert receipt["prompt_ids"]==ids and receipt["includes_eos"] and receipt["teacher_forced"]
                assert not receipt["learned_classifier"] and not receipt["calibrated_confidence"] and not receipt["executed_tools"] and receipt["generated_tokens"]==0
                sums=[];errors=[]
                for label,row in zip(labels,receipt["candidates"],strict=True):
                    assert row["label"]==label
                    expected=tok(rendered+label+"<|im_end|>\n")
                    assert expected[:len(ids)]==ids
                    end=expected.index(151645,len(ids))
                    targets=expected[len(ids):end+1]
                    assert row["token_ids"]==targets
                    values=[];native_values=[]
                    for i,(target,position) in enumerate(zip(targets,row["positions"],strict=True)):
                        lp,greedy=prob(ids+targets[:i],target)
                        assert target==position["id"]
                        # Recompute from a separate ordinary native raw-logit
                        # entry point, not the classifier's own aggregate.
                        raw=subprocess.check_output([binary,"llama-score-ids",str(model),"256","q8zen4",*map(str,ids+targets[:i])],stderr=subprocess.DEVNULL,timeout=180).decode().splitlines()
                        assert len(raw)==151936
                        logits=[]
                        for j,line in enumerate(raw):
                            token,value=line.split();assert int(token)==j and math.isfinite(float(value));logits.append(float(value))
                        high=max(logits);native_lp=logits[target]-high-math.log(sum(math.exp(x-high) for x in logits))
                        native_greedy=logits.index(high)
                        assert abs(native_lp-position["log_probability"])<1e-5 and native_greedy==position["greedy_id"]
                        native_values.append(native_lp)
                        error=abs(lp-position["log_probability"])
                        if error>=.05 or greedy!=position["greedy_id"]:
                            strict_failures.append({"label":label,"position":i,"target":target,"reference_log_probability":lp,"native_log_probability":position["log_probability"],"absolute_error":error,"greedy_id_matches":greedy==position["greedy_id"]})
                        errors.append(error);values.append(lp)
                    sums.append(sum(values));assert abs(sum(p["log_probability"] for p in row["positions"])-row["sequence_log_probability"])<1e-6 and abs(sum(native_values)-row["sequence_log_probability"])<1e-5
                top=max(sums);weights=[math.exp(x-top) for x in sums];norm=sum(weights)
                if receipt["selected_label"]!=labels[max(range(len(labels)),key=lambda i:sums[i])]:
                    strict_failures.append({"question":question,"reason":"reference candidate ranking differs"})
                native_sums=[row["sequence_log_probability"] for row in receipt["candidates"]]
                assert receipt["selected_label"]==labels[max(range(len(labels)),key=lambda i:native_sums[i])]
                nm=max(native_sums);nw=[math.exp(x-nm) for x in native_sums];nn=sum(nw)
                for row,w,native_w in zip(receipt["candidates"],weights,nw,strict=True):
                    assert abs(row["candidate_set_probability"]-native_w/nn)<1e-8
                    if abs(row["candidate_set_probability"]-w/norm)>=.035:
                        strict_failures.append({"label":row["label"],"reason":"reference candidate probability differs","absolute_error":abs(row["candidate_set_probability"]-w/norm)})
                assert abs(sum(r["candidate_set_probability"] for r in receipt["candidates"])-1)<1e-8
                records.append({"question":question,"labels":labels,"selected_label":receipt["selected_label"],"reference_log_probability_max_abs_error":max(errors),"candidate_set_probability":[r["candidate_set_probability"] for r in receipt["candidates"]]})
            for args in [(model,"0"*64,256,"x","yes","no"),(model,SHA,0,"x","yes","no"),(model,SHA,2,"x","yes","no"),(model,SHA,256,"x","yes","yes"),(model,SHA,256,"x","yes"),(model,SHA,256,"x","yes","<|im_end|>"),(model,SHA,256,"<|im_start|>","yes","no"),(model,SHA,256,"x","yes"," no"),(model,SHA,257,"x","yes","no")]:
                native("qwen-classify",*args,ok=False)
            assert digest(model)==SHA
            return {"schema":1,"source_sha256":SHA,"actual_reference":subprocess.check_output([server,"--version"],stderr=subprocess.STDOUT).decode(),"cases":records,"refusals":9,"source_unchanged":True,"accuracy_claim":False,"confidence_calibration_claim":False,"raw_native_integrity_passed":True,"strict_reference_passed":not strict_failures,"strict_reference_failures":strict_failures,"strict_token_log_probability_tolerance":.05,"strict_candidate_probability_tolerance":.035}
        finally:
            child.terminate()
            try:child.wait(timeout=15)
            except subprocess.TimeoutExpired:child.kill();child.wait()
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("altra","llama-server","model","output"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--functional-only",action="store_true",help="record strict reference failure explicitly; pass only the separate native integrity checks")
    a=p.parse_args();result=verify(a.altra.resolve(),a.llama_server.resolve(),a.model.resolve());a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))

    if not result["strict_reference_passed"] and not a.functional_only:raise SystemExit(1)
