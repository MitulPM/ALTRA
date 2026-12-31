#!/usr/bin/env python3
"""Real same-server Tiny→Qwen→Tiny switch with strict routing and no dual mapping."""
import hashlib,http.client,json,os,re,secrets,shutil,subprocess,sys,tempfile,threading,time,urllib.error,urllib.request
from pathlib import Path
import verify_catalog_lifecycle as checker
TINY_SHA=checker.TINY_SHA
QWEN_SHA=checker.QWEN_SHA
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-router-v1.json"
SPEC=json.loads(DOC.read_bytes())
checker.SPEC=SPEC
B="/altra/v1/router/"
PATHS={("GET","/health"),("GET",B+"status"),("GET",B+"models"),*{("POST",B+x) for x in ("select","generate","unload","stop")}}
def audit():
    assert SPEC["openapi"]=="3.1.0" and SPEC["info"]["version"]=="1.0.0" and SPEC["security"]==[{"localBearer":[]}]
    actual=set(re.findall(r'"(GET|POST) (/[a-z0-9/-]+) HTTP/1\.1"=>\.',(DOC.parent.parent/"src/http_router.blood").read_text()))
    declared={(m.upper(),p) for p,op in SPEC["paths"].items() for m in op}
    assert actual==declared==PATHS
    assert not checker.valid({"alias":"story","sha256":TINY_SHA,"input_ids":[32000],"max_tokens":3},SPEC["components"]["schemas"]["GenerateRequest"])
    assert checker.valid({"alias":"assistant","sha256":QWEN_SHA,"input_ids":[32000],"max_tokens":3},SPEC["components"]["schemas"]["GenerateRequest"])
    try:import jsonschema
    except ImportError:pass
    else:
        for schema in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(schema)
    return len(declared)
def wire(path,method,status,payload):
    if (method,path) not in PATHS:
        assert status==404 and checker.valid(payload,SPEC["components"]["schemas"]["NativeError"])
        return
    schema=SPEC["paths"][path][method.lower()]["responses"][str(status)]["content"]["application/json"]["schema"]
    assert checker.valid(payload,schema),(path,status,payload)
    if "profiles" in payload:
        a,b=payload["profiles"]
        assert a["alias"]!=b["alias"] and a["sha256"]!=b["sha256"]
        assert payload["release_count"]<=payload["load_count"]<=payload["release_count"]+1
        if payload["selected_alias"] is not None:
            chosen=next(x for x in payload["profiles"] if x["alias"]==payload["selected_alias"])
            assert chosen["sha256"]==payload["selected_sha256"]
            if payload["status"]=="ready":
                assert payload["mapped_model_bytes"]==chosen["bytes"] and payload["resident_models"]==1
class Router:
    def __init__(self,bin,cat,ttl=10000):
        self.key=secrets.token_hex(32);self.log=tempfile.TemporaryFile();self.validated=0
        self.child=subprocess.Popen([str(bin),"serve-local-router",str(cat),"story",TINY_SHA,"assistant",QWEN_SHA,"0","250",str(ttl)],env={**os.environ,"ALTRA_HTTP_TOKEN":self.key},stdout=self.log,stderr=self.log)
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        end=time.monotonic()+15
        while time.monotonic()<end:
            self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
            if m:self.port=int(m.group(1));self.url=f"http://127.0.0.1:{self.port}";break
            assert self.child.poll() is None
            time.sleep(.02)
        else:self.close();raise AssertionError("listener missing")
    def close(self):
        if self.child.poll() is None:self.child.terminate()
        try:self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
        self.log.close()
    def req(self,path,payload=None,auth=True,raw=None):
        headers={}
        if auth:headers["Authorization"]="Bearer "+self.key
        data=None
        if payload is not None:data=json.dumps(payload,separators=(",",":")).encode();headers["Content-Type"]="application/json"
        if raw is not None:data=raw;headers["Content-Type"]="application/json"
        method="POST" if data is not None else "GET"
        request=urllib.request.Request(self.url+path,data=data,headers=headers,method=method)
        try:
            with self.op.open(request,timeout=40) as r:status,row=r.status,json.load(r)
        except urllib.error.HTTPError as e:status,row=e.code,json.load(e)
        wire(path,method,status,row);self.validated+=1
        return status,row
    def select(self,alias,sha):return self.req(B+"select",{"alias":alias,"sha256":sha})
    def generate(self,alias,sha,ids):
        return self.req(B+"generate",{"alias":alias,"sha256":sha,"input_ids":ids,"max_tokens":3})
    def status(self):
        n,r=self.req(B+"status");assert n==200 or (n==503 and r["status"]=="unloading");return r
    def wait(self,state):
        end=time.monotonic()+35
        while time.monotonic()<end:
            row=self.status()
            if row["status"]==state:return row
            time.sleep(.02)
        raise AssertionError((state,row))
    def mapped(self,p):return str(p) in Path(f"/proc/{self.child.pid}/maps").read_text()
