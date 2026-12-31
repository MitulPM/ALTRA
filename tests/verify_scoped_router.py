#!/usr/bin/env python3
"""Native auth separation, per-key quota, CORS and raw-secret redaction."""
import hashlib,json,os,re,secrets,subprocess,sys,tempfile,time,urllib.error,urllib.request
from pathlib import Path
import verify_catalog_router as legacy
import verify_catalog_lifecycle as checker
TINY_SHA,QWEN_SHA=legacy.TINY_SHA,legacy.QWEN_SHA
B=legacy.B
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-router-scoped-v1.json"
SPEC=json.loads(DOC.read_bytes())
checker.SPEC=SPEC
def audit():
    declared={(m.upper(),p) for p,op in SPEC["paths"].items() for m in op}
    assert declared==legacy.PATHS
    assert SPEC["security"]==[{"adminBearer":[]},{"inferenceBearer":[]}]
    for path,methods in SPEC["paths"].items():
        for method,op in methods.items():
            role=([{"adminBearer":[]}] if path.endswith(("/select","/unload","/stop")) else [{"inferenceBearer":[]}] if path.endswith("/generate") else SPEC["security"])
            assert op["security"]==role and "429" in op["responses"]
            assert checker.valid({"error":"rate_limit"},op["responses"]["429"]["content"]["application/json"]["schema"])
    try:import jsonschema
    except ImportError:pass
    else:
        for s in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(s)
    return len(declared)
class Scoped:
    def __init__(self,binary,cat,cap=250,window=2000,admin_limit=6,infer_limit=4):
        self.admin=secrets.token_hex(32);self.infer=secrets.token_hex(32);self.legacy=secrets.token_hex(32)
        self.secrets=(self.admin,self.infer,self.legacy);self.log=tempfile.TemporaryFile();self.validated=0
        self.child=subprocess.Popen([str(binary),"serve-local-router-scoped",str(cat),"story",TINY_SHA,"assistant",QWEN_SHA,"0",str(cap),"10000",str(window),str(admin_limit),str(infer_limit)],
            env={**os.environ,"ALTRA_HTTP_TOKEN":self.legacy,"ALTRA_ROUTER_ADMIN_TOKEN":self.admin,"ALTRA_ROUTER_INFERENCE_TOKEN":self.infer},stdout=self.log,stderr=self.log)
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        end=time.monotonic()+20
        while time.monotonic()<end:
            self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
            if m:self.url=f"http://127.0.0.1:{int(m.group(1))}";break
            assert self.child.poll() is None
            time.sleep(.02)
        else:self.close();raise AssertionError("listener missing")
    def close(self):
        if self.child.poll() is None:self.child.terminate()
        try:self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
        self.log.seek(0);log=self.log.read()
        assert not any(x.encode() in log for x in self.secrets)
        self.log.close()
    def req(self,path,payload=None,role="admin",origin=None):
        headers={}
        if role!="none":headers["Authorization"]="Bearer "+getattr(self,role)
        if origin:headers["Origin"]=origin
        data=None
        if payload is not None:data=json.dumps(payload,separators=(",",":")).encode();headers["Content-Type"]="application/json"
        method="POST" if data is not None else "GET"
        request=urllib.request.Request(self.url+path,data=data,headers=headers,method=method)
        try:
            with self.op.open(request,timeout=40) as r:code,row,h=r.status,json.load(r),r.headers
        except urllib.error.HTTPError as e:code,row,h=e.code,json.load(e),e.headers
        assert h["Cache-Control"]=="no-store" and h.get("Access-Control-Allow-Origin") is None
        if code==401:assert h["WWW-Authenticate"]=="Bearer"
        raw=json.dumps(row)+str(h)
        assert not any(x in raw for x in self.secrets)
        schema=SPEC["paths"][path][method.lower()]["responses"][str(code)]["content"]["application/json"]["schema"]
        assert checker.valid(row,schema),(path,code,row)
        self.validated+=1
        return code,row
    def select(self,alias,sha,role="admin"):
        return self.req(B+"select",{"alias":alias,"sha256":sha},role)
    def generate(self,alias,sha,ids,role="infer"):
        return self.req(B+"generate",{"alias":alias,"sha256":sha,"input_ids":ids,"max_tokens":3},role)
    def status(self,role="admin"):
        return self.req(B+"status",role=role)
    def ready(self):
        n,row=self.status();assert n==200 and row["status"]=="ready",row;return row
    def mapped(self,p):
        return str(p) in Path(f"/proc/{self.child.pid}/maps").read_text()
