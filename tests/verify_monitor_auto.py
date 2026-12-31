#!/usr/bin/env python3
"""Real read-only Tiny catalog/Qwen queue monitor + pinned auto-plan receipts."""
import hashlib,json,os,re,secrets,socketserver,subprocess,sys,tempfile,threading,time,urllib.error,urllib.request
from pathlib import Path
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
def verify(binary,tiny,qwen):
    binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    def cli(*args,env=None,ok=True,timeout=60):
        p=subprocess.run([str(binary),*map(str,args)],env=env,capture_output=True,text=True,timeout=timeout)
        assert (p.returncode==0)==ok,(args[:3],p.returncode,p.stdout[:300],p.stderr[:300])
        if not ok:assert p.stdout==""
        return p
    def obj(*args,env=None):return json.loads(cli(*args,env=env).stdout)
    def monitor(profile,port,alias,sha,role,env,ok=True):
        p=cli("monitor",profile,port,alias,sha,role,env=env,ok=ok)
        for key in ("ALTRA_HTTP_TOKEN","ALTRA_QUEUE_ADMIN_TOKEN","ALTRA_QUEUE_USER_A_TOKEN","ALTRA_QUEUE_USER_B_TOKEN"):
            if env.get(key):assert env[key] not in p.stdout+p.stderr
        if not ok:return None
        row=json.loads(p.stdout)
        assert row["read_only"] and row["alias"]==alias and row["model_sha256"]==sha and row["backend"]=="cpu" and row["hardware_acceleration_measured"] is False
        assert all(row[x] is None for x in ("gpu_bytes","resident_rss_bytes","working_set_bytes","memory_pressure","battery_percent","temperature_celsius"))
        return row
    class Server:
        def __init__(self,args,env):
            self.env=env;self.log=tempfile.TemporaryFile()
            self.child=subprocess.Popen([str(binary),*map(str,args)],env=env,stdout=self.log,stderr=self.log)
            self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            end=time.monotonic()+30
            while time.monotonic()<end:
                self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
                if m:self.port=int(m.group(1));self.url=f"http://127.0.0.1:{self.port}";break
                assert self.child.poll() is None,(args[0],self.child.returncode)
                time.sleep(.02)
            else:self.close();raise AssertionError("listener absent")
        def req(self,path,key,body=None):
            h={"Authorization":"Bearer "+self.env[key]}
            data=None
            if body is not None:data=json.dumps(body,separators=(",",":")).encode();h["Content-Type"]="application/json"
            try:
                with self.op.open(urllib.request.Request(self.url+path,data=data,headers=h),timeout=40) as r:return r.status,json.load(r)
            except urllib.error.HTTPError as e:return e.code,json.load(e)
        def close(self):
            if self.child.poll() is None:self.child.terminate()
            try:self.child.wait(timeout=5)
            except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
            self.log.close()
    with tempfile.TemporaryDirectory(prefix="altra-monitor-") as d:
        cat=Path(d)/"catalog";cli("catalog-init",cat)
        cli("catalog-add-reference",cat,"tiny",tiny,TINY)
        cli("catalog-add-reference",cat,"qwen",qwen,QWEN)
        before={str(p.relative_to(cat)):hashlib.sha256(p.read_bytes()).hexdigest() for p in cat.rglob("*") if p.is_file()}
        env={**os.environ,"ALTRA_HTTP_TOKEN":secrets.token_hex(32)}
        c=Server(["serve-local-catalog",cat,"tiny","0","250","10000","lazy",TINY],env)
        try:
            a=monitor("catalog",c.port,"tiny",TINY,"owner",env)
            assert a["state"]=="unloaded" and a["mapped_model_bytes"]==0 and a["loads"]==a["generation_dispatches"]==0
            assert monitor("catalog",c.port,"tiny",TINY,"owner",env)==a
            assert c.req("/altra/v1/lifecycle/status","ALTRA_HTTP_TOKEN")[1]["load_count"]==0
            monitor("catalog",c.port,"wrong",TINY,"owner",env,False)
            monitor("catalog",c.port,"tiny",QWEN,"owner",env,False)
            monitor("catalog",c.port,"tiny",TINY,"admin",env,False)
            bad_env={**env,"ALTRA_HTTP_TOKEN":secrets.token_hex(32)}
            monitor("catalog",c.port,"tiny",TINY,"owner",bad_env,False)
            assert c.req("/altra/v1/lifecycle/load","ALTRA_HTTP_TOKEN",{})[0]==200
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                r=monitor("catalog",c.port,"tiny",TINY,"owner",env)
                if r["ready"]:break
                time.sleep(.02)
            assert r["ready"] and r["mapped_model_bytes"]==26671328 and r["workspace_reserved_bytes"]>0 and r["generation_dispatches"]==0
            raw=c.req("/altra/v1/lifecycle/status","ALTRA_HTTP_TOKEN")[1]
            assert monitor("catalog",c.port,"tiny",TINY,"owner",env)["loads"]==1
        finally:c.close()
        # Fake peers are negative parser fixtures only; genuine status above
        # and below comes from actual installed native services.
        captured=[]
        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.settimeout(5)
                data=b""
                while b"\r\n\r\n" not in data and len(data)<8192:
                    chunk=self.request.recv(4096)
                    if not chunk:break
                    data+=chunk
                captured.append(data.split(b"\r\n",1)[0])
                self.request.sendall(self.server.wire)
        def negative(body,duplicate_header=False,profile="catalog",alias="tiny",sha=TINY,role="owner",auth=env):
            with socketserver.TCPServer(("127.0.0.1",0),Handler) as f:
                extra=(b"Content-Length: "+str(len(body)).encode()+b"\r\n") if duplicate_header else b""
                f.wire=b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+b"\r\n"+extra+b"Connection: close\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n\r\n"+body
                t=threading.Thread(target=f.handle_request);t.start()
                monitor(profile,f.server_address[1],alias,sha,role,auth,False)
                t.join(5);assert not t.is_alive()
        negative(json.dumps({**raw,"injected_secret":env["ALTRA_HTTP_TOKEN"]}).encode())
        negative((json.dumps(raw)[:-1]+',"ready":true}').encode())
        negative(json.dumps({**raw,"mapped_model_bytes":1}).encode())
        negative(json.dumps(raw).encode(),True)
        negative(json.dumps({**raw,"expected_model_sha256":QWEN}).encode())
        assert all(x==b"GET /altra/v1/lifecycle/status HTTP/1.1" for x in captured)
        qenv={**os.environ,**{name:secrets.token_hex(32) for name in ("ALTRA_QUEUE_ADMIN_TOKEN","ALTRA_QUEUE_USER_A_TOKEN","ALTRA_QUEUE_USER_B_TOKEN")}}
        q=Server(["serve-local-queue",cat,"qwen",QWEN,"0","250","2","10000"],qenv)
        try:
            initial=monitor("queue",q.port,"qwen",QWEN,"admin",qenv)
            assert initial["mapped_model_bytes"]==675710816 and initial["metrics_scope"]=="admin-aggregate" and initial["accepted"]==0
            assert monitor("queue",q.port,"qwen",QWEN,"owner-a",qenv)["metrics_scope"]=="owner-only"
            assert monitor("queue",q.port,"qwen",QWEN,"owner-b",qenv)["published_output_tokens"]==0
            initial_wire=q.req("/altra/v1/queue/status","ALTRA_QUEUE_ADMIN_TOKEN")[1]
            assert initial_wire["accepted"]==0 and initial["dispatch_admission"]==initial_wire["dispatch_admission"]
            assert initial["dispatch_admission"]["dispatch_samples"]==0
            owner_wire=q.req("/altra/v1/queue/status","ALTRA_QUEUE_USER_A_TOKEN")[1]
            assert monitor("queue",q.port,"qwen",QWEN,"owner-a",qenv)["dispatch_admission"]==owner_wire["dispatch_admission"]
            # Strict nested admission contract and authority; no raw echo.
            def queue_negative(wire,role="admin"):
                negative(json.dumps(wire).encode(),profile="queue",alias="qwen",sha=QWEN,role=role,auth=qenv)
            def changed(wire,**kwargs):
                return {**wire,"dispatch_admission":{**wire["dispatch_admission"],**kwargs}}
            queue_negative({k:v for k,v in initial_wire.items() if k!="dispatch_admission"})
            queue_negative(changed(initial_wire,injected_secret=qenv["ALTRA_QUEUE_ADMIN_TOKEN"]))
            queue_negative(changed(initial_wire,gpu_placement_allowed=True))
            queue_negative(changed(initial_wire,dispatch_samples=1))
            queue_negative(changed(owner_wire,dispatch_samples=0),"owner-a")
            queue_negative(changed(owner_wire,configured_ram_cap_bytes=1),"owner-a")
            negative(json.dumps(initial_wire).replace('"dispatch_samples": 0','"dispatch_samples": 0, "dispatch_samples": 0').encode(),profile="queue",alias="qwen",sha=QWEN,role="admin",auth=qenv)

            rid="1"*64
            assert q.req("/altra/v1/queue/submit","ALTRA_QUEUE_USER_A_TOKEN",{"request_id":rid,"alias":"qwen","sha256":QWEN,"input_ids":[9707],"max_tokens":3})[0]==200
            deadline=time.monotonic()+40
            while time.monotonic()<deadline:
                code,answer=q.req("/altra/v1/queue/result","ALTRA_QUEUE_USER_A_TOKEN",{"request_id":rid})
                if code==200 and answer["state"]=="complete":break
                time.sleep(.04)
            assert answer["token_ids"]==[271,40,1079]
            a=monitor("queue",q.port,"qwen",QWEN,"owner-a",qenv)
            b=monitor("queue",q.port,"qwen",QWEN,"owner-b",qenv)
            mt=monitor("queue",q.port,"qwen",QWEN,"admin",qenv)
            assert a["published_output_tokens"]==mt["published_output_tokens"]==3 and b["published_output_tokens"]==0
            assert a["completed_jobs"]==1 and b["completed_jobs"]==0 and mt["completed_jobs"]==1
            assert a["mean_time_to_first_sample_ns"] is not None and mt["successful_output_millitokens_per_second"]>0
            assert a["generation_dispatches"]==b["generation_dispatches"]==mt["generation_dispatches"]==1
            final_wire=q.req("/altra/v1/queue/status","ALTRA_QUEUE_ADMIN_TOKEN")[1]
            assert final_wire["accepted"]==1 and mt["dispatch_admission"]==final_wire["dispatch_admission"]
            assert mt["dispatch_admission"]["dispatch_samples"]==1 and mt["dispatch_admission"]["dispatch_refusals"]==0
            assert a["dispatch_admission"]["dispatch_samples"] is None and b["dispatch_admission"]["last_required_bytes"] is None
            queue_negative(changed(final_wire,last_effective_available_bytes=0))
            queue_negative(changed(final_wire,last_required_bytes=1))
            assert len(captured)==14 and all(x==b"GET /altra/v1/queue/status HTTP/1.1" for x in captured[5:])

            monitor("queue",q.port,"qwen",QWEN,"owner",qenv,False)
            monitor("queue",q.port,"tiny",TINY,"admin",qenv,False)
        finally:q.close()
        assert before=={str(x.relative_to(cat)):hashlib.sha256(x.read_bytes()).hexdigest() for x in cat.rglob("*") if x.is_file()}
    plans=[]
    for model,sha,mode in ((tiny,TINY,"scalar"),(qwen,QWEN,"q8zen4")):
        row=obj("auto-plan",model,sha,128,8,3,2)
        assert row["read_only"] and row["backend"]=="cpu" and row["selected_mode"]==mode and row["selected_context"]==5 and row["selected_workers"]==1
        assert row["hardware_acceleration_measured"] is False and not row["configuration_mutated"] and not row["inference_started"]
        assert row["gpu_driver"] is None and row["gpu_available_bytes"] is None
        receipt=row["receipt"];assert receipt["plan"]["request"]=={"context":5,"workers":1,"mode":mode,"max_tokens":3,"prompt_tokens":2}
        assert receipt["plan"]["model_sha256"]==sha and receipt["plan"]["runtime_validated"] is False
        # Byte-exact ordinary receipt construction, independent SHA over core.
        raw=json.dumps(receipt["plan"],separators=(",",":"),ensure_ascii=False).encode()
        assert hashlib.sha256(raw).hexdigest()==receipt["plan_sha256"]
        ordinary=obj("plan-receipt",model,sha,5,1,mode,3,2)
        assert receipt["plan"]==ordinary["plan"] and receipt["plan_sha256"]==ordinary["plan_sha256"]
        plans.append({"model":sha,"mode":mode,"context":5,"workers":1,"plan_sha256":receipt["plan_sha256"],"estimated_fit":receipt["estimated_fit"],"ordinary_receipt_equal":True})
    cli("auto-plan",tiny,TINY,3,8,3,2,ok=False)
    cli("auto-plan",tiny,"0"*64,128,8,3,2,ok=False)
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"actual_tiny_catalog_unloaded_ready_read_only":True,"actual_qwen_queue_owner_metrics_and_admin":True,"unknown_sensors_null":True,"no_secret_or_raw_response_echo":True,"wrong_identity_scope_auth_refused":True,"negative_loopback_responses_refused":len(captured),"actual_read_only_get_request":True,"auto_plan":plans,"no_inference_or_configuration_mutation_from_auto_plan":True}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
