#!/usr/bin/env python3
"""Live current RAM and placement-aware dispatch, explicit cap and owner isolation."""
import argparse,hashlib,http.client,json,os,re,secrets,select,subprocess,tempfile,time
from pathlib import Path
import jsonschema
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
B="/altra/v1/queue/";HEAD=256*1024*1024;LANE=32*1024*1024
ROOT=Path(__file__).resolve().parents[1]
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,tiny,qwen):
    assert digest(tiny)==TINY and digest(qwen)==QWEN
    def cli(*a):
        r=subprocess.run([str(binary),*map(str,a)],capture_output=True,timeout=90)
        assert r.returncode==0,(a,r.returncode,r.stderr[-1000:]);return r.stdout
    long=[1,9038,2501]*21+[263]
    long_ids=list(map(int,cli("run-ids",tiny,16,*long).split()))
    expected=list(map(int,cli("generate","--model",qwen,"--sha256",QWEN,"--max-tokens",1,"--ids",9707).split()));assert expected==[271]
    with tempfile.TemporaryDirectory(prefix="altra-live-admission-") as d:
        cat=Path(d)/"catalog";cli("catalog-init",cat);cli("catalog-add-reference",cat,"tiny",tiny,TINY);cli("catalog-add-reference",cat,"qwen",qwen,QWEN)
        class Queue:
            def __init__(self,mode,cap=None):
                self.keys={k:secrets.token_hex(32) for k in ("admin","a","b")}
                env={**os.environ,"ALTRA_QUEUE_ADMIN_TOKEN":self.keys["admin"],"ALTRA_QUEUE_USER_A_TOKEN":self.keys["a"],"ALTRA_QUEUE_USER_B_TOKEN":self.keys["b"]};env.pop("ALTRA_QUEUE_DISPATCH_RAM_LIMIT",None)
                if cap is not None:env["ALTRA_QUEUE_DISPATCH_RAM_LIMIT"]=str(cap)
                if mode=="dynamic":
                    args=["serve-local-queue-tiny-batch",cat,"tiny",TINY,0,800,8,15000];name="openapi-tiny-batch-queue-v1.json"
                else:
                    args=["serve-local-multi-queue",cat,"tiny",TINY,"qwen",QWEN,0,800,8,8,15000];name="openapi-multi-queue-v1.json"
                self.spec=json.loads((ROOT/"docs"/name).read_text());self.cnt=0;self.mode=mode
                for sc in self.spec["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(sc)
                self.p=subprocess.Popen([str(binary),*map(str,args)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                assert select.select([self.p.stderr],[],[],90)[0]
                line=self.p.stderr.readline().decode();m=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert m,(line,self.p.poll());self.port=int(m[1])
            def req(self,path,body=None,role="a",status=200):
                h={"Authorization":"Bearer "+self.keys[role],"Content-Type":"application/json"}
                method="GET" if body is None else "POST";c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=90)
                try:
                    c.request(method,B+path,None if body is None else json.dumps(body),h);r=c.getresponse();raw=r.read()
                    assert r.status==status,(r.status,status,raw);obj=json.loads(raw)
                    sc=self.spec["paths"][B+path][method.lower()]["responses"][str(status)]["content"]["application/json"]["schema"]
                    jsonschema.Draft202012Validator(sc,resolver=jsonschema.RefResolver.from_schema(self.spec)).validate(obj);self.cnt+=1
                    assert all(key.encode() not in raw for key in self.keys.values());return obj
                finally:c.close()
            def status(self,role="admin"):return self.req("status",role=role)
            def submit(self,n,ids,steps,role="a",alias="tiny",status=200):
                return self.req("submit",dict(request_id=f"{n:064x}",alias=alias,sha256=TINY if alias=="tiny" else QWEN,input_ids=ids,max_tokens=steps),role,status)
            def result(self,n,role="a"):
                return self.req("result",dict(request_id=f"{n:064x}"),role)
            def wait(self,n,role,wanted):
                until=time.monotonic()+60
                while time.monotonic()<until:
                    r=self.result(n,role)
                    if r["state"]==wanted:return r
                    assert r["state"] in ("queued","active","cancel-requested"),r
                    time.sleep(.02)
                raise AssertionError("queue deadline")
            def close(self):
                if self.p.poll() is None:self.p.terminate()
                try:o,e=self.p.communicate(timeout=15)
                except subprocess.TimeoutExpired:self.p.kill();o,e=self.p.communicate()
                assert all(k.encode() not in e for k in self.keys.values())
        cap=tiny.stat().st_size+HEAD+LANE+80*16
        t=Queue("dynamic",cap)
        try:
            status=t.status()["dispatch_admission"];assert status["configured_ram_cap_bytes"]==cap and status["dispatch_samples"]==0 and not status["gpu_placement_allowed"] and status["shared_igpu_reserve_bytes"] is None
            assert t.submit(1,long,16)["state"]=="queued";t.wait(1,"a","active")
            for n in (2,3,4):assert t.submit(n,[1],1)["state"]=="queued"
            assert t.submit(5,[1],1,status=429)["error"]=="owner_request_budget"
            own=t.status("a")["dispatch_admission"];assert own["outstanding_requests"]==4 and own["owner_outstanding_request_limit"]==4 and own["last_observed_available_bytes"] is None and own["dispatch_samples"] is None
            assert t.status("b")["dispatch_admission"]["outstanding_requests"]==0
            assert t.submit(6,[1],1,role="b")["state"]=="queued"
            denied=t.wait(6,"b","failed");assert denied["finish_reason"]=="memory-admission" and not denied["token_ids"] and denied["timing"]["first_sample_at_ns"] is None
            actual=t.status()["dispatch_admission"]
            assert actual["last_effective_available_bytes"]==cap and actual["last_observed_available_bytes"]>=cap and actual["last_required_bytes"]==cap+LANE+2*16 and actual["dispatch_refusals"]==1
            assert t.wait(1,"a","complete")["token_ids"]==long_ids
            for n in (2,3,4):assert t.wait(n,"a","complete")["token_ids"]==[9038]
            assert t.status()["dispatch_admission"]["outstanding_requests"]==0
            assert t.req("stop",{},role="admin")["status"]=="stopping"
            dynamic=dict(cap=cap,second_lane_required=actual["last_required_bytes"],observed=actual["last_observed_available_bytes"],other_lane_completed=True,owner_budget_refused=True,validated=t.cnt)
        finally:t.close()
        # Two actual resident models: observe exact provisioned slot workspace
        # first. Tiny reserves 32 MiB conservatively; Qwen's measured fit can
        # be smaller. Construct a cap admitting only the smaller slot.
        t=Queue("multi")
        try:
            s=t.status();assert s["resident_models"]==2
            slots=s["models"];assert len(slots)==2
            tiny_ws=slots[0]["workspace_reserved_bytes"];qwen_ws=slots[1]["workspace_reserved_bytes"]
            assert tiny_ws>qwen_ws+80*16
            mapped=s["mapped_model_bytes"];assert mapped==tiny.stat().st_size+qwen.stat().st_size
            assert t.req("stop",{},role="admin")["status"]=="stopping"
        finally:t.close()
        cap2=mapped+HEAD+qwen_ws+80*16
        t=Queue("multi",cap2)
        try:
            s=t.status();assert s["resident_models"]==2
            assert [x["workspace_reserved_bytes"] for x in s["models"]]==[tiny_ws,qwen_ws]
            assert t.submit(10,[9707],1,alias="qwen")["state"]=="queued";assert t.wait(10,"a","complete")["token_ids"]==expected
            assert t.submit(11,[1],1,alias="tiny",role="b")["state"]=="queued"
            deny=t.wait(11,"b","failed");assert deny["finish_reason"]=="memory-admission" and not deny["token_ids"]
            ad=t.status()["dispatch_admission"];assert ad["last_required_bytes"]==mapped+HEAD+tiny_ws+2*16>cap2 and ad["last_effective_available_bytes"]==cap2 and ad["dispatch_refusals"]==1 and ad["dispatch_samples"]==2
            assert t.req("stop",{},role="admin")["status"]=="stopping"
            dual=dict(cap=cap2,tiny_required=ad["last_required_bytes"],tiny_workspace=tiny_ws,qwen_workspace=qwen_ws,qwen_tokens=expected,actual_observed=ad["last_observed_available_bytes"],validated=t.cnt)
        finally:t.close()
        t=Queue("multi")
        try:
            assert t.submit(12,[1],1,alias="tiny")["state"]=="queued"
            recovered=t.wait(12,"a","complete");assert recovered["token_ids"]==[9038]
            ad=t.status()["dispatch_admission"];assert ad["dispatch_refusals"]==0 and ad["configured_ram_cap_bytes"] is None and ad["last_effective_available_bytes"]>=ad["last_required_bytes"]
            assert t.req("stop",{},role="admin")["status"]=="stopping"
            recovery=dict(tiny_tokens=[9038],required=ad["last_required_bytes"],observed=ad["last_observed_available_bytes"],validated=t.cnt)
        finally:t.close()
    return dict(schema=1,binary_sha256=digest(binary),tiny_sha256=TINY,qwen_sha256=QWEN,dynamic=dynamic,dual=dual,recovery=recovery,physical_gpu_or_igpu_admission=False,network_fallback=False,source_unchanged=digest(tiny)==TINY and digest(qwen)==QWEN)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("altra","tiny","qwen","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=verify(a.altra.resolve(),a.tiny.resolve(),a.qwen.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
