#!/usr/bin/env python3
"""Actual native owner drain, clean stop, exact restart and stale recovery."""
import argparse,hashlib,http.client,json,os,re,secrets,shutil,subprocess,tempfile,threading,time,urllib.error,urllib.request
from pathlib import Path
from verify_catalog_lifecycle import validate_wire,audit_schema
TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN_SHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
def call(binary,*args):
    p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=90)
    assert p.returncode==0,(p.returncode,p.stderr[:2000]);return p.stdout
def fingerprint(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}
class Service:
    def __init__(self,binary,catalog,alias,sha,mode="startup"):
        self.key=secrets.token_hex(32);self.log=tempfile.TemporaryFile()
        self.child=subprocess.Popen([str(binary),"serve-local-catalog",str(catalog),alias,"0","250","10000",mode,sha],
              env={**os.environ,"ALTRA_HTTP_TOKEN":self.key},stdout=self.log,stderr=self.log)
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
            if m:self.url=f"http://127.0.0.1:{int(m.group(1))}";break
            assert self.child.poll() is None
            time.sleep(.01)
        else:self.close();raise AssertionError("listener did not open")
    def close(self):
        if self.child.poll() is None:self.child.terminate()
        try:self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
        self.log.close()
    def req(self,path,payload=None,auth=True):
        headers={}
        if auth:headers["Authorization"]="Bearer "+self.key
        data=None
        if payload is not None:data=json.dumps(payload,separators=(",",":")).encode();headers["Content-Type"]="application/json"
        req=urllib.request.Request(self.url+path,data=data,headers=headers)
        try:
            with self.op.open(req,timeout=40) as r:code,row=r.status,json.load(r)
        except urllib.error.HTTPError as e:code,row=e.code,json.load(e)
        validate_wire(path,"POST" if payload is not None else "GET",code,row)
        return code,row
    def status(self):
        n,r=self.req("/altra/v1/lifecycle/status");assert n==200 or (n==503 and r["status"]=="unloading"),(n,r)
        return r
    def wait_state(self,state):
        deadline=time.monotonic()+40
        while time.monotonic()<deadline:
            row=self.status()
            if row["status"]==state:return row
            time.sleep(.015)
        raise AssertionError(("state deadline",state,row))
    def mapped(self,path):
        return str(path) in Path(f"/proc/{self.child.pid}/maps").read_text()
    def stop(self):
        n,r=self.req("/altra/v1/lifecycle/stop",{})
        assert n==200 and r["status"]=="stopping" and r["drain_latched"] and not r["admission_open"],(n,r)
        assert self.child.wait(timeout=5)==0
        self.log.seek(0);log=self.log.read()
        assert b"status=stopped reason=owner-stop" in log and self.key.encode() not in log
        try:self.req("/health")
        except (urllib.error.URLError,ConnectionResetError,ConnectionRefusedError):pass
        else:raise AssertionError("listener stayed open")
        return r
