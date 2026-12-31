#!/usr/bin/env python3
"""Independent actual Qwen Responses/Messages streaming event witness."""
import argparse,hashlib,http.client,json,os,re,secrets,select,shutil,socket,struct,subprocess,tempfile,time
from pathlib import Path
import verify_qwen_wire_api as contract
MODEL=contract.MODEL;SHA=contract.SHA
def verify(binary,model):
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    cases=[("", "Hi",4),("Answer only yes.","Is 1+1=2?",8)]
    def oracle(system,user,n):
        def cli(*a):return subprocess.check_output([str(binary),*map(str,a)],stderr=subprocess.DEVNULL,timeout=120)
        args=["system",system,"user",user]
        prompt=list(map(int,cli("qwen-chat-tokenize",model,"generate",*args).split()))
        ids=list(map(int,cli("qwen-chat-ids",model,128,n,"q8zen4",*args).split()))
        return prompt,ids,cli("qwen-detokenize",model,"skip",*ids).decode("utf-8")
    expected=[oracle(*c) for c in cases]
    def body(kind,c,stream=True):
        system,user,n=c
        if kind=="responses":
            return {"model":MODEL,"instructions":system,"input":[{"type":"message","role":"user","content":[{"type":"input_text","text":user}]}],"max_output_tokens":n,"store":False,"stream":stream}
        return {"model":MODEL,"system":[{"type":"text","text":system}],"messages":[{"role":"user","content":[{"type":"text","text":user}]}],"max_tokens":n,"stream":stream}
    def start(path,limit):
        p=subprocess.Popen([str(binary),"serve-local-qwen-api",str(path),"0",str(limit)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],90)[0]
            line=p.stderr.readline().decode();m=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert m,(line,p.poll())
            return p,int(m.group(1))
        except BaseException:p.kill();p.wait();raise
    def request(port,path,data=None,status=200,auth=True):
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=90)
        h={"Authorization":"Bearer "+key} if auth else {}
        if data is not None:h["Content-Type"]="application/json"
        try:
            conn.request("GET" if data is None else "POST",path,None if data is None else json.dumps(data),h)
            r=conn.getresponse();raw=r.read();assert r.status==status,(r.status,status,raw)
            assert r.getheader("Content-Type")=="application/json"
            return json.loads(raw)
        finally:conn.close()
    def stream(port,kind,c):
        raw=json.dumps(body(kind,c)).encode();s=socket.create_connection(("127.0.0.1",port),timeout=90);s.settimeout(90)
        auth=f"Authorization: Bearer {key}" if kind=="responses" else f"x-api-key: {key}\r\nanthropic-version: 2023-06-01"
        s.sendall((f"POST /v1/{kind} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{auth}\r\nContent-Type: application/json\r\nContent-Length: {len(raw)}\r\n\r\n").encode()+raw)
        f=s.makefile("rb")
        try:
            line=f.readline().decode().strip();assert line=="HTTP/1.1 200 OK",line
            headers={}
            while True:
                line=f.readline();assert line
                if line==b"\r\n":break
                k,v=line.decode().split(":",1);headers[k.lower()]=v.strip()
            assert headers["content-type"].startswith("text/event-stream")
            assert headers["cache-control"]=="no-store" and headers["connection"]=="close" and "content-length" not in headers
            return s,f
        except BaseException:f.close();s.close();raise
    def event(f,kind):
        row=f.readline()
        if not row:return None
        assert row.startswith(b"event: ") and row.endswith(b"\n"),row
        name=row[7:].strip().decode()
        data=f.readline();assert data.startswith(b"data: ") and data.endswith(b"\n"),data
        assert f.readline()==b"\n"
        x=json.loads(data[6:].decode("utf-8",errors="strict"));assert x["type"]==name
        schema=contract.SPEC["components"]["schemas"]["ResponsesEvent" if kind=="responses" else "MessagesEvent"]
        assert contract.conforms(x,schema),x
        return x
    def records(stderr):return [dict(w.split("=",1) for w in l.split()[2:]) for l in stderr.decode().splitlines() if l.startswith("ALTRA SSE ")]
    def normal(port,kind,c,oracle_result):
        prompt,ids,text=oracle_result;eos=ids[-1]==151645
        s,f=stream(port,kind,c)
        try:
            events=[];first=None;end=None
            while True:
                x=event(f,kind)
                if x is None:break
                events.append(x)
                if x["type"] in ("response.output_text.delta","content_block_delta") and first is None:first=time.monotonic_ns()
                end=time.monotonic_ns()
            assert first and end>first
            types=[x["type"] for x in events]
            if kind=="responses":
                terminal="response.completed" if eos else "response.incomplete"
                assert types[:4]==["response.created","response.in_progress","response.output_item.added","response.content_part.added"]
                assert types[-4:]==["response.output_text.done","response.content_part.done","response.output_item.done",terminal]
                assert all(x=="response.output_text.delta" for x in types[4:-4])
                assert [x["sequence_number"] for x in events]==list(range(len(events)))
                response=events[-1]["response"];start_response=events[0]["response"]
                assert start_response==events[1]["response"] and start_response["id"]==response["id"] and start_response["status"]=="in_progress"
                assert start_response["usage"] is None and start_response["output"]==[]
                item=events[2]["item"]["id"];assert all(x["item_id"]==item for x in events[3:-2])
                assert events[2]["item"]["status"]=="in_progress" and events[2]["item"]["content"]==[]
                assert events[3]["part"]["text"]==""
                assert events[-4]["text"]==text and events[-3]["part"]==response["output"][0]["content"][0]
                assert events[-2]["item"]==response["output"][0] and response["output"][0]["id"]==item
                assert response["incomplete_details"]==(None if eos else {"reason":"max_output_tokens"})
                assert response["status"]==("completed" if eos else "incomplete")
                assert response["usage"]["input_tokens"]==len(prompt) and response["usage"]["output_tokens"]==len(ids) and response["usage"]["total_tokens"]==len(prompt)+len(ids)
                recovered="".join(x["delta"] for x in events[4:-4]);identity=response["id"];parts=len(events)-8
                # Compare the ordinary JSON response, excluding independent IDs/time.
                ordinary=request(port,"/v1/responses",body(kind,c,False))
                assert ordinary["output"][0]["content"]==response["output"][0]["content"] and ordinary["status"]==response["status"] and ordinary["usage"]==response["usage"]
            else:
                terminal="message_stop"
                assert types[:2]==["message_start","content_block_start"] and types[-3:]==["content_block_stop","message_delta","message_stop"]
                assert all(x=="content_block_delta" for x in types[2:-3])
                m=events[0]["message"];identity=m["id"];item=None
                assert m["content"]==[] and m["stop_reason"] is None and m["usage"]["input_tokens"]==len(prompt) and m["usage"]["output_tokens"]==0
                assert events[1]["index"]==0 and events[1]["content_block"]["text"]==""
                assert all(x["index"]==0 for x in events[1:-2])
                assert events[-2]["delta"]=={"stop_reason":"end_turn" if eos else "max_tokens","stop_sequence":None}
                assert events[-2]["usage"]=={"input_tokens":len(prompt),"output_tokens":len(ids)}
                recovered="".join(x["delta"]["text"] for x in events[2:-3]);parts=len(events)-5
                ordinary=request(port,"/v1/messages",body(kind,c,False))
                assert ordinary["content"][0]["text"]==recovered and ordinary["stop_reason"]==events[-2]["delta"]["stop_reason"]
                assert ordinary["usage"]["input_tokens"]==len(prompt) and ordinary["usage"]["output_tokens"]==len(ids)
            assert recovered==text
            return {"protocol":kind,"request_id":identity,"item_id":item,"terminal":terminal,"events":types,"actual_native_ids":ids,"text":recovered,
                    "generated":len(ids),"prompt_tokens":len(prompt),"text_events":parts,"client_first_text_to_terminal_ns":end-first,
                    "finish":"stop" if eos else "length"}
        finally:f.close();s.close()
    def read_first(f,kind):
        while True:
            x=event(f,kind);assert x and x["type"]!="error"
            if x["type"] in ("response.output_text.delta","content_block_delta"):return x
    p,port=start(model,22)
    result=[];cancelled=[]
    try:
        cap=request(port,"/altra/v1/capabilities");assert cap["responses_streaming"] and cap["messages_streaming"] and not cap["tools_supported"] and not cap["previous_response_id"]
        for kind in ("responses","messages"):
            good=body(kind,cases[0])
            assert request(port,"/v1/"+kind,dict(good,stream=1),400)["error"]
            assert request(port,"/v1/"+kind,dict(good,model="other"),404)["error"]
            assert request(port,"/v1/"+kind,good,401,False)["error"]
            assert request(port,"/v1/"+kind,dict(good,tools=[]),400)["error"]
            for c,e in zip(cases,expected):result.append(normal(port,kind,c,e))
            s,f=stream(port,kind,("", "Hi",16))
            try:
                read_first(f,kind)
                s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0))
            finally:f.close();s.close()
            assert request(port,"/health")["status"]=="ready"
        a=body("messages",cases[0]);del a["max_tokens"]
        assert request(port,"/v1/messages/count_tokens",a,400)["error"] # no stream field on count
        # 1 capabilities + 8 refusals + 8 stream/sync + 4 disconnect/health + 1 count =22.
        out,err=p.communicate(timeout=30);assert p.returncode==0 and out==b"" and key.encode() not in err
    finally:
        if p.poll() is None:p.kill();p.wait()
    log=records(err);assert len(log)==6,log
    for i,row in enumerate(result):
        l=log[i+(1 if i>=2 else 0)]
        assert l["complete"]=="true" and l["result"]==row["finish"] and int(l["generated"])==row["generated"] and int(l["text_events"])==row["text_events"]
        assert 0<int(l["first_data_written_ns"])<int(l["last_generated_ns"])
        row["native_first_write_before_last_generated_ns"]=int(l["last_generated_ns"])-int(l["first_data_written_ns"])
    for i in (2,5):
        l=log[i];assert l["complete"]=="false" and 0<int(l["generated"])<16 and l["result"] in {"peer-unavailable","write-refused","finish-write-refused"}
        cancelled.append(l)
    failures=[]
    # Exact model identity mutation is isolated to disposable copies, never original weights.
    # Each copy is removed before the next is created.
    for kind in ("responses","messages"):
        with tempfile.TemporaryDirectory(prefix="altra-wire-sse-") as tmp:
            copy=Path(tmp)/"copy.gguf";shutil.copyfile(model,copy)
            p,port=start(copy,1)
            try:
                s,f=stream(port,kind,("", "Hi",16))
                try:
                    read_first(f,kind)
                    with copy.open("r+b",buffering=0) as writer:
                        writer.seek(-1,os.SEEK_END);old=writer.read(1);writer.seek(-1,os.SEEK_END);writer.write(bytes([old[0]^1]));os.fsync(writer.fileno())
                    error=None
                    while True:
                        x=event(f,kind)
                        if x is None:break
                        assert x["type"] not in {"response.completed","response.incomplete","response.output_item.done","message_stop","message_delta"}
                        if x["type"]=="error":error=x
                    assert error and (error.get("code")=="model_unavailable" if kind=="responses" else error["error"]["type"]=="api_error"),error
                finally:f.close();s.close()
                out,err=p.communicate(timeout=30);assert p.returncode==2 and out==b"" and key.encode() not in err
                l=records(err);assert len(l)==1 and l[0]["result"]=="model-changed" and l[0]["complete"]=="false"
                failures.append({"protocol":kind,"error":error,"native":l[0]})
            finally:
                if p.poll() is None:p.kill();p.wait()
    assert len({x["request_id"] for x in result})==4 and len({x["item_id"] for x in result if x["item_id"]})==2
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"model_sha256":SHA,"source_exact_routes":contract.audit(),
            "actual_streams":result,"deliberate_disconnects":cancelled,"stale_model_failures":failures,
            "live_incremental_not_buffered":True,"exact_sync_and_cli_parity":True,"wrong_model_auth_malformed_and_tools_refused":True,
            "next_request_ready_after_disconnect":True,"state_and_tools_not_supported":True}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--altra",type=Path,required=True);p.add_argument("--qwen",type=Path,required=True)
    a=p.parse_args();print(json.dumps(verify(a.altra.resolve(),a.qwen.resolve()),sort_keys=True))
