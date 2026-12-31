#!/usr/bin/env python3
"""True incremental local SSE witness using ordinary TCP/HTTP clients.

Checks exact pinned TinyStories text, standard completion chunks, first write
before final model production, actual client arrival, bounded disconnect
cancellation, and no successful terminal marker after a model identity fault.
No external services, no SDK/agent or full OpenAI compatibility claim.
"""
import hashlib,http.client,json,os,re,secrets,select,socket,struct,subprocess,sys,tempfile,time
from pathlib import Path

if len(sys.argv)!=3:raise SystemExit("usage: verify_openai_sse.py /absolute/altra /absolute/stories.gguf")
binary,model=map(lambda p:str(Path(p).resolve()),sys.argv[1:])
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
MODEL_ID="tinystories-llama-reference"
env={"PATH":"/usr/bin:/bin","LC_ALL":"C","ALTRA_HTTP_TOKEN":secrets.token_hex(32)}
assert hashlib.sha256(Path(model).read_bytes()).hexdigest()==SHA

def start(path,n):
    p=subprocess.Popen([binary,"serve-local",str(path),"0",str(n)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        ready,_,_=select.select([p.stderr],[],[],30);assert ready,"no ready"
        line=p.stderr.readline().decode()
        m=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert m and env["ALTRA_HTTP_TOKEN"] not in line
        return p,int(m.group(1))
    except BaseException:
        p.kill();p.wait();raise

def stream(port,prompt,steps=16):
    data=json.dumps({"model":MODEL_ID,"prompt":prompt,"max_tokens":steps,"temperature":0,"stream":True},
                    separators=(",",":")).encode()
    sock=socket.create_connection(("127.0.0.1",port),timeout=20)
    sock.settimeout(20)
    sock.sendall((f"POST /v1/completions HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                  f"Authorization: Bearer {env['ALTRA_HTTP_TOKEN']}\r\nContent-Type: application/json\r\n"
                  f"Content-Length: {len(data)}\r\n\r\n").encode()+data)
    f=sock.makefile("rb")
    status=f.readline().decode().strip()
    assert status=="HTTP/1.1 200 OK",status
    headers={}
    while True:
        ln=f.readline();assert ln,"eof in SSE headers"
        if ln==b"\r\n":break
        k,v=ln.decode().split(":",1);headers[k.lower()]=v.strip()
    assert headers["content-type"].startswith("text/event-stream")
    assert headers["connection"]=="close" and headers["cache-control"]=="no-store"
    assert "content-length" not in headers and "transfer-encoding" not in headers
    return sock,f

def event(f):
    line=f.readline()
    if not line:return None
    assert line.startswith(b"data: ") and line.endswith(b"\n"),line
    assert f.readline()==b"\n"
    text=line.removeprefix(b"data: ").strip().decode("utf-8")
    return "[DONE]" if text=="[DONE]" else json.loads(text)

def oracle(prompt,steps):
    prompt_ids=list(map(int,subprocess.check_output([binary,"tokenize",model,prompt],timeout=30).split())) if isinstance(prompt,str) else prompt
    ids=list(map(int,subprocess.check_output([binary,"run-ids",model,str(steps),*map(str,prompt_ids)],timeout=30).split()))
    text=subprocess.check_output([binary,"detokenize",model,*map(str,ids)],timeout=30).decode("utf-8")
    return ids,text

def normal(port,prompt,steps):
    ids,expected=oracle(prompt,steps)
    sock,f=stream(port,prompt,steps)
    try:
        parts=[];first=None;last=None;ids_seen=set();times=set();finishes=[];terminal=False
        while True:
            e=event(f)
            if e is None:break
            if e=="[DONE]":
                assert not terminal and len(finishes)==1
                terminal=True;last=time.monotonic_ns();continue
            assert not terminal and "error" not in e,e
            assert e["object"]=="text_completion" and e["model"]==MODEL_ID
            assert re.fullmatch(r"cmpl-altra-[0-9a-f]{32}",e["id"])
            ids_seen.add(e["id"]);times.add(e["created"])
            assert len(e["choices"])==1
            choice=e["choices"][0]
            assert choice["index"]==0 and choice["logprobs"] is None
            if choice["finish_reason"] is None:
                assert not finishes and choice["text"]
                if first is None:first=time.monotonic_ns()
                parts.append(choice["text"])
            else:
                assert choice["text"]=="" and not finishes
                finishes.append(choice["finish_reason"])
        assert terminal and len(ids_seen)==len(times)==1
        assert "".join(parts)==expected,("".join(parts),expected)
        finish="stop" if ids[-1]==2 else "length"
        assert finishes==[finish]
        if first is not None:assert last>first
        return len(ids),len(parts),finish,0 if first is None else last-first
    finally:f.close();sock.close()

def health(port):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=20)
    try:
        c.request("GET","/health",headers={"Authorization":"Bearer "+env["ALTRA_HTTP_TOKEN"]})
        r=c.getresponse();assert r.status==200 and json.loads(r.read())["status"]=="ready"
    finally:c.close()

def records(stderr):
    result=[]
    for line in stderr.decode().splitlines():
        if line.startswith("ALTRA SSE "):
            result.append(dict(word.split("=",1) for word in line.split()[2:]))
    return result

prompt=[1,9038,2501]
p,port=start(model,4)
try:
    generated,events,finish,gap=normal(port,prompt,16)
    assert events>=2 and generated==16
    sock,f=stream(port,prompt,16)
    try:
        first=event(f);assert isinstance(first,dict) and first["choices"][0]["finish_reason"] is None
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0))
    finally:
        f.close();sock.close()
    health(port)
    text_result=normal(port,"Once upon",8)
    assert text_result[0]==8
    out,err=p.communicate(timeout=15)
    assert p.returncode==0 and out==b"" and env["ALTRA_HTTP_TOKEN"].encode() not in err
    result=records(err);assert len(result)==3,result
    a,b,c=result
    assert c["complete"]=="true" and int(c["generated"])==8
    assert a["complete"]=="true" and a["result"]==finish
    assert int(a["generated"])==generated and int(a["text_events"])==events
    assert 0<int(a["first_data_written_ns"])<int(a["last_generated_ns"]),a
    assert b["complete"]=="false" and 0<int(b["generated"])<16,b
    assert b["result"] in {"peer-unavailable","write-refused","finish-write-refused"},b
    print("Actual stream: tokens=%d text_events=%d finish=%s client_first_to_DONE_ns=%d first_write_before_final_generation_ns=%d"%
          (generated,events,finish,gap,int(a["last_generated_ns"])-int(a["first_data_written_ns"])))
    print("Disconnect cancellation: generated=%s of requested=%s result=%s; next authenticated health works"%(b["generated"],b["requested"],b["result"]))
