#!/usr/bin/env python3
"""Actual concurrent HTTP admission, fair per-owner queue, cancellation and timeout."""
import hashlib,json,os,re,secrets,socket,subprocess,sys,tempfile,time,urllib.error,urllib.request
from pathlib import Path
import verify_catalog_lifecycle as checker
TINY_SHA,QWEN_SHA=checker.TINY_SHA,checker.QWEN_SHA
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-queue-v1.json"
SPEC=json.loads(DOC.read_bytes());checker.SPEC=SPEC
B="/altra/v1/queue/"
def audit():
    declared={(m.upper(),p) for p,ops in SPEC["paths"].items() for m in ops}
    source=set(re.findall(r'"(GET|POST) (/[a-z0-9/-]+) HTTP/1\.1"=>\.',(DOC.parent.parent/"src/http_queue.blood").read_text()))
    assert declared==source=={("GET","/health"),("GET",B+"status"),*{("POST",B+x) for x in ("submit","result","cancel","stop")}}
    assert SPEC["paths"][B+"submit"]["post"]["security"]==[{"ownerABearer":[]},{"ownerBBearer":[]}]
    try:import jsonschema
    except ImportError:pass
    else:
        for s in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(s)
    return len(declared)
def oid(n):return f"{n:064x}"
class Queue:
    def __init__(self,binary,cat,alias,sha,wait=15000):
        self.alias=alias;self.sha=sha;self.keys={x:secrets.token_hex(32) for x in ("admin","a","b")};self.validated=0
        self.log=tempfile.TemporaryFile()
        self.child=subprocess.Popen([str(binary),"serve-local-queue",str(cat),alias,sha,"0","900","2",str(wait)],env={**os.environ,"ALTRA_QUEUE_ADMIN_TOKEN":self.keys["admin"],"ALTRA_QUEUE_USER_A_TOKEN":self.keys["a"],"ALTRA_QUEUE_USER_B_TOKEN":self.keys["b"]},stdout=self.log,stderr=self.log)
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        end=time.monotonic()+30
        while time.monotonic()<end:
            self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
            if m:self.port=int(m.group(1));self.url=f"http://127.0.0.1:{self.port}";break
            assert self.child.poll() is None, self.child.returncode
            time.sleep(.02)
        else:self.close();raise AssertionError("queue listener missing")
    def close(self):
        if self.child.poll() is None:self.child.terminate()
        try:self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
        self.log.seek(0);log=self.log.read();assert all(k.encode() not in log for k in self.keys.values());self.log.close()
    def req(self,path,body=None,role="a"):
        h={}
        if role in self.keys:h["Authorization"]="Bearer "+self.keys[role]
        data=None
        if body is not None:data=json.dumps(body,separators=(",",":")).encode();h["Content-Type"]="application/json"
        method="POST" if data is not None else "GET"
        request=urllib.request.Request(self.url+path,data=data,headers=h,method=method)
        try:
            with self.op.open(request,timeout=40) as r:status,row,headers=r.status,json.load(r),r.headers
        except urllib.error.HTTPError as e:status,row,headers=e.code,json.load(e),e.headers
        assert headers.get("Access-Control-Allow-Origin") is None and headers["Cache-Control"]=="no-store"
        assert all(k not in json.dumps(row)+str(headers) for k in self.keys.values())
        schema=SPEC["paths"][path][method.lower()]["responses"][str(status)]["content"]["application/json"]["schema"]
        assert checker.valid(row,schema),(path,status,row)
        self.validated+=1
        return status,row
    def submit(self,n,ids,steps=3,role="a"):
        return self.req(B+"submit",{"request_id":oid(n),"alias":self.alias,"sha256":self.sha,"input_ids":ids,"max_tokens":steps},role)
    def result(self,n,role="a"):return self.req(B+"result",{"request_id":oid(n)},role)
    def cancel(self,n,role="a"):return self.req(B+"cancel",{"request_id":oid(n)},role)
    def status(self):return self.req(B+"status",role="admin")[1]
    def wait(self,n,wanted,role="a"):
        end=time.monotonic()+40
        while time.monotonic()<end:
            status,r=self.result(n,role)
            if status==200 and r["state"]==wanted:return r
            if status==429:time.sleep(.1)
            else:time.sleep(.04)
        raise AssertionError((n,wanted,status,r))
