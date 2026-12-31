#!/usr/bin/env python3
"""Actual author-pinned Qwen Coder-Instruct experimental raw FIM witness.

The publisher recommends BASE Coder for FIM; this is deliberately the author
Instruct GGUF, not base-FIM quality/adoption. Compare exact PSM token IDs,
ordinary native continuation, and conditional teacher-forced log probabilities
against pinned independent llama.cpp b13368 on the identical artifact.
"""
import argparse,hashlib,json,math,os,socket,subprocess,tempfile,time,urllib.request
from pathlib import Path
SHA="e1a77721fa97d412f121878223eec81fb4ae6f271e18f922d746711f67b344d1"
SIZE=675710848
STOP={151659,151661,151662,151663,151664,151643,151645}
CASES=[("def add(a, b):\n    return ","\n","a + b"),
       ("def square(x):\n    ","\n\nprint(square(4))\n","return x * x"),
       ("# नमस्ते 🌍\r\n\t","\r\n# 尾",""),
       ("","x = 1\n",""),("x = 1\n","", "")]
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,server,model,wrong_model=None):
    assert model.stat().st_size==SIZE and sha(model)==SHA
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def request(path,payload=None):
        req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode(),headers={"Content-Type":"application/json"})
        with op.open(req,timeout=120) as response:return json.load(response)
    def native(*args,ok=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=180)
        if ok:assert p.returncode==0,(args[0],p.returncode,p.stderr[-500:]);return json.loads(p.stdout)
        assert p.returncode!=0 and not p.stdout,(args[0],p.returncode,p.stdout[:100])
    def completion(ids,n,probs=16):
        return request("/completion",{"prompt":ids,"n_predict":n,"temperature":0,"top_k":0,"top_p":1,"min_p":0,
            "repeat_penalty":1,"seed":1,"cache_prompt":False,"return_tokens":True,"n_probs":probs,"post_sampling_probs":False})
    argv=[str(server),"-m",str(model),"--host","127.0.0.1","--port",str(port),"-ngl","0","-t","1","-tb","1","-np","1",
          "-c","128","-b","32","-ub","32","--offline","--no-prefill-assistant","--no-reasoning-preserve","--no-context-shift","--no-cache-prompt","-ctk","f32","-ctv","f32","-fa","off"]
    records=[];refusals=[]
    with tempfile.TemporaryDirectory(prefix="altra-fim-proof-") as tmp,tempfile.TemporaryFile() as log:
        d=Path(tmp);prefix=d/"prefix.txt";suffix=d/"suffix.txt";target=d/"target.txt"
        child=subprocess.Popen(argv,stdout=log,stderr=log)
        try:
            for _ in range(200):
                try:
                    if request("/health").get("status")=="ok":break
                except Exception:pass
                if child.poll() is not None:raise RuntimeError("comparator startup refused")
                time.sleep(.2)
            else:raise RuntimeError("comparator startup timeout")
            for i,(a,b,c) in enumerate(CASES):
                prefix.write_bytes(a.encode());suffix.write_bytes(b.encode());target.write_bytes(c.encode())
                rendered="<|fim_prefix|>"+a+"<|fim_suffix|>"+b+"<|fim_middle|>"
                expected=request("/tokenize",{"content":rendered,"add_special":False,"parse_special":True})["tokens"]
                info=native("qwen-fim-inspect",model,SHA,128,prefix,suffix)
                assert info["token_ids"]==expected and info["rendered_text"]==rendered and not info["payload_mapped"] and not info["truncation"] and info["instruct_experimental"]
                assert expected[0]==151659 and expected[-1]==151660 and expected.count(151661)==1
                rec={"case":i,"prompt_ids":expected,"exact_psm":True,"prefix_bytes":len(a.encode()),"suffix_bytes":len(b.encode())}
                if i<2:
                    p=native("qwen-fim",model,SHA,128,4,prefix,suffix)
                    r=completion(expected,4)
                    # The reference may omit a stop token from completion
                    # tokens; its per-position probabilities still expose id.
                    comp=r["completion_probabilities"];ref=[x["id"] for x in comp]
                    wanted=[];stop=None
                    for token in ref:
                        if token in STOP:stop=token;break
                        assert token<151643
                        wanted.append(token)
                    # If reference suppresses terminal EOS entirely, only
                    # compare the exact ordinary IDs and finish reason.
                    assert p["token_ids"]==wanted,(i,p["token_ids"],wanted)
                    if stop is not None:assert p["stop_id"]==stop and p["finish_reason"]=="model-stop"
                    elif len(wanted)==4:assert p["stop_id"] is None and p["finish_reason"]=="length"
                    else:assert r["stop_type"]=="eos" and p["stop_id"] in STOP
                    assert bytes.fromhex(p["insert_bytes_hex"])==p["insert_text"].encode() and p["insert_text"] and not p["executed_code"] and not p["quality_validated"]
                    rec["native_generated_ids"]=p["token_ids"];rec["reference_generated_ids"]=wanted;rec["insertion"]=p["insert_text"];rec["stop_id"]=p["stop_id"]
                    scored=native("qwen-fim-score",model,SHA,128,target,prefix,suffix)
                    want_ids=request("/tokenize",{"content":c,"add_special":False,"parse_special":False})["tokens"]
                    assert scored["prompt_ids"]==expected and scored["target_ids"]==want_ids and scored["teacher_forced"] and scored["generated_tokens"]==0
                    assert len(scored["positions"])==len(want_ids)>0
                    errors=[]
                    for position,target_id in enumerate(want_ids):
                        answer=completion(expected+want_ids[:position],1,256)
                        probs=answer["completion_probabilities"][0]
                        choices=probs["top_logprobs"]
                        if target_id not in [x["id"] for x in choices]:
                            # Explicit bounded top-4096 fallback; no invented
                            # probability if target lies outside returned list.
                            answer=completion(expected+want_ids[:position],1,4096)
                            probs=answer["completion_probabilities"][0];choices=probs["top_logprobs"]
                        match=[x for x in choices if x["id"]==target_id]
                        assert len(match)==1,(i,position,"reference target absent")
                        actual=scored["positions"][position]
                        assert actual["target_id"]==target_id and actual["greedy_id"]==probs["id"]
                        err=abs(actual["log_probability"]-match[0]["logprob"])
                        assert math.isfinite(actual["log_probability"]) and err<.05,(i,position,err)
                        errors.append(err)
                    nll=-sum(x["log_probability"] for x in scored["positions"])/len(want_ids)
                    assert abs(nll-scored["mean_nll"])<1e-6
                    rec["scored_target_ids"]=want_ids;rec["reference_target_log_probability_max_abs_error"]=max(errors);rec["mean_nll"]=nll
                records.append(rec)
            prefix.write_text("x = ");suffix.write_text("\n");target.write_text("1")
            for label,args in [
                ("wrong-pin",("qwen-fim-inspect",model,"0"*64,128,prefix,suffix)),
                ("context-zero",("qwen-fim-inspect",model,SHA,0,prefix,suffix)),
                ("context-underflow",("qwen-fim",model,SHA,3,1,prefix,suffix)),
                ("budget-zero",("qwen-fim",model,SHA,128,0,prefix,suffix)),
                ("budget-too-large",("qwen-fim",model,SHA,128,65,prefix,suffix)),
                ("ordinary-identity-not-broadened",("llama-run-ids",model,128,1,"q8zen4",9707))]:
                native(*args,ok=False);refusals.append(label)
            for literal in ("<|fim_middle|>","<|im_start|>","<tool_call>","<|repo_name|>"):
                prefix.write_text(literal);native("qwen-fim-inspect",model,SHA,128,prefix,suffix,ok=False);refusals.append("control-marker-"+literal)
            prefix.write_bytes(b"\xff");native("qwen-fim-inspect",model,SHA,128,prefix,suffix,ok=False);refusals.append("invalid-utf8")
            prefix.write_bytes(b"a\x00b");native("qwen-fim-inspect",model,SHA,128,prefix,suffix,ok=False);refusals.append("nul")
            prefix.write_text("x");link=d/"symlink";link.symlink_to(prefix)
            native("qwen-fim-inspect",model,SHA,128,link,suffix,ok=False);refusals.append("symlink-input")
            target.write_text("<|fim_prefix|>");native("qwen-fim-score",model,SHA,128,target,prefix,suffix,ok=False);refusals.append("target-control-marker")
            prefix.write_bytes(b"");suffix.write_bytes(b"");native("qwen-fim-inspect",model,SHA,128,prefix,suffix,ok=False);refusals.append("both-empty")
            if wrong_model is not None:
                prefix.write_text("x");native("qwen-fim-inspect",wrong_model,SHA,128,prefix,suffix,ok=False);refusals.append("different-qwen-model")
            assert sha(model)==SHA
            return {"schema":1,"source_sha256":SHA,"artifact_bytes":SIZE,"exact_official_author_instruct":True,"publisher_base_fim_recommended":True,
                    "reference_version":subprocess.check_output([str(server),"--version"],stderr=subprocess.STDOUT).decode(errors="replace"),
                    "prefix_suffix_middle_cases":records,"refusals":refusals,"original_unchanged":True,"quality_claim":False,
                    "scope":"Explicit experimental single-file PSM FIM, exact publisher Coder-Instruct GGUF, native CPU Q8 Zen4 arithmetic, actual raw generation and teacher-forced likelihood vs pinned comparator; not publisher base-FIM quality, IDE/MCP/repo-wide editing or code execution"}
        finally:
            child.terminate()
            try:child.wait(timeout=15)
            except subprocess.TimeoutExpired:child.kill();child.wait()
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("altra","llama-server","model"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--wrong-model",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    result=verify(a.altra.resolve(),a.llama_server.resolve(),a.model.resolve(),a.wrong_model.resolve() if a.wrong_model else None)
    a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
