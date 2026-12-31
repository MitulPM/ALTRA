#!/usr/bin/env python3
"""Real loopback API wire subset, exact pinned model and direct native CLI oracle.

Uses the Python standard HTTP client; not a claim of SDK/agent, chat, streaming
or general OpenAI/Anthropic API compatibility. No external calls or stored key.
"""
import hashlib
import http.client
import json
import re
import secrets
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if len(sys.argv) != 3:
    raise SystemExit("usage: verify_openai_subset.py /absolute/altra /absolute/stories.gguf")
binary,model=map(lambda p: str(Path(p).resolve()),sys.argv[1:])
MODEL_ID="tinystories-llama-reference"
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
env={"PATH":"/usr/bin:/bin","LC_ALL":"C","ALTRA_HTTP_TOKEN":secrets.token_hex(32)}
assert hashlib.sha256(Path(model).read_bytes()).hexdigest()==SHA

def server_start(path,n):
    p=subprocess.Popen([binary,"serve-local",str(path),"0",str(n)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        ready,_,_=select.select([p.stderr],[],[],30)
        assert ready,"no readiness"
        line=p.stderr.readline().decode().strip()
        match=re.search(r"http://127\.0\.0\.1:(\d+)",line)
        assert match and env["ALTRA_HTTP_TOKEN"] not in line,(line,p.poll())
        port=int(match.group(1))
        binds=[ln.split()[1] for ln in Path("/proc/net/tcp").read_text().splitlines()[1:]
               if ln.split()[1].endswith(f":{port:04X}") and ln.split()[3]=="0A"]
        assert binds==[f"0100007F:{port:04X}"],binds
        return p,port
    except BaseException:
        p.kill();p.wait()
        raise

def request(port,method,path,body=None,auth=True,headers=None):
    h={"Authorization":"Bearer "+env["ALTRA_HTTP_TOKEN"]} if auth else {}
    if body is not None:
        h["Content-Type"]="application/json"
        if not isinstance(body,bytes):body=json.dumps(body,separators=(",",":")).encode()
    if headers:h.update(headers)
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=20)
    try:
        c.request(method,path,body=body,headers=h)
        response=c.getresponse()
        data=response.read()
        assert response.getheader("Content-Type")=="application/json"
        assert response.getheader("Cache-Control")=="no-store"
        assert response.getheader("Connection")=="close"
        assert int(response.getheader("Content-Length"))==len(data)
        return response.status,json.loads(data.decode("utf-8")),response.getheader("WWW-Authenticate")
    finally:c.close()

def expect_error(port,method,path,status,code,body=None,auth=True,headers=None):
    actual,res,challenge=request(port,method,path,body,auth,headers)
    assert actual==status,(actual,res,status,code)
    error=res["error"]
    assert set(error)=={"message","type","param","code"},error
    assert error["code"]==code and isinstance(error["message"],str)
    if status==401:assert challenge=="Bearer"
    return error

def completion_req(port,prompt,steps,extra=None):
    payload={"model":MODEL_ID,"prompt":prompt,"max_tokens":steps,"temperature":0}
    if extra:payload.update(extra)
    status,res,_=request(port,"POST","/v1/completions",payload)
    assert status==200,res
    assert res["object"]=="text_completion" and res["model"]==MODEL_ID
    assert re.fullmatch(r"cmpl-altra-[0-9a-f]{32}",res["id"]),res
    assert type(res["created"]) is int and abs(res["created"]-int(time.time()))<120
    assert len(res["choices"])==1
    choice=res["choices"][0]
    assert choice["index"]==0 and choice["logprobs"] is None
    prompt_ids=list(map(int,subprocess.check_output([binary,"tokenize",model,prompt],timeout=30).split())) if isinstance(prompt,str) else prompt
    ids=list(map(int,subprocess.check_output([binary,"run-ids",model,str(steps),*map(str,prompt_ids)],timeout=30).split()))
    text=subprocess.check_output([binary,"detokenize",model,*map(str,ids)],timeout=30).decode("utf-8")
    assert choice["text"]==text,(choice["text"],text)
    assert choice["finish_reason"]==("stop" if ids[-1]==2 else "length")
    assert res["usage"]=={"prompt_tokens":len(prompt_ids),"completion_tokens":len(ids),"total_tokens":len(prompt_ids)+len(ids)}
    return res

# exact connection count ensures normal service shutdown is part of the test.
p,port=server_start(model,20)
try:
    status,models,_=request(port,"GET","/v1/models")
    assert status==200 and models["object"]=="list"
    assert len(models["data"])==1
    entry=models["data"][0]
    assert entry["id"]==MODEL_ID and entry["object"]=="model" and entry["owned_by"]=="altra"
    assert abs(entry["created"]-int(time.time()))<120
    expect_error(port,"GET","/v1/models",401,"invalid_api_key",auth=False)
    expect_error(port,"GET","/v1/models",403,"forbidden_origin",headers={"Origin":"https://evil.invalid"})
    expect_error(port,"GET","/v1/models",400,"invalid_request",headers={"Host":"evil.invalid"})
    expect_error(port,"POST","/v1/chat/completions",404,"unsupported_endpoint",{})
    expect_error(port,"POST","/v1/responses",404,"unsupported_endpoint",{})
    expect_error(port,"POST","/v1/messages",404,"unsupported_endpoint",{})
    good={"model":MODEL_ID,"prompt":[1,9038,2501],"max_tokens":8}
    expect_error(port,"POST","/v1/completions",401,"invalid_api_key",good,auth=False)
    expect_error(port,"POST","/v1/completions",404,"model_not_found",dict(good,model="other"))
    expect_error(port,"POST","/v1/completions",400,"invalid_stream_parameter",dict(good,stream=1))
    expect_error(port,"POST","/v1/completions",400,"invalid_text_prompt",dict(good,prompt="a"*1025))
    expect_error(port,"POST","/v1/completions",400,"raw_token_prompt_required",dict(good,prompt=[[1],[2]]))
    expect_error(port,"POST","/v1/completions",400,"max_tokens_out_of_range",dict(good,max_tokens=17))
    expect_error(port,"POST","/v1/completions",400,"greedy_only",dict(good,temperature=0.01))
    expect_error(port,"POST","/v1/completions",400,"unsupported_parameter",dict(good,stop=["X"]))
    expect_error(port,"POST","/v1/completions",400,"duplicate_parameter",
        b'{"model":"tinystories-llama-reference","prompt":[1],"max_tokens":1,"max_tokens":2}')
    first=completion_req(port,good["prompt"],8,{"stream":False,"top_p":1,"n":1,"frequency_penalty":0,"presence_penalty":0,"echo":False})
    second=completion_req(port,good["prompt"],8)
    text=completion_req(port,"Once upon",8)
    empty=completion_req(port,"",2)
    assert empty["usage"]["prompt_tokens"]==1
    assert first["id"]!=second["id"]
    assert first["choices"]==second["choices"] and first["usage"]==second["usage"]
    out,err=p.communicate(timeout=20)
    assert p.returncode==0 and out==b"" and env["ALTRA_HTTP_TOKEN"].encode() not in err
    print("20 actual authenticated connection checks; pinned model list, raw-token and text completion schema, direct native token/text parity, unique IDs, usage, strict bad input, invalid stream type/chat/Responses/Anthropic refusals; clean exit")
finally:
    if p.poll() is None:p.kill();p.wait()

# A disposable, same-shape mutated file verifies the new text API won't claim
# arbitrary model provenance. Legacy shape-based raw serving remains separate.
with tempfile.TemporaryDirectory(prefix="altra-openai-") as tmp:
    changed=Path(tmp)/"changed.gguf"
    raw=bytearray(Path(model).read_bytes());raw[-1]^=1
    changed.write_bytes(raw)
    assert hashlib.sha256(raw).hexdigest()!=SHA
    p,port=server_start(changed,4)
    try:
        status,res,_=request(port,"GET","/v1/models")
        assert status==200 and res=={"object":"list","data":[]}
        expect_error(port,"POST","/v1/completions",503,"model_unavailable",
            {"model":MODEL_ID,"prompt":[1],"max_tokens":1})
        expect_error(port,"POST","/v1/completions",503,"model_unavailable",
            {"model":MODEL_ID,"prompt":[1],"max_tokens":1,"stream":True})
        status,res,_=request(port,"POST","/altra/v1/generate",{"input_ids":[1],"max_tokens":1})
        assert status==200 and len(res["token_ids"])==1
        out,err=p.communicate(timeout=20)
        assert p.returncode==0 and out==b"" and env["ALTRA_HTTP_TOKEN"].encode() not in err
        print("Disposable modified same-shape artifact: OpenAI list empty and both streaming/nonstream completion refused; legacy raw route still works")
    finally:
        if p.poll() is None:p.kill();p.wait()
