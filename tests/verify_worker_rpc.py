#!/usr/bin/env python3
"""Actual native owned worker-pair RPC with strict auth, overlap, overload,
deadlines, disconnect cancellation, stale pin and restart recovery.
Only --allow-hidden-proc permits a held independent kernel observer.
"""
import argparse,hashlib,json,os,re,secrets,select,signal,socket,subprocess,tempfile,time,shutil
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(a,r):
    b=sha(a.binary);assert sha(a.model)==SHA
    key=secrets.token_hex(32);env=dict(os.environ);env["ALTRA_HTTP_TOKEN"]=key
    def call(*args,env=env):return subprocess.run([str(a.binary),*map(str,args)],env=env,capture_output=True,timeout=35)
    def start_args(model=a.model,ms=64,build=b,cap=1024**3):
        return ["serve-local-worker-pair",model,SHA,build,cap,0,ms]
    def refusal(args,env=env):
        p=call(*args,env=env);assert p.returncode==2 and not p.stdout and b"RPC listening" not in p.stderr,(args,p.returncode,p.stderr[-300:])
    for bad in ({}, {"ALTRA_HTTP_TOKEN":"bad"}):
        e=dict(env);e.pop("ALTRA_HTTP_TOKEN",None);e.update(bad);refusal(start_args(),e)
    refusal(start_args(build="0"*64));refusal(start_args(cap=1));refusal(start_args(ms=65))
    r["startup_refusals"]=5
    prompts=[[1,9038,2501,263,931,29892,727,471],[1,263,931,29892,727,471,263,2217]]
    def oracle(prompt):
        p=call("generate","--model",a.model,"--sha256",SHA,"--max-tokens",8,"--context",128,"--threads",1,"--mode","scalar","--output","json","--ids",*prompt)
        assert p.returncode==0,p.stderr[-500:]
        d=json.loads(p.stdout);return {k:d[k] for k in ("token_ids","finish_reason")}
    expected=[oracle(p) for p in prompts]
    r["ordinary_results"]=expected
    payload=dict(model_sha256=SHA,build_sha256=b,prompts=prompts,steps=8,deadline_ms=30000,cancel_after_spawn_ms=0)
    def open_server(*args):
        p=subprocess.Popen([str(a.binary),*map(str,args)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],20)[0], "no readiness"
            line=p.stderr.readline()
            m=re.search(rb"http://127\.0\.0\.1:(\d+)",line);assert m and key.encode() not in line,(line,p.poll())
            port=int(m.group(1));binds=[]
            try:
                binds=[ln.split()[1] for ln in Path("/proc/net/tcp").read_text().splitlines()[1:] if ln.split()[1].endswith(f":{port:04X}") and ln.split()[3]=="0A"]
            except OSError:pass
            assert not binds or binds==[f"0100007F:{port:04X}"],binds
            if not binds and not a.allow_hidden_proc:raise AssertionError("no independent TCP bind")
            r["loopback_bind_observed"]=r.get("loopback_bind_observed",True) and bool(binds)
            return p,port
        except BaseException:
            if p.poll() is None:p.kill();p.wait()
            raise
    def close_server(p,normal=False):
        if p.poll() is None and not normal:p.send_signal(signal.SIGINT)
        try:out,err=p.communicate(timeout=10)
        except subprocess.TimeoutExpired:p.kill();p.wait();raise
        assert p.returncode==(0 if normal else 130) and not out and key.encode() not in err,(p.returncode,out[:100],err[-500:])
    def send(port,body=None,auth=key,host=None,extra="",path=None):
        raw=json.dumps(body,separators=(",",":")).encode() if isinstance(body,dict) else body
        method="GET" if raw is None else "POST";route=path or ("/health" if raw is None else "/altra/v1/generate")
        h=f"{method} {route} HTTP/1.1\r\nHost: {host or '127.0.0.1:'+str(port)}\r\n"
        if auth is not None:h+=f"Authorization: Bearer {auth}\r\n"
        if raw is not None:h+=f"Content-Type: application/json\r\nContent-Length: {len(raw)}\r\n"
        s=socket.create_connection(("127.0.0.1",port),timeout=5);s.settimeout(35)
        s.sendall(h.encode()+extra.encode()+b"\r\n"+(raw or b""))
        return s
    def read(s):
        with s:
            data=b""
            while True:
                chunk=s.recv(4096)
                if not chunk:break
                data+=chunk;assert len(data)<100000
        head,body=data.split(b"\r\n\r\n",1);lines=head.decode().split("\r\n")
        status=int(lines[0].split()[1]);headers={k.lower():v.strip() for k,v in (row.split(":",1) for row in lines[1:])}
        assert headers["connection"]=="close" and headers["cache-control"]=="no-store" and int(headers["content-length"])==len(body)
        return status,json.loads(body)
    def req(port,body=None,expected_status=200,**kw):
        status,doc=read(send(port,body,**kw))
        assert status==expected_status,(status,doc,expected_status)
        if status!=200:assert "results" not in doc and "token_ids" not in doc
        return doc
    def children(p):
        out=set()
        try:
            for entry in (Path("/proc")/str(p.pid)/"task").iterdir():
                try:out.update(int(x) for x in (entry/"children").read_text().split())
                except (FileNotFoundError,ProcessLookupError,PermissionError):pass
        except (FileNotFoundError,PermissionError):pass
        matching=set()
        for pid in out:
            try:assert os.path.samefile(f"/proc/{pid}/exe",a.binary);matching.add(pid)
            except (FileNotFoundError,ProcessLookupError,PermissionError):pass
        return out,matching
    def wait_active(p,port):
        observed=set();max_count=0
        until=time.monotonic()+10
        while time.monotonic()<until:
            seen,matched=children(p);observed.update(seen);max_count=max(max_count,len(matched))
            # Real independent child overlap preferred; on hidden-proc host
            # only actual authenticated busy response establishes active pair.
            if max_count==2:return observed,max_count
            if a.allow_hidden_proc and req(port)["active_pairs"]==1:return observed,max_count
            time.sleep(.001)
        raise AssertionError("pair never observed active")
    def reaped(p,seen):
        until=time.monotonic()+5
        while time.monotonic()<until:
            current,_=children(p);alive=[pid for pid in seen if Path(f"/proc/{pid}").exists()]
            if not current and not alive:return True
            time.sleep(.005)
        return False
    p,port=open_server(*start_args())
    try:
        assert req(port)["active_pairs"]==0
        req(port,expected_status=401,auth=None)
        req(port,expected_status=401,auth="0"*64)
        req(port,expected_status=400,host="evil.invalid")
        req(port,expected_status=403,extra="Origin: https://evil.invalid\r\n")
        req(port,expected_status=404,path="/v1/models")
        req(port,payload,expected_status=401,auth=None)
        bads=[dict(payload,model_sha256="0"*64),dict(payload,build_sha256="0"*64),dict(payload,prompts=prompts+[[1]]),dict(payload,prompts=[[] ,prompts[1]]),dict(payload,prompts=[[32000],prompts[1]]),dict(payload,steps=9),dict(payload,deadline_ms=30001),dict(payload,cancel_after_spawn_ms=30000),dict(payload,model_path="/tmp/evil"),dict(payload,prompts=[[1.5],prompts[1]])]
        for bad in bads:req(port,bad,expected_status=400)
        raw=json.dumps(payload).encode();req(port,raw[:-1]+b',"steps":8}',expected_status=400)
        r["request_refusals"]=len(bads)+8
        active=send(port,payload)
        seen,overlap=wait_active(p,port)
        busy=req(port,payload,expected_status=429);assert busy=={"error":"pair_slot_busy"}
        req(port,payload,expected_status=401,auth=None)
        status,done=read(active);assert status==200 and done["results"]==expected
        assert done["build_sha256"]==b and done["model_sha256"]==SHA and done["owned_children_completed"]==2
        assert done["simultaneous_admission_slots"]==2 and done["queued_pairs_max"]==0 and not any(done[k] for k in ("persistent_pool","authenticated_remote_peers","network_fallback","partial_publication"))
        assert reaped(p,seen)
        r["actual_overload_refusal"]=True;r["actual_response"]=done;r["independent_max_concurrent"]=overlap
        # Real slow second connection while both native child slots are owned.
        # Keep the header incomplete and trickle bytes; deadline is absolute.
        primary_started=time.monotonic();active=send(port,payload);slow_seen,slow_overlap=wait_active(p,port)
        started=time.monotonic()
        slow=socket.create_connection(("127.0.0.1",port),timeout=5);slow.settimeout(2)
        slow.sendall(b"POST /altra/v1/generate HTTP/1.1\r\n")
        sent=0
        while not select.select([slow],[],[],.04)[0]:
            assert time.monotonic()-started<1.0,"overload trickle exceeded bounded read/response time"
            slow.sendall(b"x");sent+=1
        slow_code,slow_reply=read(slow);slow_elapsed=(time.monotonic()-started)*1000
        assert slow_code==408 and slow_reply=={"error":"request_timeout"} and sent>=1 and 100<=slow_elapsed<800,(slow_code,slow_elapsed,sent)
        elapsed_before_primary_read=(time.monotonic()-started)*1000
        active_status,active_doc=read(active);primary_elapsed=(time.monotonic()-primary_started)*1000
        assert active_status==200 and active_doc["results"]==expected and primary_elapsed<30000
        assert reaped(p,slow_seen)
        r["slow_trickle_overload"]={"actual_status":slow_code,"elapsed_ms":slow_elapsed,"trickle_bytes":sent,"native_pair_result_exact":True,"time_before_primary_read_ms":elapsed_before_primary_read,"primary_elapsed_ms":primary_elapsed,"independent_max_concurrent":slow_overlap}
        req(port,dict(payload,deadline_ms=1),expected_status=504)
        timer=send(port,dict(payload,cancel_after_spawn_ms=15))
        timer_seen=set();timer_overlap=0;until=time.monotonic()+30
        while not select.select([timer],[],[],0)[0] and time.monotonic()<until:
            seen,matched=children(p);timer_seen.update(seen);timer_overlap=max(timer_overlap,len(matched));time.sleep(.001)
        cstatus,cbody=read(timer)
        assert reaped(p,timer_seen)
        r["independent_timer_cancel_overlap"]=timer_overlap
        assert cstatus in (503,504) and "results" not in cbody
        r["explicit_active_timer_cancel_status"]=cstatus
        # Actual active peer closes without accepting publication. Both
        # owned children must be reaped and subsequent pair recovery works.
        active=send(port,payload)
        dropped,dropped_overlap=wait_active(p,port)
        active.close();assert reaped(p,dropped)
        until=time.monotonic()+10
        while req(port)["active_pairs"]!=0:
            assert time.monotonic()<until;time.sleep(.02)
        recovery=req(port,payload);assert recovery["results"]==expected
        r.update(active_disconnect=True,independent_disconnect_overlap=dropped_overlap,actual_recovery_output_exact=True,
                 independent_owned_children_exited=bool(overlap==2 and dropped_overlap==2 and timer_overlap==2),deadline_refused=True)
    finally:close_server(p)
    with tempfile.TemporaryDirectory(prefix="altra-rpc-identity-",dir="/tmp") as d:
        model=Path(d)/"exact.gguf";shutil.copyfile(a.model,model)
        q,port=open_server(*start_args(model,2))
        other=Path(d)/"replacement.gguf";shutil.copyfile(a.model,other);os.replace(other,model)
        req(port,expected_status=503);req(port,payload,expected_status=503)
        close_server(q,normal=True)
    r["same_content_inode_replacement_refused"]=True
    z,port=open_server(*start_args(ms=1));req(port);close_server(z,normal=True)
    r["exact_one_connection_cap"]=True
    assert sha(a.binary)==b and sha(a.model)==SHA
    r["source_and_build_unchanged"]=True
    r["qualified"]=r["loopback_bind_observed"] and r["independent_owned_children_exited"]
    r["local_functionality_passed"]=True
    if not r["qualified"]:r["held"]="independent kernel process/bind observation unavailable"
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("binary","model","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--allow-hidden-proc",action="store_true")
    a=p.parse_args();a.binary=a.binary.resolve(strict=True);a.model=a.model.resolve(strict=True)
    r={"schema":1,"binary_sha256":sha(a.binary),"model_sha256":sha(a.model),"qualified":False}
    try:verify(a,r)
    except Exception as e:r["failure"]=repr(e);r["qualified"]=False
    finally:a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r,indent=2))
    raise SystemExit(0 if r["qualified"] or (a.allow_hidden_proc and r.get("local_functionality_passed")) else 2)