finally:
    if p.poll() is None:p.kill();p.wait()

# Actual runtime failure after initial output: modify a disposable copy in
# place (not truncate mappings). No original model alteration and no partial
# success terminal [DONE]. Model mutation is an adversarial test only.
with tempfile.TemporaryDirectory(prefix="altra-sse-") as directory:
    copied=Path(directory)/"copy.gguf"
    copied.write_bytes(Path(model).read_bytes())
    p,port=start(copied,1)
    try:
        sock,f=stream(port,prompt,16)
        try:
            first=event(f);assert isinstance(first,dict) and first["choices"][0]["finish_reason"] is None
            with copied.open("r+b",buffering=0) as writer:
                writer.seek(-1,os.SEEK_END);old=writer.read(1);writer.seek(-1,os.SEEK_END)
                writer.write(bytes([old[0]^1]));os.fsync(writer.fileno())
            problem=None
            while True:
                e=event(f)
                if e is None:break
                assert e!="[DONE]"
                if "error" in e:problem=e["error"];continue
                assert e["choices"][0]["finish_reason"] is None
            assert problem and problem["code"]=="model_unavailable",problem
        finally:f.close();sock.close()
        out,err=p.communicate(timeout=15)
        assert p.returncode==2 and out==b"" and env["ALTRA_HTTP_TOKEN"].encode() not in err
        result=records(err);assert len(result)==1
        assert result[0]["result"]=="model-changed" and result[0]["complete"]=="false"
        assert int(result[0]["generated"])<16
        print("Changed disposable model after first data: structured SSE failure, no finish/[DONE], generation stopped, process safely exited")
    finally:
        if p.poll() is None:p.kill();p.wait()
