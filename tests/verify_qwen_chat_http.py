#!/usr/bin/env python3
"""Source-exact separate profile contract and actual native resident Qwen chat witness."""
import argparse, hashlib, http.client, json, os, re, select, subprocess, time, secrets
from pathlib import Path
import verify_openapi_contract as fixed
ROOT=Path(__file__).resolve().parents[1]
SPEC=json.loads((ROOT/"docs/openapi-qwen-chat-v1.json").read_text())
SHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
MODEL="qwen25-pinned-q8"

def resolve(obj,doc=SPEC):
    if isinstance(obj,dict):
        if "$ref" in obj:
            path=obj["$ref"].split("#",1);source=fixed.SPEC if path[0]=="openapi-v1.json" else doc
            node=source
            for part in path[1].split("/")[1:]:node=node[part.replace("~1","/").replace("~0","~")]
            return resolve(node,source)
        return {k:resolve(v,doc) for k,v in obj.items()}
    if isinstance(obj,list):return [resolve(v,doc) for v in obj]
    return obj
def conforms(data,schema):
    return fixed.valid(data,resolve(schema))

def audit():
    assert fixed.audit()==10
    assert SPEC["openapi"]=="3.1.0" and SPEC["info"]["version"]=="1.1.0"
    assert SPEC["security"]==[{"localBearer":[]}] and SPEC["x-altra-streaming"] is True
    src=(ROOT/"src/local_http.blood").read_text()
    base=set(re.findall(r'"(GET|POST) (/[\w/-]+) HTTP/1\.1"=>\.Some',src))
    extension=re.findall(r'if qwen_chat&&lines\[0\]=="(GET|POST) (/[\w/-]+) HTTP/1\.1"\{\.Some\(\.OpenAIChatCompletions\)\}',src)
    assert extension==[("POST","/v1/chat/completions")]
    wanted=(base-{("POST","/v1/completions")})|set(extension)
    actual={(method.upper(),path) for path,item in SPEC["paths"].items() for method in resolve(item)}
    assert actual==wanted and len(actual)==10
    schema=SPEC["components"]["schemas"]["ChatRequest"]
    good={"model":MODEL,"messages":[{"role":"user","content":"Hi"}]}
    assert conforms(good,schema)
    assert conforms(dict(good,max_completion_tokens=16),schema)
    assert not conforms(dict(good,max_tokens=2,max_completion_tokens=2),schema)
    assert not conforms(dict(good,max_completion_tokens=17),schema)
    for bad in [dict(good,stream=1),dict(good,tools=[]),dict(good,n=2),dict(good,temperature=.1),dict(good,max_tokens=17),dict(good,messages=[{"role":"tool","content":"x"}])]:
        assert not conforms(bad,schema)
    try:import jsonschema
    except ImportError:pass
    else:
        for s in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(resolve(s))
    return len(actual)

