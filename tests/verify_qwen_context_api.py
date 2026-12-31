#!/usr/bin/env python3
"""Configured resident Qwen HTTP: actual larger context, exact native output."""
import argparse,hashlib,http.client,json,os,re,secrets,select,subprocess,time
from pathlib import Path
from verify_openapi_contract import valid
import verify_qwen_wire_api as legacy
ROOT=Path(__file__).resolve().parents[1]
SPEC=json.loads((ROOT/"docs/openapi-qwen-api-context-v1.json").read_text())
MODEL=legacy.MODEL;SHA=legacy.SHA
CONTEXT=256;PROMPT=224;OUTPUT=32
def resolve(x):
    if isinstance(x,dict):
        if "$ref" in x:
            node=SPEC
            for k in x["$ref"].split("/")[1:]:node=node[k.replace("~1","/").replace("~0","~")]
            return resolve(node)
        return {k:resolve(v) for k,v in x.items()}
    if isinstance(x,list):return [resolve(v) for v in x]
    return x
def conforms(x,s):return valid(x,resolve(s))
def audit():
    assert legacy.audit()==13
    assert set(SPEC["paths"])==set(legacy.SPEC["paths"]) and len(SPEC["paths"])==13
    assert SPEC["x-altra-streaming"]=={"chat":True,"responses":True,"messages":True}
    q=SPEC["components"]["schemas"]
    assert conforms({"input_ids":[9707]*144,"max_tokens":17},q["GenerateRequest"])
    assert not conforms({"input_ids":[9707]*241,"max_tokens":1},q["GenerateRequest"])
    assert not conforms({"input_ids":[9707],"max_tokens":33},q["GenerateRequest"])
    assert not conforms({"model":MODEL,"input":"Hi","tools":[]},q["ResponsesRequest"])
    try:import jsonschema
    except ImportError:pass
    else:
        for s in q.values():jsonschema.Draft202012Validator.check_schema(resolve(s))
    return len(SPEC["paths"])
