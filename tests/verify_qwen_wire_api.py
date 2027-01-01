#!/usr/bin/env python3
"""Real local wire compatibility subsets against the exact admitted native CPU graph."""
import argparse, hashlib, http.client, json, os, re, secrets, select, subprocess, time
from pathlib import Path
import verify_qwen_chat_http as chat
from verify_openapi_contract import valid
ROOT=Path(__file__).resolve().parents[1]
NAME="openapi-qwen-api-v1.json";MODEL=chat.MODEL;SHA=chat.SHA
DOCS={n:json.loads((ROOT/"docs"/n).read_text()) for n in [NAME,"openapi-qwen-chat-v1.json","openapi-v1.json"]}
SPEC=DOCS[NAME]
def resolve(obj,source=NAME):
    if isinstance(obj,dict):
        if "$ref" in obj:
            name,key=obj["$ref"].split("#",1);origin=name or source
            node=DOCS[origin]
            for part in key.split("/")[1:]:node=node[part.replace("~1","/").replace("~0","~")]
            return resolve(node,origin)
        return {k:resolve(v,source) for k,v in obj.items()}
    if isinstance(obj,list):return [resolve(v,source) for v in obj]
    return obj
def conforms(payload,schema):return valid(payload,resolve(schema))
def audit():
    assert chat.audit()==10
    source=(ROOT/"src/local_http.blood").read_text()
    base={(m.upper(),p) for p,item in chat.SPEC["paths"].items() for m in chat.resolve(item)}
    expected=set(re.findall(r'if extended&&lines\[0\]=="(POST) (/[\w/-]+) HTTP/1\.1"\{\.Some\(\.(?:OpenAIResponses|AnthropicMessages|AnthropicCount)\)\}',source))
    assert expected=={("POST","/v1/responses"),("POST","/v1/messages"),("POST","/v1/messages/count_tokens")}
    actual={(m.upper(),p) for p,item in SPEC["paths"].items() for m in resolve(item)}
    assert actual==base|expected and len(actual)==13
    assert SPEC["x-altra-streaming"]=={"chat":True,"responses":True,"messages":True} and SPEC["x-altra-stateful"] is False
    req=SPEC["components"]["schemas"]
    assert conforms({"model":MODEL,"input":"Hi","store":False},req["ResponsesRequest"])
    assert conforms({"model":MODEL,"input":"Hi","stream":True},req["ResponsesRequest"])
    assert not conforms({"model":MODEL,"input":"Hi","stream":1},req["ResponsesRequest"])
    assert not conforms({"model":MODEL,"input":"Hi","previous_response_id":"resp_x"},req["ResponsesRequest"])
    assert conforms({"model":MODEL,"messages":[{"role":"user","content":[{"type":"text","text":"Hi"}]}],"max_tokens":4},req["MessagesRequest"])
    assert not conforms({"model":MODEL,"messages":[{"role":"user","content":"Hi"}]},req["MessagesRequest"])
    try:import jsonschema
    except ImportError:pass
    else:
        for s in req.values():jsonschema.Draft202012Validator.check_schema(resolve(s))
    return len(actual)
