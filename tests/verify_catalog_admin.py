#!/usr/bin/env python3
"""Real native paused mapping, serialized active request, explicit wake, honest cache clear."""
import hashlib,http.client,json,shutil,sys,tempfile,threading,time
from pathlib import Path
from verify_catalog_lifecycle import Service,call,audit_schema,validate_wire,TINY_SHA,QWEN_SHA

BASE="/altra/v1/lifecycle/"
def control(s,op,obj=None,**kw):
    return s.req(BASE+op,{} if obj is None else obj,**kw)

def state(s,wanted):
    deadline=time.monotonic()+40
    while time.monotonic()<deadline:
        r=s.status()
        if r["status"]==wanted:return r
        time.sleep(.015)
    raise AssertionError(("state deadline",wanted,r))

def verify(binary,tiny,qwen):
    declared=audit_schema()
    binary,tiny,qwen=map(lambda x:Path(x).resolve(strict=True),(binary,tiny,qwen))
    rows=[]
    with tempfile.TemporaryDirectory(prefix="altra-admin-") as d:
        root=Path(d);cat=root/"catalog";call(binary,"catalog-init",cat)
        disposable=root/"tiny.gguf";shutil.copyfile(tiny,disposable)
        call(binary,"catalog-add-reference",cat,"tiny",disposable,TINY_SHA)
        call(binary,"catalog-add-reference",cat,"qwen",qwen,QWEN_SHA)
        for alias,model,ids,expected in [
            ("tiny",disposable,[1],[9038,2501,263]),("qwen",qwen,[9707],[271,40,1079])
        ]:
            s=Service(binary,cat,alias,10000,"lazy")
            try:
                assert s.status()["status"]=="unloaded"
                for op in ("pause","resume","cache-clear"):
                    assert control(s,op,auth=False)[0]==401
                    assert control(s,op,{"force":True})[0]==400
                    assert s.req(BASE+op,raw_body=b"{ }")[0]==400
                assert control(s,"pause")[1]["status"]=="paused-unloaded"
                assert s.props()["state"]=="paused-unloaded" and s.props()["live"] and not s.props()["ready"] and s.listed()==[]
                assert s.req("/altra/v1/generate",{"model":"other","input_ids":ids,"max_tokens":3})[0]==404
                assert s.req("/altra/v1/generate",{"input_ids":ids,"max_tokens":3})[0]==503
                assert control(s,"load")[0]==503
                assert s.status()["load_count"]==0 and not s.maps_contains(model)
                assert control(s,"cache-clear")[1]=={"schema":1,"result":"no-persistent-cache","cleared_entries":0,"cleared_bytes":0,"persistent_kv":False,"resident_mapping_released":False}
                assert control(s,"resume")[1]["status"]=="loading"
                ready,_=s.ready();assert ready["load_count"]==1 and s.maps_contains(model)
                # Actual accepted generation request precedes control on same serialized listener.
                result=[];started=threading.Event()
                def active():
                    conn=http.client.HTTPConnection("127.0.0.1",int(s.base.rsplit(":",1)[1]),timeout=40)
                    try:
                        payload=json.dumps({"input_ids":ids,"max_tokens":3},separators=(",",":")).encode()
                        conn.request("POST","/altra/v1/generate",body=payload,headers={"Authorization":"Bearer "+s.key,"Content-Type":"application/json"})
                        started.set()
                        response=conn.getresponse();row=json.loads(response.read())
                        validate_wire("/altra/v1/generate","POST",response.status,row);result.append((response.status,row))
                    finally:conn.close()
                t=threading.Thread(target=active);t.start();assert started.wait(2);time.sleep(.04)
                n,paused=control(s,"pause");assert n==200 and paused["status"]=="paused",paused
                assert s.props()["state"]=="paused" and s.props()["live"] and not s.props()["ready"] and s.listed()==[]
                assert s.req("/altra/v1/generate",{"model":"other","input_ids":ids,"max_tokens":3})[0]==404
                t.join(40);assert len(result)==1 and result[0][0]==200 and result[0][1]["token_ids"]==expected
                assert paused["generation_dispatches"]==1 and not paused["admission_open"]
                assert paused["load_count"]==1 and paused["release_count"]==0 and s.maps_contains(model)
                assert s.req("/health")[0]==503
                assert s.req("/altra/v1/generate",{"input_ids":ids,"max_tokens":3})[0]==503
                assert control(s,"load")[0]==503
                assert s.status()["generation_dispatches"]==1
                n,cleared=control(s,"cache-clear");assert n==200 and cleared["cleared_entries"]==cleared["cleared_bytes"]==0 and s.maps_contains(model)
                n,resumed=control(s,"resume");assert n==200 and resumed["status"]=="ready" and resumed["load_count"]==1 and resumed["release_count"]==0
                n,out=s.req("/altra/v1/generate",{"input_ids":ids,"max_tokens":3});assert n==200 and out["token_ids"]==expected
                # Explicit unload while paused preserves pause latch and releases map.
                assert control(s,"pause")[1]["status"]=="paused"
                assert control(s,"unload")[1]["status"]=="unloading"
                slept=state(s,"paused-unloaded")
                assert slept["release_count"]==1 and slept["mapped_model_bytes"]==0 and not s.maps_contains(model)
                assert s.req("/altra/v1/generate",{"input_ids":ids,"max_tokens":3})[0]==503
                assert control(s,"resume")[1]["status"]=="loading"
                awake,_=s.ready();assert awake["load_count"]==2 and s.maps_contains(model)
                n,out=s.req("/altra/v1/generate",{"input_ids":ids,"max_tokens":3});assert n==200 and out["token_ids"]==expected
                assert control(s,"drain")[0]==200;end=state(s,"drained")
                assert end["release_count"]==2 and not s.maps_contains(model)
                for op in ("pause","resume","cache-clear"):assert control(s,op)[0]==503
                assert control(s,"stop")[0]==200 and s.child.wait(timeout=5)==0
                rows.append({"model":alias,"actual_output_ids":expected,"active_request_completed_before_pause_ack":True,"mapping_retained_across_pause_resume":True,"paused_unload_releases_mapping":True,"explicit_resume_reloads_exact_model":True,"no_generation_dispatch_while_paused":True,"cache_clear_zero":True,"schema_validated_responses":s.validated_responses+1})
            finally:s.close()
        # Actual Qwen admission in progress: these controls refuse rather than
        # reporting completion before the native model map/smoke transaction.
        s=Service(binary,cat,"qwen",10000,"startup")
        try:
            n,r=s.req("/health");assert n==503 and r["status"]=="loading"
            for op in ("pause","resume","cache-clear"):
                n,r=control(s,op)
                assert n==503,(op,n,r)
            s.ready()
            assert control(s,"pause")[1]["status"]=="paused"
            assert control(s,"drain")[0]==200 and state(s,"drained")["release_count"]==1
            assert control(s,"stop")[0]==200 and s.child.wait(timeout=5)==0
        finally:s.close()
        # Real idle timeout while paused, including idempotent pause does not renew.
        s=Service(binary,cat,"tiny",800,"lazy")
        try:
            control(s,"load");s.ready()
            assert control(s,"pause")[1]["status"]=="paused"
            time.sleep(.35)
            assert control(s,"pause")[1]["status"]=="paused"
            r=state(s,"paused-unloaded")
            assert r["last_transition"]=="paused-idle-ttl" and not s.maps_contains(disposable) and r["release_count"]==1
            assert s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3})[0]==503
            assert control(s,"resume")[1]["status"]=="loading"
            s.ready();n,out=s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3});assert n==200 and out["token_ids"]==[9038,2501,263]
            # Ordinary non-paused idle sleep/wake keeps existing behavior.
            r=state(s,"unloaded");assert r["last_transition"]=="idle-ttl" and not s.maps_contains(disposable)
            n,r=s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3});assert n==503 and r["status"]=="loading"
            s.ready();n,out=s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3});assert n==200 and out["token_ids"]==[9038,2501,263]
        finally:s.close()
    return {"schema":1,"wire_schema":"1.3.0","source_exact_routes":declared,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"actual_models":rows,"paused_idle_ttl_releases_without_implicit_wake":True,"ordinary_idle_sleep_and_request_wake":True,"loading_controls_truthfully_refused":True,"exact_empty_control_body_authentication":True,"props_paused_and_empty_list":True,"paused_wrong_alias_refused":True,"persistent_cache_exists":False}
if __name__=="__main__":
    print(json.dumps(verify(*sys.argv[1:]),indent=2))