def verify(binary,tiny,qwen):
    routes=audit();binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    with tempfile.TemporaryDirectory(prefix="altra-real-queue-") as d:
        cat=Path(d)/"catalog";checker.call(binary,"catalog-init",cat)
        checker.call(binary,"catalog-add-reference",cat,"tiny",tiny,TINY_SHA)
        checker.call(binary,"catalog-add-reference",cat,"qwen",qwen,QWEN_SHA)
        # Tiny ordinary exact and per-owner result namespace.
        t=Queue(binary,cat,"tiny",TINY_SHA)
        try:
            assert t.submit(1,[1],role="none")[0]==401
            assert t.submit(1,[1],role="admin")[0]==403
            assert t.submit(1,[32000])[0]==400
            # Incomplete body disconnect must never create a job.
            c=socket.create_connection(("127.0.0.1",t.port),timeout=5)
            payload=f"POST {B}submit HTTP/1.1\r\nHost: 127.0.0.1:{t.port}\r\nAuthorization: Bearer {t.keys['a']}\r\nContent-Type: application/json\r\nContent-Length: 200\r\n\r\n{{".encode()
            c.sendall(payload);c.close()
            assert t.status()["accepted"]==0
            assert t.submit(2,[1])[1]["state"]=="queued"
            a=t.wait(2,"complete");assert a["token_ids"]==[9038,2501,263]
            assert t.result(2,"b")[0]==404 and t.result(2,"admin")[0]==403
            assert t.submit(2,[306,1724],role="b")[0]==200
            b=t.wait(2,"complete","b");assert b["token_ids"]==[526,366,2599] and b["dispatch_sequence"]!=a["dispatch_sequence"]
            assert t.result(2)[1]["token_ids"]==a["token_ids"]
            assert t.req(B+"stop",{},role="admin")[0]==200 and t.child.wait(timeout=5)==0
        finally:t.close()
        # Actual long Qwen request gives two independent clients time to queue.
        q=Queue(binary,cat,"qwen",QWEN_SHA)
        try:
            assert q.submit(10,[9707]*56,16)[1]["state"]=="queued"
            q.wait(10,"active")
            assert q.submit(11,[9707],role="a")[1]["state"]=="queued"
            assert q.submit(12,[9707],role="b")[1]["state"]=="queued"
            snapshot=q.status();assert snapshot["active"] and snapshot["queued"]==2 and snapshot["dispatches"]==1
            assert q.submit(13,[9707],role="b")== (429,{"error":"queue_full"})
            assert q.req(B+"stop",{},role="admin")== (503,{"error":"jobs_pending"})
            assert q.cancel(10,"b")[0]==404
            assert q.cancel(10)[1]["state"]=="cancel-requested"
            cancelled=q.wait(10,"cancelled");assert cancelled["token_ids"]==[] and cancelled["dispatch_sequence"]==1
            b=q.wait(12,"complete","b");a=q.wait(11,"complete")
            assert b["dispatch_sequence"]==2 and a["dispatch_sequence"]==3
            assert b["token_ids"]==a["token_ids"]==[271,40,1079]
            # Queue cancel prevents actual dispatch while active inference is retained.
            assert q.submit(20,[9707]*56,16)[0]==200;q.wait(20,"active")
            assert q.submit(21,[9707],role="b")[0]==200
            assert q.cancel(21,"b")[1]["state"]=="cancelled"
            assert q.result(21,"b")[1]["dispatch_sequence"]==0
            q.cancel(20);q.wait(20,"cancelled")
            assert q.status()["backpressure_refusals"]==1
            assert q.req(B+"stop",{},role="admin")[0]==200 and q.child.wait(timeout=5)==0
        finally:q.close()
        # A waiting request expires before native dispatch, while active job
        # retains its mapping. Explicit cancellation terminates at a token boundary.
        e=Queue(binary,cat,"qwen",QWEN_SHA,wait=100)
        try:
            assert e.submit(30,[9707]*56,16)[0]==200;e.wait(30,"active")
            assert e.submit(31,[9707],role="b")[0]==200
            expired=e.wait(31,"expired","b")
            assert expired["dispatch_sequence"]==0 and expired["token_ids"]==[]
            assert e.status()["dispatches"]==1
            e.cancel(30);e.wait(30,"cancelled")
            assert e.req(B+"stop",{},role="admin")[0]==200 and e.child.wait(timeout=5)==0
        finally:e.close()
    return {"schema":1,"routes":routes,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"actual_tiny_owner_a":[9038,2501,263],"actual_tiny_owner_b":[526,366,2599],"actual_qwen_round_robin_output":[271,40,1079],"owner_result_isolation_and_duplicate_id_namespace":True,"active_request_and_two_queued_observed":True,"queue_full_refused_before_dispatch":True,"actual_owner_round_robin_sequence":[1,2,3],"active_cancelled_no_partial_output":True,"queued_cancelled_and_expired_no_dispatch":True,"incomplete_submit_disconnect_zero_job":True,"admin_cannot_generate_or_stop_with_jobs":True,"wire_validated_responses":t.validated+q.validated+e.validated,"continuous_batching":False,"serial_fallback":True}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
