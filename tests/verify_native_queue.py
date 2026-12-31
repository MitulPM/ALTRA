#!/usr/bin/env python3
"""Actual concurrent HTTP admission, fair per-owner queue, cancellation and timeout."""
import hashlib,json,os,re,secrets,shutil,socket,subprocess,sys,tempfile,time,urllib.error,urllib.request
from pathlib import Path
import verify_catalog_lifecycle as checker
TINY_SHA,QWEN_SHA=checker.TINY_SHA,checker.QWEN_SHA
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-queue-v1.json"
SPEC=json.loads(DOC.read_bytes());checker.SPEC=SPEC
B="/altra/v1/queue/"
def audit():
    assert SPEC["info"]["version"]=="1.1.0"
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
def validate_timing(row):
    if "timing" not in row:return
    t=row["timing"]
    previous=t["enqueued_at_ns"]
    for k in ("started_at_ns","prefill_completed_at_ns","first_sample_at_ns","compute_completed_at_ns","finished_at_ns"):
        if t[k] is not None:
            assert t[k]>=previous,(k,t)
            previous=t[k]
    pairs={
        "queue_wait_ns":("enqueued_at_ns","started_at_ns"),
        "time_to_first_sample_ns":("started_at_ns","first_sample_at_ns"),
        "end_to_end_first_sample_ns":("enqueued_at_ns","first_sample_at_ns"),
        "compute_ns":("started_at_ns","compute_completed_at_ns"),
        "total_latency_ns":("enqueued_at_ns","finished_at_ns")}
    for metric,(a,b) in pairs.items():
        assert t[metric]==(None if t[a] is None or t[b] is None else t[b]-t[a]),(metric,t)
    assert row["published_output_tokens"]==len(row["token_ids"])
    if row["state"]=="complete":
        assert t["first_sample_at_ns"] is not None and t["compute_ns"]>0 and row["finish_reason"] in ("eos","length")
    if row["state"]=="expired":assert t["started_at_ns"] is None and t["first_sample_at_ns"] is None and row["finish_reason"]=="queue-expired"
    if row["state"]=="cancelled":assert not row["token_ids"] and row["finish_reason"] in ("owner-cancelled","submission-response-failed")
def validate_metrics(row):
    if "metrics" not in row:return
    s,m=row["service"],row["metrics"]
    assert s["started_at_ns"]==0<=s["loaded_at_ns"]<=s["listener_at_ns"]<=s["uptime_ns"]
    assert s["mapped_model_bytes"]==(26671328 if row["sha256"]==TINY_SHA else 675710816)
    assert s["workspace_reserved_bytes"]>0 and s["active_slots"]==int(row["active"])
    assert s["available_slots"]==(1-int(row["active"]) if s["health"]=="ready" else 0)
    assert s["admission_open"]==(s["health"]=="ready")
    assert all(s[x] is None for x in ("resident_rss_bytes","working_set_bytes","host_storage_read_bytes","cache_hits","cache_evictions","memory_pressure","battery_percent","temperature_celsius"))
    assert s["gpu_transfer_bytes"]==0 and m["active_context_position"] is None
    for name,total,count in [
        ("mean_queue_wait_ns","queue_wait_ns_sum","queue_wait_samples"),
        ("mean_terminal_latency_ns","terminal_latency_ns_sum","terminal_jobs"),
        ("mean_time_to_first_sample_ns","time_to_first_sample_ns_sum","first_sample_count")]:
        assert m[name]==(m[total]//m[count] if m[count] else None)
    for name,total in [("successful_output_millitokens_per_second",m["successful_compute_ns_sum"]),("service_output_millitokens_per_second",s["uptime_ns"])]:
        assert m[name]==(m["published_output_tokens"]*10**12//total if total else None)
    assert "request_id" not in json.dumps(m) and "token_ids" not in json.dumps(m)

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
        validate_timing(row);validate_metrics(row)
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
            ma=t.req(B+"status",role="a")[1]["metrics"];mb=t.req(B+"status",role="b")[1]["metrics"];mt=t.status()["metrics"]
            assert ma["scope"]==mb["scope"]=="owner-only" and mt["scope"]=="admin-aggregate"
            assert ma["completed_jobs"]==mb["completed_jobs"]==1 and mt["completed_jobs"]==2
            assert ma["published_output_tokens"]==mb["published_output_tokens"]==3 and mt["published_output_tokens"]==6
            assert mt["first_sample_count"]==2 and mt["successful_compute_ns_sum"]==ma["successful_compute_ns_sum"]+mb["successful_compute_ns_sum"]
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
            assert snapshot["service"]["active_slots"]==1 and snapshot["metrics"]["active_requested_prompt_tokens"]==56
            assert q.req(B+"status",role="b")[1]["metrics"]["active_requested_prompt_tokens"] is None
            assert q.submit(13,[9707],role="b")== (429,{"error":"queue_full"})
            assert q.req(B+"stop",{},role="admin")== (503,{"error":"jobs_pending"})
            assert q.cancel(10,"b")[0]==404
            assert q.cancel(10)[1]["state"]=="cancel-requested"
            cancelled=q.wait(10,"cancelled");assert cancelled["token_ids"]==[] and cancelled["dispatch_sequence"]==1
            b=q.wait(12,"complete","b");a=q.wait(11,"complete")
            assert b["dispatch_sequence"]==2 and a["dispatch_sequence"]==3
            assert b["token_ids"]==a["token_ids"]==[271,40,1079]
            assert b["timing"]["queue_wait_ns"]>0 and a["timing"]["queue_wait_ns"]>0
            assert b["timing"]["first_sample_at_ns"] is not None and a["timing"]["first_sample_at_ns"] is not None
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
        # Real same-size source replacement while idle. Health must say faulted
        # or close; never report ready after detecting invalid retained source.
        copyfile=Path(d)/"fault-tiny.gguf";shutil.copyfile(tiny,copyfile)
        checker.call(binary,"catalog-add-reference",cat,"fault-tiny",copyfile,TINY_SHA)
        f=Queue(binary,cat,"fault-tiny",TINY_SHA)
        try:
            assert f.status()["service"]["health"]=="ready"
            time.sleep(.03)
            replacement=Path(d)/"replacement.gguf";shutil.copyfile(copyfile,replacement)
            with replacement.open("r+b") as x:x.write(b"BAD!")
            os.replace(replacement,copyfile)
            code,row=f.req("/health",role="admin")
            assert code==503 and row["service"]["health"]=="faulted" and not row["service"]["admission_open"]
            assert f.child.wait(timeout=5)==2
        finally:f.close()
    return {"schema":1,"routes":routes,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"actual_tiny_owner_a":[9038,2501,263],"actual_tiny_owner_b":[526,366,2599],"actual_qwen_round_robin_output":[271,40,1079],"owner_result_isolation_and_duplicate_id_namespace":True,"active_request_and_two_queued_observed":True,"queue_full_refused_before_dispatch":True,"actual_owner_round_robin_sequence":[1,2,3],"active_cancelled_no_partial_output":True,"queued_cancelled_and_expired_no_dispatch":True,"incomplete_submit_disconnect_zero_job":True,"admin_cannot_generate_or_stop_with_jobs":True,"wire_validated_responses":t.validated+q.validated+e.validated+f.validated,"actual_monotonic_queue_and_sample_timestamps":True,"owner_scoped_noncontent_metrics":True,"actual_output_throughput_arithmetic":True,"actual_mapping_workspace_and_slots":True,"unsupported_sensors_explicit_null":True,"actual_stale_faulted_health":True,"continuous_batching":False,"serial_fallback":True}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