def verify(binary,model):
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
    cases=[
      ([{"role":"system","content":""},{"role":"user","content":"Hi"}],4),
      ([{"role":"system","content":"Answer only yes."},{"role":"user","content":"Is 1+1=2?"}],8),
    ]
    def oracle(messages,n):
        args=[part for m in messages for part in [m["role"],m["content"]]]
        def cli(*args):return subprocess.check_output([str(binary),*map(str,args)],stderr=subprocess.DEVNULL,timeout=90)
        prompt=list(map(int,cli("qwen-chat-tokenize",model,"generate",*args).split()))
        ids=list(map(int,cli("qwen-chat-ids",model,128,n,"q8zen4",*args).split()))
        text=cli("qwen-detokenize",model,"skip",*ids).decode("utf-8")
        return prompt,ids,text,n
    expected=[oracle(m,n) for m,n in cases]
    # Explicit transcript replay of prior output content, not a server-side ID lookup.
    follow=[*cases[0][0],{"role":"assistant","content":expected[0][2]},{"role":"user","content":"Say yes."}]
    replay_expected=oracle(follow,2)
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key};count=0;cap=40
    process=subprocess.Popen([str(binary),"serve","qwen-api",str(model),"0",str(cap)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    def req(path,body=None,status=200,auth="bearer",headers=None):
        nonlocal count
        h={"Authorization":"Bearer "+key} if auth=="bearer" else {"x-api-key":key} if auth=="api-key" else {}
        if headers:h.update(headers)
        payload=None;method="GET"
        if body is not None:
            method="POST";h["Content-Type"]="application/json";payload=body if isinstance(body,bytes) else json.dumps(body).encode()
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=60)
        try:
            conn.request(method,path,body=payload,headers=h);r=conn.getresponse();raw=r.read();count+=1
            assert r.status==status,(path,r.status,status,raw)
            assert r.getheader("Content-Type")=="application/json" and r.getheader("Connection")=="close"
            assert r.getheader("Cache-Control")=="no-store" and int(r.getheader("Content-Length"))==len(raw)
            if status==401:assert r.getheader("WWW-Authenticate")=="Bearer"
            data=json.loads(raw)
            if path in SPEC["paths"]:
                schema=resolve(SPEC["paths"][path])[method.lower()]["responses"][str(status)]["content"]["application/json"]["schema"]
            else:schema=SPEC["components"]["schemas"]["OpenAIError"]
            assert conforms(data,schema),(path,data,schema)
            return data
        finally:conn.close()
    try:
        assert select.select([process.stderr],[],[],90)[0]
        line=process.stderr.readline().decode();match=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert match,(line,process.poll());port=int(match.group(1))
        assert req("/health")["status"]=="ready"
        assert req("/v1/models")["data"][0]["id"]==MODEL
        caps=req("/altra/v1/capabilities")
        assert caps["openai_responses_subset"] and caps["anthropic_messages_subset"] and caps["anthropic_count_tokens_subset"]
        assert caps["responses_streaming"] and caps["messages_streaming"] and not caps["previous_response_id"] and not caps["tools_supported"]
        proof=[];ids_seen=set();responses=[]
        for number,((messages,n),(prompt,ids,text,_)) in enumerate(zip(cases,expected)):
            system=messages[0]["content"];user=messages[1]["content"]
            item=[{"type":"message","role":"user","content":[{"type":"input_text","text":user[:1]},{"type":"input_text","text":user[1:]}]}]
            b={"model":MODEL,"instructions":system,"input":item if number==0 else user,"max_output_tokens":n,"store":False,"stream":False}
            r=req("/v1/responses",b);responses.append(r)
            assert abs(r["created_at"]-int(time.time()))<120
            assert r["instructions"]==system and r["max_output_tokens"]==n
            stop=ids[-1]==151645;state="completed" if stop else "incomplete"
            assert r["status"]==state and r["output"][0]["status"]==state
            assert r["incomplete_details"]==(None if stop else {"reason":"max_output_tokens"})
            assert r["output"][0]["content"][0]["text"]==text
            for i in [r["id"],r["output"][0]["id"]]:assert i not in ids_seen;ids_seen.add(i)
            assert r["usage"]["input_tokens"]==len(prompt) and r["usage"]["output_tokens"]==len(ids) and r["usage"]["total_tokens"]==len(prompt)+len(ids)
            a={"model":MODEL,"system":[{"type":"text","text":system}],"messages":[{"role":"user","content":[{"type":"text","text":user[:1]},{"type":"text","text":user[1:]}]}]}
            auth="api-key" if number==0 else "bearer"
            hdr={"anthropic-version":"2023-06-01" if number==0 else "2026-10-21"}
            assert req("/v1/messages/count_tokens",a,auth=auth,headers=hdr)=={"input_tokens":len(prompt)}
            m=req("/v1/messages",dict(a,max_tokens=n,stream=False),auth=auth,headers=hdr)
            assert m["id"] not in ids_seen;ids_seen.add(m["id"])
            assert m["content"][0]["text"]==text and m["stop_reason"]==("end_turn" if stop else "max_tokens")
            assert m["usage"]["input_tokens"]==len(prompt) and m["usage"]["output_tokens"]==len(ids)
            proof.append({"input_tokens":len(prompt),"actual_native_ids":ids,"actual_text":text,"responses_status":state,"messages_stop_reason":m["stop_reason"]})
        prompt,ids,text,n=replay_expected
        r=req("/v1/responses",{"model":MODEL,"instructions":"","input":[{"role":"user","content":"Hi"},responses[0]["output"][0],{"role":"user","content":"Say yes."}],"max_output_tokens":n})
        assert r["output"][0]["content"][0]["text"]==text and r["usage"]["input_tokens"]==len(prompt)
        assert r["id"] not in ids_seen and r["output"][0]["id"] not in ids_seen
        # The actual generated item is explicitly replayed above; server-side
        # resource retrieval remains unsupported.
        assert req("/v1/responses/"+responses[0]["id"],status=404)["error"]["code"]=="unsupported_endpoint"
        prior=expected[0]
        shared=req("/v1/chat/completions",{"model":MODEL,"messages":cases[0][0],"max_tokens":4,"stream":False})
        assert shared["choices"][0]["message"]["content"]==prior[2] and shared["usage"]["prompt_tokens"]==len(prior[0])
        bad={"model":MODEL,"input":"Hi"}
        for extra,code in [
            ({"stream":1},"invalid_stream_parameter"),({"store":True},"state_unsupported"),({"background":True},"state_unsupported"),
            ({"previous_response_id":responses[0]["id"]},"state_unsupported"),({"conversation":"x"},"state_unsupported"),
            ({"tools":[{"type":"function"}]},"unsupported_parameter"),({"temperature":.9},"greedy_only"),({"max_output_tokens":17},"max_tokens_out_of_range")]:
            assert req("/v1/responses",dict(bad,**extra),400)["error"]["code"]==code
        assert req("/v1/responses",dict(bad,model="wrong"),404)["error"]["code"]=="model_not_found"
        assert req("/v1/responses",bad,401,auth="api-key")["error"]["type"]=="authentication_error"
        assert req("/v1/responses",dict(bad,input=[{"type":"function_call_output","call_id":"x","output":"y"}]),400)["error"]["code"]=="invalid_messages"
        assert req("/v1/responses",dict(bad,input=[{"role":"user","content":[{"type":"input_image","image_url":"https://invalid.example"}]}]),400)["error"]["code"]=="unsupported_modality"
        a={"model":MODEL,"messages":[{"role":"user","content":"Hi"}],"max_tokens":2}
        for extra in [{"stream":1},{"tools":[]},{"thinking":{"type":"enabled"}},{"temperature":.2},{"max_tokens":17},{"messages":[{"role":"user","content":[{"type":"image","source":{}}]}]}]:
            assert req("/v1/messages",dict(a,**extra),400)["error"]["type"]=="invalid_request_error"
        assert req("/v1/messages",a,401,auth="none")["error"]["type"]=="authentication_error"
        assert req("/v1/messages",a,401,auth="none",headers={"x-api-key":"0"*64})["error"]["type"]=="authentication_error"
        assert req("/v1/messages",dict(a,model="wrong"),404)["error"]["type"]=="not_found_error"
        assert req("/v1/messages",a,400,headers={"x-api-key":key})["error"]["type"]=="invalid_request_error"
        assert req("/v1/messages",a,400,headers={"anthropic-beta":"unknown"})["error"]["type"]=="invalid_request_error"
        assert req("/v1/messages",a,400,headers={"anthropic-version":"unknown"})["error"]["type"]=="invalid_request_error"
        assert req("/v1/messages/count_tokens",a,400)["error"]["type"]=="invalid_request_error"
        assert req("/v1/completions",{"model":MODEL,"prompt":"Hi"},404)["error"]["code"]=="unsupported_endpoint"
        while count<cap:req("/health")
        assert count==cap
        out,err=process.communicate(timeout=30);assert process.returncode==0 and out==b"" and key.encode() not in err
        return {"schema":1,"actual_native_binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"model_sha256":SHA,
                "source_exact_routes":audit(),"actual_schema_validated_responses":count,"actual_cli_parity":proof,
                "stateless_item_replay":{"input_tokens":len(prompt),"actual_native_ids":ids,"actual_text":text},
                "plain_multiple_blocks_concatenate_exactly":True,"anthropic_count_matches_native_template_and_usage":True,"unique_ids":True,"strict_bearer_and_x_api_key":True,
                "state_tools_media_malformed_stream_refused":True,"no_server_side_response_retrieval":True,"shared_chat_regression":True,"no_hidden_model_fallback":True}
    finally:
        if process.poll() is None:process.kill();process.wait()
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--altra",type=Path,required=True);p.add_argument("--qwen",type=Path,required=True)
    a=p.parse_args();print(json.dumps(verify(a.altra.resolve(),a.qwen.resolve()),sort_keys=True))