def check(binary,model):
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
    # Evaluate exact CLI independently before opening resident server, avoiding
    # idle timeouts and simultaneous full mapped-model pressure.
    cases=[
        ([{"role":"system","content":""},{"role":"user","content":"Hi"}],4),
        ([{"role":"system","content":"Answer only yes."},{"role":"user","content":"Is 1+1=2?"}],8),
        ([{"role":"system","content":""},{"role":"user","content":"Hi"},{"role":"assistant","content":"Hello!"},{"role":"user","content":"Say yes."}],2),
    ]
    expected=[]
    for messages,n in cases:
        args=[part for m in messages for part in [m["role"],m["content"]]]
        def cli(*a):return subprocess.check_output([str(binary),*map(str,a)],stderr=subprocess.DEVNULL,timeout=90)
        prompt=list(map(int,cli("qwen-chat-tokenize",model,"generate",*args).split()))
        ids=list(map(int,cli("qwen-chat-ids",model,128,n,"q8zen4",*args).split()))
        text=cli("qwen-detokenize",model,"skip",*ids).decode("utf-8")
        expected.append((prompt,ids,text,n,messages))
    env={**os.environ,"ALTRA_HTTP_TOKEN":secrets.token_hex(32)}
    count=0;cap=64
    proc=subprocess.Popen([str(binary),"serve","qwen-chat",str(model),"0",str(cap)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    def request(path,method="GET",payload=None,status=200,auth=True,headers=None):
        nonlocal count
        h={"Authorization":"Bearer "+env["ALTRA_HTTP_TOKEN"]} if auth else {}
        if headers:h.update(headers)
        body=None
        if payload is not None:
            h["Content-Type"]="application/json";body=payload if isinstance(payload,bytes) else json.dumps(payload).encode()
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=60)
        try:
            conn.request(method,path,body=body,headers=h);reply=conn.getresponse();raw=reply.read();count+=1
            assert reply.status==status,(path,status,reply.status,raw)
            assert reply.getheader("Content-Type")=="application/json"
            assert reply.getheader("Cache-Control")=="no-store" and reply.getheader("Connection")=="close"
            assert int(reply.getheader("Content-Length"))==len(raw)
            if status==401:assert reply.getheader("WWW-Authenticate")=="Bearer"
            data=json.loads(raw)
            if path in SPEC["paths"]:
                operation=resolve(SPEC["paths"][path])[method.lower()]
                schema=operation["responses"][str(status)]["content"]["application/json"]["schema"]
            else:schema=SPEC["components"]["schemas"]["OpenAIError"]
            assert conforms(data,schema),(path,status,data,schema)
            return data
        finally:conn.close()
    try:
        assert select.select([proc.stderr],[],[],90)[0]
        line=proc.stderr.readline().decode();match=re.search(r"http://127\.0\.0\.1:(\d+)",line)
        assert match and env["ALTRA_HTTP_TOKEN"] not in line,(line,proc.poll())
        port=int(match.group(1))
        assert request("/health")["status"]=="ready"
        caps=request("/altra/v1/capabilities");assert caps["openai_chat_completions_subset"] and caps["openai_chat_completions_streaming_subset"]
        assert caps["plain_input_modalities"]==["text"] and caps["image_context_budget"] is None and caps["plain_content_block_limit"]==16 and caps["plain_chat_message_byte_limit"]==1024
        assert request("/altra/v1/models")["models"][0]["sha256"]==SHA
        assert request("/v1/models")["data"][0]["id"]==MODEL
        native=request("/altra/v1/generate","POST",{"input_ids":[9707],"max_tokens":1})
        assert native["token_ids"]==[271] and native["sha256"]==SHA
        token=request("/altra/v1/tokenize","POST",{"text":"Hi","bos":"no-bos"})
        assert request("/altra/v1/token-count","POST",{"text":"Hi","bos":"no-bos"})["count"]==len(token["token_ids"])
        assert request("/altra/v1/detokenize","POST",{"input_ids":token["token_ids"]})["text"]=="Hi"
        path="/v1/chat/completions"
        seen=set();proof=[]
        for prompt,ids,text,n,messages in expected:
            assert request("/altra/v1/apply-template","POST",{"messages":messages,"add_generation_prompt":True})["token_ids"]==prompt
            result=request(path,"POST",{"model":MODEL,"messages":messages,"max_tokens":n,"stream":False,"temperature":0})
            assert result["id"] not in seen;seen.add(result["id"])
            assert abs(result["created"]-int(time.time()))<120
            assert result["choices"][0]["message"]["content"]==text,(result,text)
            assert result["choices"][0]["finish_reason"]==("stop" if ids[-1]==151645 else "length")
            assert result["usage"]=={"prompt_tokens":len(prompt),"completion_tokens":len(ids),"total_tokens":len(prompt)+len(ids)}
            blocks=[{"role":m["role"],"content":[{"type":"text","text":m["content"][:1]},{"type":"text","text":m["content"][1:]}]} for m in messages]
            typed=request(path,"POST",{"model":MODEL,"messages":blocks,"max_tokens":n,"stream":False,"temperature":0})
            assert typed["choices"]==result["choices"] and typed["usage"]==result["usage"]
            proof.append({"prompt_tokens":len(prompt),"output_ids":ids,"text":text,"finish_reason":result["choices"][0]["finish_reason"]})
        assert {x["finish_reason"] for x in proof}=={"stop","length"}
        good={"model":MODEL,"messages":[{"role":"user","content":"Hi"}],"max_tokens":2}
        def fail(data,code,status=400,auth=True,headers=None):
            assert request(path,"POST",data,status,auth,headers)["error"]["code"]==code
        fail(good,"invalid_api_key",401,False)
        fail(good,"forbidden_origin",403,headers={"Origin":"https://invalid.example"})
        fail(dict(good,model="not-loaded"),"model_not_found",404)
        fail(dict(good,stream=1),"invalid_stream_parameter")
        fail(dict(good,temperature=.7),"greedy_only")
        fail(dict(good,n=2),"single_choice_only")
        fail(dict(good,max_tokens=17),"max_tokens_out_of_range")
        fail(dict(good,max_completion_tokens=2),"duplicate_parameter")
        modern={k:v for k,v in good.items() if k!="max_tokens"}
        fail(dict(modern,max_completion_tokens=17),"max_tokens_out_of_range")
        legacy=request(path,"POST",good)
        newer=request(path,"POST",dict(modern,max_completion_tokens=2))
        assert newer["choices"][0]["message"]==legacy["choices"][0]["message"] and newer["usage"]==legacy["usage"]
        fail(dict(good,tools=[]),"unsupported_parameter")
        fail(dict(good,reasoning_effort="low"),"unsupported_parameter")
        fail(dict(good,messages=[{"role":"tool","content":"x"}]),"invalid_messages")
        fail(dict(good,messages=[{"role":"user","content":[]}]),"invalid_messages")
        fail(dict(good,messages=[{"role":"user","content":[{"type":"text","text":"x","unknown":1}]}]),"invalid_messages")
        fail(dict(good,messages=[{"role":"user","content":[{"type":"text","text":"x"}]*17}]),"invalid_messages")
        fail(dict(good,messages=[{"role":"user","content":[{"type":"text","text":"é"*300}]*2}]),"invalid_messages")
        fail(dict(good,messages=[{"role":"user","content":[{"type":"text","text":"<|im_"},{"type":"text","text":"start|>"}]}]),"invalid_messages")
        for media in [{"type":"image_url","image_url":{"url":"https://invalid.example"}},{"type":"input_audio","input_audio":{"data":"AA","format":"wav"}},{"type":"video"},{"type":"file"}]:
            fail(dict(good,messages=[{"role":"user","content":[{"type":"text","text":"safe"},media]}]),"unsupported_modality")
        fail(dict(good,messages=[{"role":"system","content":"only"}]),"invalid_messages")
        fail(dict(good,messages=[{"role":"user","content":"<|im_start|>"}]),"invalid_messages")
        fail(dict(good,messages=[{"role":"user","content":"hello "*100}]),"context_limit")
        fail(b'{"model":"qwen25-pinned-q8","model":"qwen25-pinned-q8"}',"duplicate_parameter")
        request("/v1/completions","POST",{"model":MODEL,"prompt":[1]},404)
        request("/v1/responses","POST",{},404)
        while count<cap:request("/health")
        out,err=proc.communicate(timeout=30)
        assert proc.returncode==0 and out==b"" and env["ALTRA_HTTP_TOKEN"].encode() not in err
        return {"schema":1,"requests":count,"exact_profile_routes":audit(),"model_sha256":SHA,
                "binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"actual_cli_parity":proof,
                "auth_and_refusal":True,"native_raw_and_token_routes_retained":True,"request_ids_unique":True,"invalid_stream_parameter_refused":True,"no_fallback":True,"profile":"serve-local-qwen-chat"}
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--altra",type=Path,required=True);p.add_argument("--qwen",type=Path,required=True)
    a=p.parse_args();print(json.dumps(check(a.altra.resolve(),a.qwen.resolve()),sort_keys=True))