def verify(binary,tiny,qwen):
    declared=audit()
    binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    with tempfile.TemporaryDirectory(prefix="altra-router-") as d:
        root=Path(d);cat=root/"catalog";checker.call(binary,"catalog-init",cat)
        disposable=root/"tiny.gguf";shutil.copyfile(tiny,disposable)
        checker.call(binary,"catalog-add-reference",cat,"story",disposable,TINY_SHA)
        checker.call(binary,"catalog-add-reference",cat,"assistant",qwen,QWEN_SHA)
        before={str(p.relative_to(cat)):hashlib.sha256(p.read_bytes()).hexdigest() for p in cat.rglob("*") if p.is_file()}
        r=Router(binary,cat)
        stop=threading.Event();both=[];samples=[]
        def watcher():
            while not stop.is_set():
                try:
                    m=Path(f"/proc/{r.child.pid}/maps").read_text()
                except OSError:return
                a,b=str(disposable) in m,str(qwen) in m
                if a and b:both.append(True)
                samples.append((a,b));time.sleep(.005)
        monitor=threading.Thread(target=watcher);monitor.start()
        try:
            assert r.status()["status"]=="unselected"
            assert r.req("/health")[0]==503
            assert r.generate("story",TINY_SHA,[1])[0]==503
            assert r.req(B+"select",{"alias":"story","sha256":TINY_SHA},auth=False)[0]==401
            assert r.select("story",QWEN_SHA)[0]==400
            assert r.select("unknown",TINY_SHA)[0]==400
            assert r.req(B+"select",{"alias":"story","sha256":TINY_SHA,"path":"/arbitrary"})[0]==400
            assert r.req(B+"select",raw=('{"alias":"story","alias":"assistant","sha256":"'+TINY_SHA+'"}').encode())[0]==400
            n,ack=r.select("story",TINY_SHA);assert n==200 and ack["status"]=="loading"
            a=r.wait("ready");assert a["selected_alias"]=="story" and a["load_count"]==1 and r.mapped(disposable) and not r.mapped(qwen)
            n,x=r.generate("story",TINY_SHA,[1]);assert n==200 and x["token_ids"]==[9038,2501,263] and x["alias"]=="story"
            assert r.generate("assistant",QWEN_SHA,[9707])[0]==503
            assert r.generate("story",TINY_SHA,[32000])[0]==400
            assert r.status()["generation_dispatches"]==1
            assert r.select("story",TINY_SHA)[1]["load_count"]==1
            n,ack=r.select("assistant",QWEN_SHA);assert n==200 and ack["status"]=="switching" and ack["resident_models"] is None
            b=r.wait("ready");assert b["selected_alias"]=="assistant" and b["load_count"]==2 and b["release_count"]==1 and b["last_released_alias"]=="story"
            assert not r.mapped(disposable) and r.mapped(qwen)
            assert r.generate("story",TINY_SHA,[1])[0]==503
            n,x=r.generate("assistant",QWEN_SHA,[9707]);assert n==200 and x["token_ids"]==[271,40,1079] and x["alias"]=="assistant"
            # Refuse stale source without evicting current valid resident.
            replacement=root/"replacement";shutil.copyfile(disposable,replacement)
            with replacement.open("r+b") as f:f.write(b"BAD!")
            os.replace(replacement,disposable)
            assert r.select("story",TINY_SHA)[0]==503
            assert r.status()["selected_alias"]=="assistant" and r.mapped(qwen)
            shutil.copyfile(tiny,replacement);os.replace(replacement,disposable)
            ready_again=[]
            started=threading.Event()
            def active():
                conn=http.client.HTTPConnection("127.0.0.1",r.port,timeout=40)
                try:
                    raw=json.dumps({"alias":"assistant","sha256":QWEN_SHA,"input_ids":[9707],"max_tokens":3},separators=(",",":")).encode()
                    conn.request("POST",B+"generate",body=raw,headers={"Authorization":"Bearer "+r.key,"Content-Type":"application/json"})
                    started.set();resp=conn.getresponse();row=json.loads(resp.read());wire(B+"generate","POST",resp.status,row);ready_again.append((resp.status,row))
                finally:conn.close()
            t=threading.Thread(target=active);t.start();assert started.wait(2);time.sleep(.04)
            n,ack=r.select("story",TINY_SHA);assert n==200 and ack["status"]=="switching" and ack["generation_dispatches"]==3
            t.join(40);assert len(ready_again)==1 and ready_again[0][0]==200 and ready_again[0][1]["token_ids"]==[271,40,1079]
            a=r.wait("ready");assert a["selected_alias"]=="story" and a["load_count"]==3 and a["release_count"]==2 and a["last_released_alias"]=="assistant"
            assert r.mapped(disposable) and not r.mapped(qwen)
            n,x=r.generate("story",TINY_SHA,[1]);assert n==200 and x["token_ids"]==[9038,2501,263]
            assert r.req(B+"unload",{})[0]==200
            u=r.wait("unloaded");assert u["load_count"]==u["release_count"]==3 and not r.mapped(disposable) and not r.mapped(qwen)
            assert r.generate("story",TINY_SHA,[1])[0]==503
            assert r.req(B+"stop",{})[0]==200 and r.child.wait(timeout=5)==0
        finally:stop.set();monitor.join(2);r.close()
        assert not both and any(x==(True,False) for x in samples) and any(x==(False,True) for x in samples)
        assert before=={str(p.relative_to(cat)):hashlib.sha256(p.read_bytes()).hexdigest() for p in cat.rglob("*") if p.is_file()}
        # Explicit selection after true idle sleep, never auto switch/reload.
        r=Router(binary,cat,800)
        try:
            r.select("story",TINY_SHA);r.wait("ready")
            u=r.wait("unloaded");assert u["last_transition"]=="idle-ttl" and not r.mapped(disposable)
            assert r.generate("story",TINY_SHA,[1])[0]==503
            r.select("story",TINY_SHA);r.wait("ready")
            assert r.generate("story",TINY_SHA,[1])[1]["token_ids"]==[9038,2501,263]
            assert r.req(B+"stop",{})[0]==200 and r.child.wait(timeout=5)==0
        finally:r.close()
        wrong=subprocess.run([str(binary),"serve-local-router",str(cat),"story",QWEN_SHA,"assistant",TINY_SHA,"0","250","800"],env={**os.environ,"ALTRA_HTTP_TOKEN":secrets.token_hex(32)},capture_output=True,timeout=10)
        assert wrong.returncode==2 and b"listening" not in wrong.stderr
    return {"schema":1,"wire_schema":"1.0.0","source_exact_routes":declared,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"actual_A_B_A_outputs":[[9038,2501,263],[271,40,1079],[9038,2501,263]],"same_server_process":True,"native_map_samples":len(samples),"no_dual_mapping_observed":True,"old_map_released_before_new_admission":True,"active_qwen_completed_before_switch":True,"wrong_alias_or_hash_refused":True,"stale_target_kept_current_resident":True,"model_specific_vocab_refusal_before_dispatch":True,"idle_unloads_without_implicit_wake":True,"catalog_unchanged":True,"wrong_launch_digest_refused_before_listener":True,"concurrent_models_or_fair_queue_claimed":False}
if __name__=="__main__":
    print(json.dumps(verify(*sys.argv[1:]),indent=2))
