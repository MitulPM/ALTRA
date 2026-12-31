#!/usr/bin/env python3
"""Real bounded local HTTP rejection, sync peer cancellation and synthetic socket backpressure."""
import argparse,hashlib,http.client,json,os,re,secrets,select,socket,struct,subprocess,time
from pathlib import Path
QWEN="qwen25-pinned-q8";TINY="tinystories-llama-reference"
# OpenAI completion actually uses exact model id; native raw has no selector.
def verify(binary,tiny,qwen):
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    backpressure=json.loads(subprocess.check_output([str(binary),"transport-backpressure-probe"],timeout=15,text=True))
    assert backpressure["synthetic_transport_only"] and backpressure["production_stream_write"]
    assert backpressure["unread_peer_backpressure"] and not backpressure["normal_finish"]
    assert backpressure["payload_bytes"]==16*1024*1024 and 0<backpressure["readable_prefix_bytes"]<backpressure["payload_bytes"]
    assert 190_000_000<=backpressure["elapsed_ns"]<=2_000_000_000
    evidence={}
    def start(path,profile,cap):
        p=subprocess.Popen([str(binary),profile,str(path),"0",str(cap)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],90)[0]
            line=p.stderr.readline().decode();m=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert m,(line,p.poll())
            return p,int(m.group(1))
        except BaseException:p.kill();p.wait();raise
    def run(path,profile,cap,endpoints,model):
        p,port=start(path,profile,cap);count=0;observed=[];timeouts=[];disconnects=[]
        def shape(path,r,status):
            if path.startswith("/v1/messages"):
                assert r["type"]=="error" and "type" in r["error"] and "message" in r["error"],r
            elif path.startswith("/v1/"):
                assert all(k in r["error"] for k in ("type","message","param","code")),r
            else:assert isinstance(r["error"],str),r
            if status==413:
                assert r["error"]=="request_too_large" if path.startswith("/altra/") else True
            return r
        def req(path,data=None,status=200):
            nonlocal count
            c=http.client.HTTPConnection("127.0.0.1",port,timeout=90)
            headers={"Authorization":"Bearer "+key}
            if data is not None:headers["Content-Type"]="application/json"
            try:
                body=None if data is None else data if isinstance(data,bytes) else json.dumps(data).encode()
                c.request("GET" if data is None else "POST",path,body,headers)
                r=c.getresponse();raw=r.read();count+=1
                assert r.status==status,(path,r.status,status,raw)
                assert r.getheader("Content-Type")=="application/json" and r.getheader("Connection")=="close" and len(raw)==int(r.getheader("Content-Length"))
                value=json.loads(raw)
                return shape(path,value,status) if status!=200 else value
            finally:c.close()
        def raw_socket(path,declared,data=b"",timeout=15):
            s=socket.create_connection(("127.0.0.1",port),timeout=timeout);s.settimeout(timeout)
            s.sendall((f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {key}\r\nContent-Type: application/json\r\nContent-Length: {declared}\r\n\r\n").encode()+data)
            return s
        def response(s,path,status):
            nonlocal count
            try:
                with s.makefile("rb") as f:
                    line=f.readline().decode().strip();assert line.startswith(f"HTTP/1.1 {status} "),(path,line,status)
                    headers={}
                    while True:
                        line=f.readline();assert line
                        if line==b"\r\n":break
                        k,v=line.decode().split(":",1);headers[k.lower()]=v.strip()
                    assert headers["content-type"]=="application/json" and headers["connection"]=="close"
                    raw=f.read(int(headers["content-length"]));count+=1;return shape(path,json.loads(raw),status)
            finally:s.close()
        def timeout(path):
            started=time.monotonic_ns()
            s=raw_socket(path,100,b"{")
            time.sleep(3);s.sendall(b" ") # cannot renew the absolute deadline
            r=response(s,path,408);elapsed=time.monotonic_ns()-started
            assert 4_700_000_000<elapsed<8_500_000_000,(path,elapsed)
            timeouts.append({"path":path,"elapsed_ns":elapsed,"reply":r})
        def disconnect(path,body,family):
            nonlocal count
            data=json.dumps(body).encode();s=raw_socket(path,len(data),data)
            # Leave enough time to admit a real request but not complete the
            # bounded 64-token prefill + 16 output path.
            time.sleep(.04 if family=="tiny" else .2)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0));s.close();count+=1
            assert req("/health")["status"]=="ready"
            disconnects.append(path)
        try:
            assert req("/health")["status"]=="ready"
            caps=req("/altra/v1/capabilities");assert caps["network_fallback"] is False
            for path,good,too_long in endpoints:
                observed.append({"path":path,"malformed_json":req(path,b"{",400),"trailing_json":req(path,json.dumps(good).encode()+b"{}",400),
                    "body_limit":response(raw_socket(path,8193),path,413),"context_or_prompt_limit":req(path,too_long,400)})
                if path.startswith("/v1/"):
                    assert req(path,dict(good,model="not-admitted"),404)["error"]
            if profile=="serve-local":
                timeout("/v1/completions")
                disconnect("/altra/v1/generate",{"input_ids":[1]*64,"max_tokens":16},"tiny")
                # Native ordinary request remains functional after cancellation.
                assert len(req("/altra/v1/generate",{"input_ids":[1,9038],"max_tokens":3})["token_ids"])==3
            else:
                timeout("/altra/v1/generate");timeout("/v1/messages")
                disconnect("/altra/v1/generate",{"input_ids":[9707]*64,"max_tokens":16},"qwen")
                # The former synchronous chat/wire pathways must cancel too.
                long=" word"*30
                disconnect("/v1/chat/completions",{"model":model,"messages":[{"role":"user","content":long}],"max_tokens":16},"qwen")
                disconnect("/v1/responses",{"model":model,"input":long,"max_output_tokens":16},"qwen")
                disconnect("/v1/messages",{"model":model,"messages":[{"role":"user","content":long}],"max_tokens":16},"qwen")
                assert len(req("/altra/v1/generate",{"input_ids":[9707],"max_tokens":3})["token_ids"])>0
            while count<cap:req("/health")
            assert count==cap,(count,cap)
            out,err=p.communicate(timeout=30);assert p.returncode==0 and out==b"" and key.encode() not in err
            logs=[dict(w.split("=",1) for w in row.split()[3:]) for row in err.decode().splitlines() if row.startswith("ALTRA sync cancelled ")]
            assert len(logs)==len(disconnects),(logs,disconnects)
            for l in logs:
                assert l["family"]==("tiny" if profile=="serve-local" else "qwen")
                assert l["phase"] in {"prefill","decode"} and int(l["completed"])<int(l["requested"]),l
            return {"requests":count,"actual_refusals":observed,"actual_read_timeouts":timeouts,"sync_disconnect_paths":disconnects,
                    "native_cancellation_logs":logs,"post_cancel_ready_and_generation":True,"fallback_disabled":True}
        finally:
            if p.poll() is None:p.kill();p.wait()
    # Tiny completion model id is the current pinned profile's public ID.
    tiny_endpoints=[
      ("/altra/v1/generate",{"input_ids":[1],"max_tokens":1},{"input_ids":[1]*65,"max_tokens":1}),
      ("/v1/completions",{"model":TINY,"prompt":[1],"max_tokens":1},{"model":TINY,"prompt":[1]*65,"max_tokens":1})]
    t=run(tiny,"serve-local",18,tiny_endpoints,TINY)
    long=" word"*90
    qwen_endpoints=[
      ("/altra/v1/generate",{"input_ids":[9707],"max_tokens":1},{"input_ids":[9707]*65,"max_tokens":1}),
      ("/v1/chat/completions",{"model":QWEN,"messages":[{"role":"user","content":"Hi"}],"max_tokens":1},{"model":QWEN,"messages":[{"role":"user","content":long}],"max_tokens":1}),
      ("/v1/responses",{"model":QWEN,"input":"Hi","max_output_tokens":1},{"model":QWEN,"input":long,"max_output_tokens":1}),
      ("/v1/messages",{"model":QWEN,"messages":[{"role":"user","content":"Hi"}],"max_tokens":1},{"model":QWEN,"messages":[{"role":"user","content":long}],"max_tokens":1}),
      ("/v1/messages/count_tokens",{"model":QWEN,"messages":[{"role":"user","content":"Hi"}]},{"model":QWEN,"messages":[{"role":"user","content":long}]})]
    q=run(qwen,"serve-local-qwen-api",42,qwen_endpoints,QWEN)
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"synthetic_backpressure":backpressure,
            "actual_tiny":t,"actual_qwen":q,"scope":"Exact admitted fixed Tiny/Qwen profiles, not hard interruption within a graph step or unqualified MoE."}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary",type=Path);p.add_argument("tiny",type=Path);p.add_argument("qwen",type=Path)
    a=p.parse_args();print(json.dumps(verify(a.binary.resolve(),a.tiny.resolve(),a.qwen.resolve()),sort_keys=True))
