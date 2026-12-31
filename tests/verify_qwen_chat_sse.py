#!/usr/bin/env python3
"""Actual Qwen resident incremental Chat SSE proof, native graph parity and cancellation."""
import argparse,hashlib,http.client,json,os,re,secrets,select,shutil,socket,struct,subprocess,tempfile,time
from pathlib import Path
import verify_qwen_chat_http as contract
MODEL=contract.MODEL;SHA=contract.SHA
def verify(binary,model):
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    cases=[
      ([{"role":"system","content":""},{"role":"user","content":"Hi"}],4),
      ([{"role":"system","content":"Answer only yes."},{"role":"user","content":"Is 1+1=2?"}],8),
    ]
    def oracle(messages,steps):
        args=[x for m in messages for x in (m["role"],m["content"])]
        def cli(*a):return subprocess.check_output([str(binary),*map(str,a)],stderr=subprocess.DEVNULL,timeout=120)
        prompt=list(map(int,cli("qwen-chat-tokenize",model,"generate",*args).split()))
        ids=list(map(int,cli("qwen-chat-ids",model,128,steps,"q8zen4",*args).split()))
        text=cli("qwen-detokenize",model,"skip",*ids).decode("utf-8")
        return prompt,ids,text
    expected=[oracle(m,n) for m,n in cases]
    def start(path,n,profile="serve-local-qwen-chat"):
        p=subprocess.Popen([str(binary),profile,str(path),"0",str(n)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],90)[0]
            line=p.stderr.readline().decode();m=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert m,(line,p.poll())
            return p,int(m.group(1))
        except BaseException:p.kill();p.wait();raise
    def request(port,payload=None,status=200,auth=True,path="/v1/chat/completions"):
        h={"Authorization":"Bearer "+key} if auth else {}
        method="GET";body=None
        if payload is not None:h["Content-Type"]="application/json";method="POST";body=payload if isinstance(payload,bytes) else json.dumps(payload).encode()
        c=http.client.HTTPConnection("127.0.0.1",port,timeout=60)
        try:
            c.request(method,path,body=body,headers=h);r=c.getresponse();raw=r.read()
            assert r.status==status,(r.status,status,raw)
            assert r.getheader("Content-Type")=="application/json"
            return json.loads(raw)
        finally:c.close()
    def stream(port,messages,steps,usage=True):
        data={"model":MODEL,"messages":messages,"max_tokens":steps,"stream":True,"temperature":0}
        if usage:data["stream_options"]={"include_usage":True}
        raw=json.dumps(data).encode()
        sock=socket.create_connection(("127.0.0.1",port),timeout=60);sock.settimeout(60)
        sock.sendall((f"POST /v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {key}\r\nContent-Type: application/json\r\nContent-Length: {len(raw)}\r\n\r\n").encode()+raw)
        f=sock.makefile("rb")
        try:
            line=f.readline().decode().strip();assert line=="HTTP/1.1 200 OK",line
            headers={}
            while True:
                line=f.readline();assert line
                if line==b"\r\n":break
                k,v=line.decode().split(":",1);headers[k.lower()]=v.strip()
            assert headers["content-type"].startswith("text/event-stream")
            assert headers["connection"]=="close" and headers["cache-control"]=="no-store" and "content-length" not in headers and "transfer-encoding" not in headers
            return sock,f
        except BaseException:f.close();sock.close();raise
    def event(f):
        line=f.readline()
        if not line:return None
        assert line.startswith(b"data: ") and line.endswith(b"\n"),line
        assert f.readline()==b"\n"
        text=line[6:].strip().decode("utf-8",errors="strict")
        return "[DONE]" if text=="[DONE]" else json.loads(text)
    def normal(port,msg,steps,oracle_result,usage=True):
        prompt,ids,text=oracle_result;stop=ids[-1]==151645;finish="stop" if stop else "length"
        sock,f=stream(port,msg,steps,usage)
        first_content=None;last=None;parts=[];ids_seen=set();created=set();role=False;finished=False;usage_seen=False;done=False
        try:
            while True:
                x=event(f)
                if x is None:break
                assert not done
                if x=="[DONE]":
                    assert finished and (usage_seen==usage);done=True;last=time.monotonic_ns();continue
                assert contract.conforms(x,contract.SPEC["components"]["schemas"]["ChatChunk"]),x
                assert x["object"]=="chat.completion.chunk" and x["model"]==MODEL
                ids_seen.add(x["id"]);created.add(x["created"])
                if not x["choices"]:
                    assert usage and finished and not usage_seen
                    assert x["usage"]=={"prompt_tokens":len(prompt),"completion_tokens":len(ids),"total_tokens":len(prompt)+len(ids)}
                    usage_seen=True;continue
                if usage:assert "usage" in x and x["usage"] is None
                else:assert "usage" not in x
                ch=x["choices"][0];d=ch["delta"]
                if not role:
                    assert d=={"role":"assistant"} and ch["finish_reason"] is None;role=True;continue
                if ch["finish_reason"] is not None:
                    assert not finished and d=={} and ch["finish_reason"]==finish;finished=True;continue
                assert not finished and d.get("content")
                if first_content is None:first_content=time.monotonic_ns()
                parts.append(d["content"])
            assert done and finished and role and len(ids_seen)==len(created)==1
            assert "".join(parts)==text,("".join(parts),text)
            assert first_content and last>first_content
            return {"id":next(iter(ids_seen)),"prompt_tokens":len(prompt),"generated":len(ids),"text_events":len(parts),"finish":finish,"text":text,"actual_native_ids":ids,
                    "client_first_text_to_done_ns":last-first_content,"include_usage":usage}
        finally:f.close();sock.close()
    def health(port):return request(port,path="/health")["status"]=="ready"
    def records(stderr):return [dict(w.split("=",1) for w in l.split()[2:]) for l in stderr.decode().splitlines() if l.startswith("ALTRA SSE ")]
    p,port=start(model,14)
    result=[]
    try:
        caps=request(port,path="/altra/v1/capabilities");assert caps["openai_chat_completions_streaming_subset"] and not caps["streaming"]
        good={"model":MODEL,"messages":cases[0][0],"max_tokens":4}
        assert request(port,dict(good,stream=1),400)["error"]["code"]=="invalid_stream_parameter"
        assert request(port,dict(good,stream_options={"include_usage":True}),400)["error"]["code"]=="invalid_stream_options"
        assert request(port,dict(good,stream=True,stream_options={"include_usage":True,"anything":False}),400)["error"]["code"]=="invalid_stream_options"
        assert request(port,dict(good,stream=True),401,False)["error"]["type"]=="authentication_error"
        assert request(port,dict(good,model="other",stream=True),404)["error"]["code"]=="model_not_found"
        for (msg,n),oracle_result in zip(cases,expected):
            ordinary=request(port,{"model":MODEL,"messages":msg,"max_tokens":n})
            row=normal(port,msg,n,oracle_result)
            assert ordinary["choices"][0]["message"]["content"]==row["text"] and ordinary["choices"][0]["finish_reason"]==row["finish"]
            assert ordinary["usage"]=={"prompt_tokens":row["prompt_tokens"],"completion_tokens":row["generated"],"total_tokens":row["prompt_tokens"]+row["generated"]}
            result.append(row)
        result.append(normal(port,cases[0][0],4,expected[0],False))
        # Close after a real content delta, NOT just the role/headers.
        sock,f=stream(port,cases[0][0],16)
        try:
            role=event(f);assert role["choices"][0]["delta"]=={"role":"assistant"}
            first=event(f);assert first["choices"][0]["delta"]["content"]
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0))
        finally:f.close();sock.close()
        assert health(port)
        assert health(port)
        out,err=p.communicate(timeout=30);assert p.returncode==0 and out==b"" and key.encode() not in err
        log=records(err);assert len(log)==4,log
        for x,y in zip(log[:3],result):
            assert x["complete"]=="true" and x["result"]==y["finish"] and int(x["generated"])==y["generated"] and int(x["text_events"])==y["text_events"]
            assert 0<int(x["first_data_written_ns"])<int(x["last_generated_ns"]),x
            y["native_first_write_before_last_generated_ns"]=int(x["last_generated_ns"])-int(x["first_data_written_ns"])
        cancelled=log[3]
        assert cancelled["complete"]=="false" and 0<int(cancelled["generated"])<16
        assert cancelled["result"] in {"peer-unavailable","write-refused","finish-write-refused"},cancelled
    finally:
        if p.poll() is None:p.kill();p.wait()
    # Other opt-in API retains genuine chat SSE; Responses/Messages streaming is independently tested.
    p,port=start(model,2,"serve-local-qwen-api")
    try:
        extended=normal(port,cases[0][0],4,expected[0]);assert health(port)
        out,err=p.communicate(timeout=30);assert p.returncode==0 and out==b""
        assert records(err)[0]["complete"]=="true"
    finally:
        if p.poll() is None:p.kill();p.wait()
    # Real stale mapped identity after first text, only a disposable copy.
    # Use streaming disk copy to avoid loading the whole model into RAM.
    with tempfile.TemporaryDirectory(prefix="altra-qwen-sse-") as tmp:
        copy=Path(tmp)/"copy.gguf";shutil.copyfile(model,copy)
        p,port=start(copy,1)
        try:
            sock,f=stream(port,cases[0][0],16)
            try:
                assert event(f)["choices"][0]["delta"]=={"role":"assistant"}
                assert event(f)["choices"][0]["delta"]["content"]
                with copy.open("r+b",buffering=0) as writer:
                    writer.seek(-1,os.SEEK_END);old=writer.read(1);writer.seek(-1,os.SEEK_END);writer.write(bytes([old[0]^1]));os.fsync(writer.fileno())
                error=None
                while True:
                    x=event(f)
                    if x is None:break
                    assert x!="[DONE]"
                    if "error" in x:error=x["error"];continue
                    assert x["choices"][0]["finish_reason"] is None
                assert error and error["code"]=="model_unavailable",error
            finally:f.close();sock.close()
            out,err=p.communicate(timeout=30);assert p.returncode==2 and out==b"" and key.encode() not in err
            failed=records(err);assert len(failed)==1 and failed[0]["result"]=="model-changed" and failed[0]["complete"]=="false"
        finally:
            if p.poll() is None:p.kill();p.wait()
    assert {r["finish"] for r in result}=={"stop","length"}
    assert len({r["id"] for r in result+[extended]})==4
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"model_sha256":SHA,
            "profile_routes":contract.audit(),"actual_streams":result,"extended_chat_stream":extended,
            "deliberate_disconnect":cancelled,"next_request_ready_after_disconnect":True,"stale_model_failure_no_done":True,
            "malformed_stream_options_refused":True,"actual_sync_and_cli_parity":True,"no_buffered_sse":True,
            "responses_messages_streams_not_tested_here":True}
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--altra",type=Path,required=True);parser.add_argument("--qwen",type=Path,required=True)
    args=parser.parse_args();print(json.dumps(verify(args.altra.resolve(),args.qwen.resolve()),sort_keys=True))
