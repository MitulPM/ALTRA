#!/usr/bin/env python3
"""Actual expiry and immutable journal collision: no partial successful result."""
import hashlib,json,os,secrets,sys,tempfile
from pathlib import Path
import verify_durable_queue as d
v=d.v
def verify(binary,tiny,qwen):
    spec=d.audit();v.SPEC=spec;v.checker.SPEC=spec
    binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    keys={x:secrets.token_hex(32) for x in ("admin","a","b")}
    with tempfile.TemporaryDirectory(prefix="altra-durable-failures-") as tmp:
        cat=Path(tmp)/"catalog";history=Path(tmp)/"history";history.mkdir(mode=0o700)
        v.checker.call(binary,"catalog-init",cat);v.checker.call(binary,"catalog-add-reference",cat,"tiny",tiny,v.TINY_SHA);v.checker.call(binary,"catalog-add-reference",cat,"qwen",qwen,v.QWEN_SHA)
        q=d.Durable(binary,cat,tiny,qwen,history,keys,wait=100)
        try:
            assert q.submit(30,[9707]*56,16,alias="qwen")[0]==200;q.wait(30,"active")
            assert q.submit(31,[1],role="b")[0]==200
            expired=q.wait(31,"expired","b");assert expired["dispatch_sequence"]==0 and expired["token_ids"]==[]
            q.cancel(30);q.wait(30,"cancelled");assert not list(history.glob("*.altra-session"))
            assert q.submit(32,[9707]*56,3,alias="qwen")[0]==200;q.wait(32,"active")
            owner_hash=hashlib.sha256(keys["a"].encode()).hexdigest()
            filename=hashlib.sha256(f"ALTRA-QUEUE-RECORD-1:{owner_hash}:{v.old.oid(32)}".encode()).hexdigest()+".altra-session"
            collision=history/filename;marker=b"externally-created-disposable-collision\n"
            with collision.open("xb") as f:f.write(marker)
            collision.chmod(0o600)
            failed=q.wait(32,"failed");assert failed["finish_reason"]=="journal-commit-failed" and failed["token_ids"]==[]
            assert collision.read_bytes()==marker and len(list(history.glob("*.altra-session")))==1
            assert q.req(v.B+"stop",{},role="admin")[0]==200;q.finish(0)
        finally:q.close()
        r=d.Durable(binary,cat,tiny,qwen,history,keys)
        try:
            assert r.result(30)[0]==404 and r.result(31,"b")[0]==404 and r.result(32)[0]==404
            assert r.submit(32,[9707],alias="qwen")[0]==400 and r.status()["dispatches"]==0
            assert collision.read_bytes()==marker
            assert r.req(v.B+"stop",{},role="admin")[0]==200;r.finish(0)
        finally:r.close()
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"actual_other_model_queued_expiry_no_dispatch":True,"actual_cancelled_and_expired_no_history":True,"actual_complete_compute_atomic_collision_failed_no_published_ids":True,"existing_record_never_overwritten":True,"corrupt_record_recovery_refused_and_no_redispatch":True,"wire_validated_responses":q.validated+r.validated}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