def verify(binary,tiny,qwen):
    declared=audit_schema()
    binary=Path(binary).resolve(strict=True);tiny=Path(tiny).resolve(strict=True);qwen=Path(qwen).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="altra-catalog-drain-") as d:
        root=Path(d);cat=root/"catalog";call(binary,"catalog-init",cat)
        disposable=root/"tiny.gguf";shutil.copyfile(tiny,disposable)
        call(binary,"catalog-add-reference",cat,"tiny",disposable,TINY_SHA)
        call(binary,"catalog-add-reference",cat,"qwen",qwen,QWEN_SHA)
        catalog_before=fingerprint(cat)
        s=Service(binary,cat,"tiny",TINY_SHA)
        try:
            ready=s.wait_state("ready");assert ready["admission_open"] and s.mapped(disposable)
            assert s.req("/altra/v1/lifecycle/stop",{})[0]==503
            assert s.status()["ready"] and s.mapped(disposable)
            assert s.req("/altra/v1/lifecycle/drain",{},auth=False)[0]==401
            assert s.req("/altra/v1/lifecycle/drain",{"force":True})[0]==400
            n,answer=s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3})
            assert n==200 and answer["token_ids"]==[9038,2501,263]
            assert s.status()["generation_dispatches"]==1
            n,ack=s.req("/altra/v1/lifecycle/drain",{})
            assert n==200 and ack["status"]=="draining" and ack["mapped_model_bytes"] is None and ack["drain_latched"]
            drained=s.wait_state("drained")
            assert drained["release_count"]==1 and drained["mapped_model_bytes"]==0 and drained["workspace_reserved_bytes"]==0
            assert not s.mapped(disposable) and drained["generation_dispatches"]==1
            for path,body in [("/altra/v1/generate",{"input_ids":[1],"max_tokens":3}),("/altra/v1/lifecycle/load",{})]*3:
                n,row=s.req(path,body);assert n==503 and row["status"]=="drained" and row["generation_dispatches"]==1
            assert s.req("/altra/v1/lifecycle/drain",{})[0]==200
            stopped=s.stop();assert stopped["generation_dispatches"]==1 and stopped["release_count"]==1
        finally:s.close()
        # Exact restart requires digest from the prior approved identity.
        wrong=subprocess.run([str(binary),"serve-local-catalog",str(cat),"tiny","0","250","10000","startup",QWEN_SHA],
            env={**os.environ,"ALTRA_HTTP_TOKEN":secrets.token_hex(32)},capture_output=True,timeout=5)
        assert wrong.returncode==2 and b"listening" not in wrong.stderr
        r=Service(binary,cat,"tiny",TINY_SHA)
        try:
            ready=r.wait_state("ready");assert ready["expected_model_sha256"]==TINY_SHA and ready["generation_dispatches"]==0
            n,answer=r.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3});assert n==200 and answer["token_ids"]==[9038,2501,263]
            r.req("/altra/v1/lifecycle/drain",{});r.wait_state("drained");r.stop()
        finally:r.close()
        # Recover after actual unusable source at restart; never mutate active mmap.
        replacement=root/"replacement";shutil.copyfile(disposable,replacement)
        with replacement.open("r+b") as f:f.write(b"BAD!")
        os.replace(replacement,disposable)
        f=Service(binary,cat,"tiny",TINY_SHA)
        try:
            fault=f.wait_state("faulted");assert fault["load_count"]==0 and fault["generation_dispatches"]==0
            assert not f.mapped(disposable)
            shutil.copyfile(tiny,replacement);os.replace(replacement,disposable)
            assert f.req("/altra/v1/lifecycle/load",{})[0]==200
            ready=f.wait_state("ready");assert ready["load_count"]==1
            n,result=f.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3})
            assert n==200 and result["token_ids"]==[9038,2501,263]
            f.req("/altra/v1/lifecycle/drain",{});f.wait_state("drained");f.stop()
        finally:f.close()
        # Drain during real Qwen startup: accepts control while native load in progress,
        # completes or refuses load safely, never admits first inference.
        q=Service(binary,cat,"qwen",QWEN_SHA)
        try:
            n,row=q.req("/health");assert n==503 and row["status"]=="loading"
            n,ack=q.req("/altra/v1/lifecycle/drain",{});assert n==200 and ack["status"]=="draining"
            row=q.wait_state("drained")
            assert row["last_transition"]=="owner-drain-during-load" and row["load_count"]==1 and row["release_count"]==1
            assert row["generation_dispatches"]==0 and not q.mapped(qwen)
            assert q.req("/altra/v1/generate",{"input_ids":[9707],"max_tokens":3})[0]==503
            q.stop()
        finally:q.close()
        # Active request is allowed to finish; drain is serialized after it,
        # and prevents new inference once acknowledged.
        a=Service(binary,cat,"qwen",QWEN_SHA)
        try:
            a.wait_state("ready")
            result=[];started=threading.Event()
            def active():
                conn=http.client.HTTPConnection("127.0.0.1",int(a.url.rsplit(":",1)[1]),timeout=40)
                try:
                    payload=b'{"input_ids":[9707],"max_tokens":3}'
                    conn.request("POST","/altra/v1/generate",body=payload,headers={"Authorization":"Bearer "+a.key,"Content-Type":"application/json"})
                    started.set()  # complete request written before drain connection
                    response=conn.getresponse()
                    row=json.loads(response.read())
                    validate_wire("/altra/v1/generate","POST",response.status,row)
                    result.append((response.status,row))
                finally:conn.close()
            t=threading.Thread(target=active);t.start()
            assert started.wait(2);time.sleep(.05)
            n,ack=a.req("/altra/v1/lifecycle/drain",{});assert n==200 and ack["status"]=="draining"
            t.join(timeout=40);assert len(result)==1 and result[0][0]==200 and result[0][1]["token_ids"]==[271,40,1079]
            row=a.wait_state("drained");assert row["generation_dispatches"]==1 and row["release_count"]==1
            assert a.req("/altra/v1/generate",{"input_ids":[9707],"max_tokens":3})[0]==503
            a.stop()
        finally:a.close()
        assert fingerprint(cat)==catalog_before
    return {"schema":1,"wire_schema":"1.2.0","source_exact_routes":declared,"all_actual_responses_schema_checked":True,"exact_tiny_restart":True,"wrong_restart_digest_refused_before_listener":True,
            "faulted_startup_and_same_digest_recovery":True,"drain_during_real_qwen_load":True,"active_qwen_request_completed_before_drain":True,
            "drained_generation_and_load_refused":True,"dispatch_count_unchanged_after_drain":True,
            "actual_native_mapping_release_and_clean_exit":True,"unauthorized_or_malformed_drain_refused":True,
            "stop_without_drain_refused":True,"catalog_contents_unchanged":True,"persistent_raw_prompts_or_credentials":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("binary");p.add_argument("tiny");p.add_argument("qwen");a=p.parse_args()
    print(json.dumps(verify(a.binary,a.tiny,a.qwen),indent=2,sort_keys=True))
