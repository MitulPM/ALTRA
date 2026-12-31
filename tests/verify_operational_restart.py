#!/usr/bin/env python3
"""Real native operational CLI against two disposable exact catalog processes."""
import argparse, hashlib, json, os, re, secrets, subprocess, tempfile, time
from pathlib import Path
from verify_catalog_lifecycle import TINY_SHA, Service

def verify(binary, tiny):
    binary = Path(binary).resolve()
    tiny = Path(tiny).resolve()
    def sha(p):
        with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
    assert sha(tiny)==TINY_SHA
    with tempfile.TemporaryDirectory(prefix="altra-ops-") as d:
        root=Path(d);cat=root/"catalog"
        def raw(*args,secret=None,ok=True):
            env=dict(os.environ)
            if secret is not None: env["ALTRA_HTTP_TOKEN"]=secret
            p=subprocess.run([str(binary),*map(str,args)],capture_output=True,env=env,timeout=20)
            assert (p.returncode==0)==ok,(args[0],p.returncode,p.stderr[:500])
            if not ok: assert not p.stdout
            if secret: assert secret.encode() not in p.stdout+p.stderr
            return json.loads(p.stdout) if ok else None
        raw("catalog-init",cat)
        raw("catalog-add-reference",cat,"tiny",tiny,TINY_SHA)
        before={p.relative_to(cat).as_posix():sha(p) for p in cat.rglob("*") if p.is_file()}
        def ready(s):
            return s.ready()[0]
        def op(s,command,*args,ok=True,key=None):
            return raw(command,s.base.rsplit(":",1)[1],*args,secret=s.key if key is None else key,ok=ok)
        def wait_state(s,name):
            end=time.monotonic()+10
            while time.monotonic()<end:
                row=op(s,"ps")
                if row["status"]==name:return row
                time.sleep(.03)
            raise AssertionError(name)
        s=Service(binary,cat,"tiny",60000,"startup")
        try:
            original=ready(s)
            assert original["idle_ttl_ms"]==60000
            n,result=s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3})
            assert n==200 and result["token_ids"]==[9038,2501,263]
            plan=op(s,"restart-plan",1500)
            assert plan=={"schema":1,"read_only":True,"current_state":"ready","catalog_alias":"tiny","expected_model_sha256":TINY_SHA,"current_idle_ttl_ms":60000,"requested_idle_ttl_ms":1500,"restart_required":True,"action":"drain-wait-stop-restart","force_cancel":False,"configuration_mutated":False}
            assert not op(s,"restart-plan",60000)["restart_required"]
            op(s,"restart-plan",99,ok=False)
            op(s,"restart-plan",1500,key="0"*64,ok=False)
            assert op(s,"ps")["idle_ttl_ms"]==60000
            op(s,"stop",ok=False)
            assert s.child.poll() is None and op(s,"ps")["ready"]
            paused=op(s,"pause");assert paused["status"]=="paused" and paused["mapped_model_bytes"]==tiny.stat().st_size
            assert op(s,"ps")["status"]=="paused"
            assert s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":1})[0]==503
            assert op(s,"cache-clear")["cleared_bytes"]==0
            assert op(s,"resume")["ready"]
            assert op(s,"unload")["status"]=="unloading"
            assert wait_state(s,"unloaded")["mapped_model_bytes"]==0
            assert op(s,"pause")["status"]=="paused-unloaded"
            assert op(s,"ps")["status"]=="paused-unloaded"
            assert op(s,"resume")["status"]=="loading"
            ready(s)
            assert op(s,"drain")["status"] in ("draining","drained")
            assert wait_state(s,"drained")["mapped_model_bytes"]==0
            op(s,"load",ok=False)
            assert op(s,"stop")["status"]=="stopping"
            assert s.child.wait(timeout=10)==0
        finally:s.close()
        # Restart is an explicit process launch. Bind unchanged trusted model
        # digest via the CLI, not uncontrolled catalog fallback or a rebuild.
        s=Service(binary,cat,"tiny",1500,"startup",expected_sha=TINY_SHA)
        try:
            assert ready(s)["idle_ttl_ms"]==1500
            n,row=s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3})
            assert n==200 and row["token_ids"]==result["token_ids"]
            end=time.monotonic()+6
            while time.monotonic()<end:
                row=s.status()
                if row["status"]=="unloaded":break
                time.sleep(.06)
            assert row["status"]=="unloaded" and row["last_transition"]=="idle-ttl"
            assert row["mapped_model_bytes"]==0
            assert op(s,"drain")["status"]=="drained"
            assert op(s,"stop")["status"]=="stopping"
            assert s.child.wait(timeout=10)==0
        finally:s.close()
        assert sha(tiny)==TINY_SHA
        assert {p.relative_to(cat).as_posix():sha(p) for p in cat.rglob("*") if p.is_file()}==before
        return {"schema":1,"status":"pass","binary_sha256":sha(binary),"model_sha256":TINY_SHA,"read_only_restart_plan":True,"direct_native_operations":8,"unapproved_stop_refused":True,"pause_releases_no_mapping":True,"explicit_drain_stop_restart":True,"previous_ttl_ms":60000,"new_ttl_ms":1500,"exact_output_after_restart":result["token_ids"],"idle_mapping_released":True,"catalog_unchanged":True}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary");p.add_argument("tiny")
    a=p.parse_args();print(json.dumps(verify(a.binary,a.tiny),sort_keys=True))
