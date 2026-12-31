#!/usr/bin/env python3
"""Real dual queue durable complete-only owner recovery, drain and native signals."""
import hashlib,json,os,re,secrets,signal,stat,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
import verify_multi_queue as v
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-durable-queue-v1.json"
def audit():
    spec=json.loads(DOC.read_bytes())
    assert spec["info"]["version"]=="1.0.0"
    actual=set(re.findall(r'"(GET|POST) (/[a-z0-9/-]+) HTTP/1\.1"=>\.',(DOC.parent.parent/"src/http_queue.blood").read_text()))
    declared={(m.upper(),p) for p,ops in spec["paths"].items() for m in ops}
    assert actual==declared and len(actual)==6
    try:import jsonschema
    except ImportError:pass
    else:
        for sc in spec["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(sc)
    return spec
class Durable(v.Dual):
    def __init__(self,binary,cat,tiny,qwen,history,keys,wait=15000):
        self.keys=keys;self.validated=0;self.maps=[];self.tiny=str(tiny);self.qwen=str(qwen)
        self.log=tempfile.TemporaryFile()
        self.child=subprocess.Popen([str(binary),"serve-local-durable-queue",str(cat),"tiny",v.TINY_SHA,"qwen",v.QWEN_SHA,"0","900","1","2",str(wait),str(history)],env={**os.environ,"ALTRA_QUEUE_ADMIN_TOKEN":keys["admin"],"ALTRA_QUEUE_USER_A_TOKEN":keys["a"],"ALTRA_QUEUE_USER_B_TOKEN":keys["b"]},stdout=self.log,stderr=self.log)
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        end=time.monotonic()+60
        while time.monotonic()<end:
            self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
            if m:self.port=int(m.group(1));self.url=f"http://127.0.0.1:{self.port}";break
            assert self.child.poll() is None,(self.child.returncode,self.log.read())
            time.sleep(.03)
        else:self.close();raise AssertionError("durable queue listener missing")
    def finish(self,code):
        assert self.child.wait(timeout=45)==code
        self.log.seek(0);log=self.log.read()
        assert b"shutdown=drained" in log and all(k.encode() not in log for k in self.keys.values()),log
def verify(binary,tiny,qwen):
    spec=audit();v.SPEC=spec;v.checker.SPEC=spec
    binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    keys={x:secrets.token_hex(32) for x in ("admin","a","b")}
    with tempfile.TemporaryDirectory(prefix="altra-durable-") as d:
        cat=Path(d)/"catalog";history=Path(d)/"history";history.mkdir(mode=0o700)
        v.checker.call(binary,"catalog-init",cat)
        v.checker.call(binary,"catalog-add-reference",cat,"tiny",tiny,v.TINY_SHA);v.checker.call(binary,"catalog-add-reference",cat,"qwen",qwen,v.QWEN_SHA)
        # Complete+queued history survives authorized drain; private result owner.
        q=Durable(binary,cat,tiny,qwen,history,keys)
        try:
            assert q.submit(10,[9707]*56,3,alias="qwen")[0]==200;q.wait(10,"active")
            assert q.submit(11,[1],role="b")[0]==200
            assert q.req(v.B+"stop",{},role="a")[0]==403
            assert q.req(v.B+"stop",{},role="admin")[1]["status"]=="stopping"
            assert q.submit(12,[1],role="b")[0]==503
            q.finish(0)
        finally:q.close()
        files=list(history.glob("*.altra-session"));assert len(files)==2
        assert all(stat.S_IMODE(p.stat().st_mode)==0o600 for p in files)
        before={p.name:p.read_bytes() for p in files}
        assert all(all(k.encode() not in raw for k in keys.values()) for raw in before.values())
        r=Durable(binary,cat,tiny,qwen,history,keys)
        try:
            a=r.result(10)[1];b=r.result(11,"b")[1]
            assert a["state"]==b["state"]=="complete" and a["alias"]=="qwen" and b["alias"]=="tiny" and b["token_ids"]==[9038,2501,263]
            assert r.result(10,"b")[0]==404 and r.result(11,"a")[0]==404 and r.result(10,"admin")[0]==403
            assert r.submit(10,[9707],alias="qwen")[0]==400 and r.status()["dispatches"]==0
            assert {p.name:p.read_bytes() for p in files}==before
            # Cancelled in-flight history is not written. Then real SIGTERM
            # while active with queued independent model preserves only completed.
            assert r.submit(20,[9707]*56,16,alias="qwen")[0]==200;r.wait(20,"active")
            assert r.cancel(20)[1]["state"]=="cancel-requested";r.wait(20,"cancelled")
            assert len(list(history.glob("*.altra-session")))==2
            assert r.submit(21,[9707]*56,3,alias="qwen")[0]==200;r.wait(21,"active")
            assert r.submit(22,[306,1724],role="b")[0]==200
            os.kill(r.child.pid,signal.SIGTERM);r.finish(143)
        finally:r.close()
        assert len(list(history.glob("*.altra-session")))==4
        newer=Durable(binary,cat,tiny,qwen,history,keys)
        try:
            assert newer.result(20)[0]==404 and newer.result(12,"b")[0]==404
            assert newer.result(21)[1]["token_ids"]==a["token_ids"]
            assert newer.result(22,"b")[1]["token_ids"]==[526,366,2599]
            assert newer.status()["dispatches"]==0
            # Real same owner ID with another key cannot access old receipts.
            os.kill(newer.child.pid,signal.SIGINT);newer.finish(130)
        finally:newer.close()
        rotated=Durable(binary,cat,tiny,qwen,history,{**keys,"a":secrets.token_hex(32)})
        try:
            assert rotated.result(10)[0]==404 and rotated.result(21)[0]==404
            assert rotated.result(11,"b")[1]["token_ids"]==[9038,2501,263]
            assert rotated.req(v.B+"stop",{},role="admin")[0]==200;rotated.finish(0)
        finally:rotated.close()
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"routes":6,"actual_authorized_drain":True,"actual_sigterm_exit":143,"actual_sigint_exit":130,"actual_owner_recovered_records":4,"actual_qwen_completed_ids":a["token_ids"],"actual_tiny_recovered_ids":b["token_ids"],"no_cancelled_or_post_drain_refused_persistence":True,"rotated_bearer_refused_old_owner":True,"exact_duplicate_refused_no_dispatch":True,"private_mode_0600_no_raw_bearer":True,"wire_validated_responses":sum(x.validated for x in (q,r,newer,rotated))}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
