#!/usr/bin/env python3
"""Real dual native resident mappings and fair exact-model queue dispatch, Linux proc maps."""
import hashlib,json,os,re,secrets,subprocess,sys,tempfile,time,urllib.error,urllib.request
from pathlib import Path
import verify_catalog_lifecycle as checker
import verify_native_queue as old
TINY_SHA,QWEN_SHA=checker.TINY_SHA,checker.QWEN_SHA
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-multi-queue-v1.json"
SPEC=json.loads(DOC.read_bytes())
B="/altra/v1/queue/"
def audit():
    declared={(m.upper(),p) for p,ops in SPEC["paths"].items() for m in ops}
    observed=set(re.findall(r'"(GET|POST) (/[a-z0-9/-]+) HTTP/1\.1"=>\.',(DOC.parent.parent/"src/http_queue.blood").read_text()))
    assert declared==observed=={("GET","/health"),("GET",B+"status"),*{("POST",B+x) for x in ("submit","result","cancel","stop")}}
    assert SPEC["info"]["version"]=="1.0.0"
    assert SPEC["components"]["schemas"]["StatusReady"]["properties"]["resident_models"]=={"const":2}
    try:import jsonschema
    except ImportError:pass
    else:
        for sc in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(sc)
    return len(declared)
class Dual(old.Queue):
    def __init__(self,binary,cat,tiny,qwen,wait=15000):
        self.keys={x:secrets.token_hex(32) for x in ("admin","a","b")};self.validated=0;self.maps=[]
        self.tiny=str(tiny);self.qwen=str(qwen)
        self.log=tempfile.TemporaryFile()
        self.child=subprocess.Popen([str(binary),"serve-local-multi-queue",str(cat),"tiny",TINY_SHA,"qwen",QWEN_SHA,"0","900","1","2",str(wait)],env={**os.environ,"ALTRA_QUEUE_ADMIN_TOKEN":self.keys["admin"],"ALTRA_QUEUE_USER_A_TOKEN":self.keys["a"],"ALTRA_QUEUE_USER_B_TOKEN":self.keys["b"]},stdout=self.log,stderr=self.log)
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        end=time.monotonic()+60
        while time.monotonic()<end:
            self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
            if m:self.port=int(m.group(1));self.url=f"http://127.0.0.1:{self.port}";break
            assert self.child.poll() is None,(self.child.returncode,self.log.read())
            time.sleep(.03)
        else:self.close();raise AssertionError("multi queue listener missing")
    def observe_maps(self):
        rows=Path(f"/proc/{self.child.pid}/maps").read_text().splitlines()
        selected=[]
        for path in (self.tiny,self.qwen):
            ranges=[line.split()[0] for line in rows if line.endswith(path)]
            assert ranges,(path,rows[-10:])
            selected.append(ranges)
        self.maps.append(selected)
    def req(self,path,body=None,role="a"):
        h={};data=None
        if role in self.keys:h["Authorization"]="Bearer "+self.keys[role]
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
        old.validate_timing(row);self.validated+=1
        if not path.endswith("/stop") and self.child.poll() is None:self.observe_maps()
        return status,row
    def submit(self,n,ids,steps=3,role="a",alias="tiny",sha=None):
        return self.req(B+"submit",{"request_id":old.oid(n),"alias":alias,"sha256":sha or (TINY_SHA if alias=="tiny" else QWEN_SHA),"input_ids":ids,"max_tokens":steps},role)
def verify(binary,tiny,qwen):
    routes=audit();checker.SPEC=SPEC
    binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    with tempfile.TemporaryDirectory(prefix="altra-multi-queue-") as d:
        cat=Path(d)/"catalog";checker.call(binary,"catalog-init",cat)
        checker.call(binary,"catalog-add-reference",cat,"tiny",tiny,TINY_SHA);checker.call(binary,"catalog-add-reference",cat,"qwen",qwen,QWEN_SHA)
        t=Dual(binary,cat,tiny,qwen)
        try:
            s=t.status();assert s["resident_models"]==2 and s["concurrent_inference"]==1 and s["mapped_model_bytes"]==tiny.stat().st_size+qwen.stat().st_size
            assert [x["queue_capacity"] for x in s["models"]]==[1,2] and s["queue_capacity_total"]==3
            assert t.submit(1,[1],role="none")[0]==401 and t.submit(1,[1],role="admin")[0]==403
            assert t.submit(1,[1],sha=QWEN_SHA)[0]==400 and t.submit(1,[32000])[0]==400
            assert t.submit(1,[1])[0]==200
            a=t.wait(1,"complete");assert a["alias"]=="tiny" and a["token_ids"]==[9038,2501,263]
            assert t.submit(2,[9707]*56,16,alias="qwen")[0]==200;t.wait(2,"active")
            assert t.submit(3,[306,1724],role="a")[0]==200
            assert t.submit(4,[1],role="b")== (429,{"error":"queue_full"})
            assert t.submit(3,[9707],role="b",alias="qwen")[0]==200
            assert t.submit(5,[9707],role="a",alias="qwen")[0]==200
            assert t.submit(6,[9707],role="b",alias="qwen")== (429,{"error":"queue_full"})
            s=t.status();assert [x["queued"] for x in s["models"]]==[1,2] and s["active"]
            assert t.cancel(2,"b")[0]==404
            assert t.cancel(2)[1]["state"]=="cancel-requested"
            c=t.wait(2,"cancelled");assert c["token_ids"]==[] and c["alias"]=="qwen"
            b=t.wait(3,"complete","b");a=t.wait(3,"complete");q=t.wait(5,"complete")
            assert b["token_ids"]==q["token_ids"]==[271,40,1079] and a["token_ids"]==[526,366,2599]
            assert [b["dispatch_sequence"],a["dispatch_sequence"],q["dispatch_sequence"]]==[3,4,5]
            assert t.result(3)[1]["alias"]=="tiny" and t.result(3,"b")[1]["alias"]=="qwen"
            assert t.status()["backpressure_refusals"]==2
            assert len(t.maps)>10 and all(m==t.maps[0] for m in t.maps)
            assert t.req(B+"stop",{},role="admin")[0]==200 and t.child.wait(timeout=5)==0
        finally:t.close()
    return {"schema":1,"routes":routes,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"actual_tiny_output":[9038,2501,263],"actual_other_tiny_output":[526,366,2599],"actual_qwen_output":[271,40,1079],"actual_dual_simultaneous_map_observations":len(t.maps),"same_ranges_throughout":True,"independent_per_model_queue_caps":[1,2],"owner_round_robin_actual_dispatch":[3,4,5],"active_qwen_cancel_no_partial":True,"owner_result_identity":True,"exact_identity_vocabulary_refusal":True,"qualified_scope":"two exact concurrently resident CPU models; serial compute; no implicit substitution","wire_validated_responses":t.validated}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