def verify(binary,model):
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    def cli(*args,timeout=120):
        return subprocess.check_output([str(binary),*map(str,args)],text=True,stderr=subprocess.DEVNULL,timeout=timeout)
    template_text=" word"*132
    messages=[{"role":"system","content":""},{"role":"user","content":template_text}]
    args=["system","","user",template_text]
    prompt=list(map(int,cli("qwen-chat-tokenize",model,"generate",*args).split()));assert 144<=len(prompt)<=PROMPT,(len(prompt),prompt)
    chat_ids=list(map(int,cli("qwen-chat-ids",model,CONTEXT,3,"q8zen4",*args).split()))
    typed_text=cli("qwen-detokenize",model,"skip",*chat_ids)
    tokenized=list(map(int,cli("tokenize-model",model,"A small village had many trees, birds, rivers, people, stories, numbers and questions.").split()))
    distinct=list(dict.fromkeys(tokenized));ids=(tokenized*((144+len(tokenized)-1)//len(tokenized)))[:144];ids[-len(distinct):]=distinct
    assert len(ids)==144 and len(set(ids))>5
    def raw_oracle(ids,n):
        return json.loads(cli("generate","--model",model,"--sha256",SHA,"--mode","q8zen4","--context",CONTEXT,"--max-tokens",n,"--output","json","--ids",*ids))["token_ids"]
    raw_expected=raw_oracle(ids,1);assert raw_expected==[362]
    out_expected=raw_oracle([9707],17)
    def start(profile,cap,extra=()):
        p=subprocess.Popen([str(binary),profile,str(model),"0",str(cap),*map(str,extra)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],90)[0]
            line=p.stderr.readline().decode();m=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert m,(line,p.poll())
            return p,int(m.group(1))
        except BaseException:p.kill();p.wait();raise
    for bad in [(128,65,1),(257,224,32),(256,240,17),(256,64,32),(256,224,33)]:
        p=subprocess.run([str(binary),"serve-local-qwen-api-context",str(model),"0","1",*map(str,bad)],env=env,capture_output=True,timeout=10)
        assert p.returncode!=0 and b"HTTP ready" not in p.stderr,bad
    p,port=start("serve-local-qwen-api",4)
    def request(port,path,data=None,status=200,spec=SPEC,auth="bearer"):
        h={"Authorization":"Bearer "+key} if auth=="bearer" else {"x-api-key":key,"anthropic-version":"2023-06-01"} if auth=="api-key" else {}
        if data is not None:h["Content-Type"]="application/json"
        c=http.client.HTTPConnection("127.0.0.1",port,timeout=120)
        try:
            c.request("GET" if data is None else "POST",path,None if data is None else json.dumps(data),h)
            r=c.getresponse();raw=r.read();assert r.status==status,(path,r.status,status,raw)
            assert r.getheader("Content-Type")=="application/json" and r.getheader("Cache-Control")=="no-store"
            obj=json.loads(raw)
            if spec is SPEC:
                op=spec["paths"][path]["get" if data is None else "post"]
                schema=op["responses"][str(status)]["content"]["application/json"]["schema"]
                assert conforms(obj,schema),(path,obj)
            return obj
        finally:c.close()
    try:
        caps=request(port,"/altra/v1/capabilities",spec=legacy.SPEC)
        assert caps["max_prompt_tokens"]==64 and caps["max_new_tokens"]==16 and caps["active_configuration"]["context"]==128 and "configured_profile" not in caps
        assert request(port,"/altra/v1/generate",{"input_ids":ids,"max_tokens":1},400,spec=legacy.SPEC)["error"]
        assert request(port,"/v1/chat/completions",{"model":MODEL,"messages":messages,"max_tokens":3},400,spec=legacy.SPEC)["error"]["code"]=="context_limit"
        assert request(port,"/health",spec=legacy.SPEC)["status"]=="ready"
        out,err=p.communicate(timeout=20);assert p.returncode==0 and out==b""
    finally:
        if p.poll() is None:p.kill();p.wait()
    p,port=start("serve-local-qwen-api-context",17,(CONTEXT,PROMPT,OUTPUT))
    try:
        caps=request(port,"/altra/v1/capabilities");a=caps["configured_profile"];active=caps["active_configuration"]
        assert caps["max_prompt_tokens"]==PROMPT and caps["max_new_tokens"]==OUTPUT and caps["openai_chat_default_max_tokens"]==OUTPUT
        assert a["context_tokens"]==active["context"]==CONTEXT and a["max_prompt_tokens"]==active["max_prompt_tokens"]==PROMPT and a["max_output_tokens"]==active["max_new_tokens"]==OUTPUT
        assert a["startup_available_ram_bytes"]>=a["startup_required_ram_bytes"]==675710816+a["workspace_bytes"]+512*1024*1024
        assert a["request_required_ram_bytes"]==a["workspace_bytes"]+256*1024*1024 and not a["shared_igpu_admitted"]
        assert request(port,"/altra/v1/models")["models"][0]["context"]==CONTEXT
        applied=request(port,"/altra/v1/apply-template",{"messages":messages,"add_generation_prompt":True})
        assert applied["token_ids"]==prompt and applied["count"]==len(prompt)
        d=request(port,"/altra/v1/detokenize",{"input_ids":prompt,"include_special":True})
        assert d["text"]==applied["text"] and bytes.fromhex(d["bytes_hex"]).decode("utf-8")==applied["text"]
        a_req={"model":MODEL,"system":"","messages":[{"role":"user","content":template_text}]}
        assert request(port,"/v1/messages/count_tokens",a_req,auth="api-key")=={"input_tokens":len(prompt)}
        native=request(port,"/altra/v1/generate",{"input_ids":ids,"max_tokens":1})
        assert native["token_ids"]==raw_expected
        native17=request(port,"/altra/v1/generate",{"input_ids":[9707],"max_tokens":17})
        assert native17["token_ids"]==out_expected
        chat=request(port,"/v1/chat/completions",{"model":MODEL,"messages":messages,"max_tokens":3})
        assert chat["choices"][0]["message"]["content"]==typed_text and chat["usage"]["prompt_tokens"]==len(prompt) and chat["usage"]["completion_tokens"]==len(chat_ids)
        # Responses live named SSE over the exact longer resident prompt.
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=120);h={"Authorization":"Bearer "+key,"Content-Type":"application/json"}
        body={"model":MODEL,"instructions":"","input":template_text,"max_output_tokens":3,"stream":True}
        try:
            conn.request("POST","/v1/responses",json.dumps(body),h);r=conn.getresponse()
            assert r.status==200 and r.getheader("Content-Type").startswith("text/event-stream")
            events=[];first=None;last=None
            while True:
                row=r.readline()
                if not row:break
                assert row.startswith(b"event: "),row
                raw=r.readline();assert raw.startswith(b"data: ") and r.readline()==b"\n"
                x=json.loads(raw[6:]);assert x["type"]==row[7:].strip().decode()
                assert conforms(x,SPEC["components"]["schemas"]["ResponsesEvent"]),x
                events.append(x)
                if x["type"]=="response.output_text.delta" and first is None:first=time.monotonic_ns()
                last=time.monotonic_ns()
            assert events and first and last>first
            assert [x["sequence_number"] for x in events]==list(range(len(events)))
            text="".join(x["delta"] for x in events if x["type"]=="response.output_text.delta")
            end=events[-1]["response"];assert text==typed_text and end["output"][0]["content"][0]["text"]==typed_text
            assert end["usage"]["input_tokens"]==len(prompt) and end["usage"]["output_tokens"]==len(chat_ids)
        finally:conn.close()
        message=request(port,"/v1/messages",dict(a_req,max_tokens=3),auth="api-key")
        assert message["content"][0]["text"]==typed_text and message["usage"]["input_tokens"]==len(prompt) and message["usage"]["output_tokens"]==len(chat_ids)
        assert request(port,"/v1/chat/completions",{"model":"other","messages":messages,"max_tokens":3},404)["error"]["code"]=="model_not_found"
        assert request(port,"/v1/responses",dict(body,max_output_tokens=33),400)["error"]["code"]=="max_tokens_out_of_range"
        assert request(port,"/altra/v1/generate",{"input_ids":[9707]*(PROMPT+1),"max_tokens":1},400)["error"]
        assert request(port,"/v1/messages",{"model":MODEL,"messages":[{"role":"user","content":" word"*230}],"max_tokens":1},400)["error"]
        assert request(port,"/v1/chat/completions",{"model":MODEL,"messages":messages,"max_tokens":3,"tools":[]},400)["error"]
        assert request(port,"/health",status=401,auth="none")["error"]
        assert request(port,"/health")["status"]=="ready"
        out,err=p.communicate(timeout=20);assert p.returncode==0 and out==b"" and key.encode() not in err
        logs=[dict(w.split("=",1) for w in l.split()[2:]) for l in err.decode().splitlines() if l.startswith("ALTRA SSE ")]
        assert len(logs)==1 and logs[0]["complete"]=="true" and int(logs[0]["generated"])==len(chat_ids)
        assert 0<int(logs[0]["first_data_written_ns"])<int(logs[0]["last_generated_ns"]),logs
        return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"model_sha256":SHA,"schema_routes":audit(),
                "actual_admitted_profile":a,"legacy_128_profile_preserved":True,"invalid_startup_before_listener":True,
                "raw_144_actual_ids":raw_expected,"raw_requested_17_actual_ids":out_expected,"actual_typed_prompt_tokens":len(prompt),"actual_typed_output_ids":chat_ids,
                "exact_chat_responses_sse_messages_cli_parity":True,"exact_long_token_template_and_count":True,
                "client_first_text_to_final_ns":last-first,"native_first_write_before_last_generated_ns":int(logs[0]["last_generated_ns"])-int(logs[0]["first_data_written_ns"]),
                "oversized_auth_wrong_model_tools_refused":True,"no_input_truncation_or_shift":True,"shared_igpu_or_agent_compatibility_claimed":False}
    finally:
        if p.poll() is None:p.kill();p.wait()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("qwen",type=Path);a=p.parse_args()
    print(json.dumps(verify(a.binary.resolve(),a.qwen.resolve()),sort_keys=True))