def verify(binary,tiny,qwen):
    declared=audit()
    binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    with tempfile.TemporaryDirectory(prefix="altra-scoped-router-") as d:
        cat=Path(d)/"catalog";checker.call(binary,"catalog-init",cat)
        checker.call(binary,"catalog-add-reference",cat,"story",tiny,TINY_SHA)
        checker.call(binary,"catalog-add-reference",cat,"assistant",qwen,QWEN_SHA)
        before={str(p.relative_to(cat)):hashlib.sha256(p.read_bytes()).hexdigest() for p in cat.rglob("*") if p.is_file()}
        s=Scoped(binary,cat)
        try:
            # Any useful route must authenticate, legacy env secret ignored.
            for path,body in [("/health",None),(B+"status",None),(B+"models",None),(B+"select",{"alias":"story","sha256":TINY_SHA}),(B+"generate",{"alias":"story","sha256":TINY_SHA,"input_ids":[1],"max_tokens":3}),(B+"unload",{}),(B+"stop",{})]:
                assert s.req(path,body,"none")[0]==401
                assert s.req(path,body,"legacy")[0]==401
            for role in ("admin","infer"):
                assert s.req(B+"status",role=role,origin="https://untrusted.invalid")== (403,{"error":"forbidden_origin"})
            assert s.status()[1]["status"]=="unselected"
            # Inference key cannot select, unload, stop, or bypass unselected state.
            assert s.select("story",TINY_SHA,"infer")== (403,{"error":"forbidden_scope"})
            assert s.req(B+"unload",{},"infer")== (403,{"error":"forbidden_scope"})
            assert s.req(B+"stop",{},"infer")== (403,{"error":"forbidden_scope"})
            assert s.generate("story",TINY_SHA,[1])[0]==503
            assert s.status("infer")== (429,{"error":"rate_limit"})
            assert s.status()[1]["load_count"]==0 and not s.mapped(tiny) and not s.mapped(qwen)
            # Independent admin budget despite inference saturation.
            assert s.select("story",TINY_SHA)[1]["status"]=="loading"
            ready=s.ready();assert ready["load_count"]==1 and ready["generation_dispatches"]==0 and s.mapped(tiny)
            time.sleep(2.1)
            assert s.generate("story",TINY_SHA,[1],"admin")== (403,{"error":"forbidden_scope"})
            n,x=s.generate("story",TINY_SHA,[1]);assert n==200 and x["token_ids"]==[9038,2501,263]
            assert s.status()[1]["generation_dispatches"]==1
            # Rate budgets count authenticated requests before dispatch and don't
            # share counters between scopes or reset when changing a model.
            for _ in range(3):assert s.status("infer")[0]==200
            assert s.generate("story",TINY_SHA,[1])==(429,{"error":"rate_limit"})
            assert s.status()[1]["generation_dispatches"]==1
            assert s.select("assistant",QWEN_SHA)[1]["status"]=="switching"
            ready=s.ready();assert ready["selected_alias"]=="assistant" and ready["load_count"]==2 and ready["release_count"]==1
            assert not s.mapped(tiny) and s.mapped(qwen)
            time.sleep(2.1)
            n,x=s.generate("assistant",QWEN_SHA,[9707]);assert n==200 and x["token_ids"]==[271,40,1079]
            assert s.generate("assistant",QWEN_SHA,[9707],"admin")== (403,{"error":"forbidden_scope"})
            time.sleep(2.1)
            # Saturate admin key in one short stable window; inference remains usable.
            for _ in range(6):assert s.status("admin")[0]==200
            assert s.req(B+"unload",{},"admin")== (429,{"error":"rate_limit"})
            assert s.status("infer")[0]==200 and s.mapped(qwen)
            time.sleep(2.1)
            assert s.req(B+"unload",{},"admin")[0]==200
            n,u=s.status();assert n==200 and u["status"]=="unloaded" and u["release_count"]==2 and not s.mapped(qwen)
            assert s.req(B+"stop",{},"admin")[0]==200 and s.child.wait(timeout=5)==0
        finally:s.close()
        # Long independent window makes actual cross-load budget retention proof
        # insensitive to short host load/fingerprint timing fluctuations.
        w=Scoped(binary,cat,window=10000,admin_limit=6,infer_limit=1)
        try:
            assert w.status("infer")[0]==200
            assert w.status("infer")== (429,{"error":"rate_limit"})
            assert w.select("story",TINY_SHA)[1]["status"]=="loading"
            assert w.ready()["generation_dispatches"]==0
            assert w.generate("story",TINY_SHA,[1])==(429,{"error":"rate_limit"})
            assert w.status()[1]["generation_dispatches"]==0
            assert w.req(B+"stop",{},"admin")[0]==200 and w.child.wait(timeout=5)==0
        finally:w.close()
        # Global accepted-connection cap includes unauthorized requests.
        c=Scoped(binary,cat,cap=3)
        try:
            for _ in range(3):assert c.req(B+"status",role="none")[0]==401
            assert c.child.wait(timeout=5)==0
        finally:c.close()
        cmd=[str(binary),"serve-local-router-scoped",str(cat),"story",TINY_SHA,"assistant",QWEN_SHA,"0","20","1000","2000","6","4"]
        same=secrets.token_hex(32)
        for env in [
            {"ALTRA_ROUTER_ADMIN_TOKEN":same,"ALTRA_ROUTER_INFERENCE_TOKEN":same},
            {"ALTRA_ROUTER_ADMIN_TOKEN":"not-a-secret","ALTRA_ROUTER_INFERENCE_TOKEN":same},
            {"ALTRA_ROUTER_ADMIN_TOKEN":"","ALTRA_ROUTER_INFERENCE_TOKEN":same},
        ]:
            p=subprocess.run(cmd,env={**os.environ,**env},capture_output=True,timeout=5)
            assert p.returncode==2 and b"listening" not in p.stderr and same.encode() not in p.stderr+p.stdout
        assert before=={str(p.relative_to(cat)):hashlib.sha256(p.read_bytes()).hexdigest() for p in cat.rglob("*") if p.is_file()}
    return {"schema":1,"wire_schema":"scoped-router-1.0.0","source_routes":declared,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"all_useful_endpoints_auth_required":True,"distinct_env_keys_only":True,"legacy_key_ignored_in_scoped_mode":True,"inference_cannot_control":True,"admin_cannot_generate":True,"independent_rate_windows_and_reset":True,"rate_window_persists_across_load":True,"rate_refused_before_dispatch_or_unload":True,"global_connection_cap_includes_unauthorized":True,"origin_refused_both_keys_no_cors":True,"actual_tiny_output":[9038,2501,263],"actual_qwen_output":[271,40,1079],"keys_not_in_http_or_logs_or_catalog":True,"bad_equal_or_missing_keys_refused_before_listen":True,"wire_validated_responses":s.validated+w.validated+c.validated}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
