#!/usr/bin/env python3
"""Actual authenticated lifecycle across Tiny and official Qwen, disposable catalogs."""
import argparse,hashlib,json,os,re,secrets,shutil,subprocess,tempfile,time,urllib.request,urllib.error
from pathlib import Path
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-catalog-v1.json"
SPEC=json.loads(DOC.read_bytes())
EXPECTED_PATHS={
    ("GET","/health"),("GET","/props/status"),("GET","/v1/models"),("GET","/altra/v1/models"),("GET","/altra/v1/capabilities"),
    ("GET","/altra/v1/lifecycle/status"),("POST","/altra/v1/lifecycle/load"),
    ("POST","/altra/v1/lifecycle/unload"),("POST","/altra/v1/lifecycle/drain"),("POST","/altra/v1/lifecycle/stop"),("POST","/altra/v1/lifecycle/pause"),("POST","/altra/v1/lifecycle/resume"),("POST","/altra/v1/lifecycle/cache-clear"),("POST","/altra/v1/generate")}
def valid(value,schema):
    if "$ref" in schema:
        assert schema["$ref"].startswith("#/components/schemas/")
        return valid(value,SPEC["components"]["schemas"][schema["$ref"].split("/")[-1]])
    if "oneOf" in schema:return sum(valid(value,x) for x in schema["oneOf"])==1
    if "anyOf" in schema:return any(valid(value,x) for x in schema["anyOf"])
    assert not set(schema)-{"type","const","enum","minimum","maximum","minItems","maxItems","items","required","properties","additionalProperties","pattern","description","default"}
    def same(a,b):return type(a) is type(b) and a==b
    if "const" in schema and not same(value,schema["const"]):return False
    if "enum" in schema and not any(same(value,x) for x in schema["enum"]):return False
    if "type" in schema:
        allowed=schema["type"] if isinstance(schema["type"],list) else [schema["type"]]
        if {dict:"object",list:"array",str:"string",int:"integer",float:"number",bool:"boolean",type(None):"null"}.get(type(value)) not in allowed and not (type(value) is int and "number" in allowed):return False
    if type(value) is dict:
        props=schema.get("properties",{})
        if not set(schema.get("required",[]))<=set(value):return False
        if schema.get("additionalProperties") is False and not set(value)<=set(props):return False
        if any(not valid(v,props[k]) for k,v in value.items() if k in props):return False
    if type(value) in (int,float) and not schema.get("minimum",value)<=value<=schema.get("maximum",value):return False
    if type(value) is list:
        if not schema.get("minItems",0)<=len(value)<=schema.get("maxItems",len(value)):return False
        if "items" in schema and not all(valid(x,schema["items"]) for x in value):return False
    if type(value) is str and "pattern" in schema and not re.fullmatch(schema["pattern"],value):return False
    return True
def audit_schema():
    assert SPEC["openapi"]=="3.1.0" and SPEC["info"]["version"]=="1.3.0"
    actual=set(re.findall(r'"(GET|POST) (/[\w/-]+) HTTP/1\.1"=>\.',(DOC.parent.parent/"src/http_lifecycle.blood").read_text()))
    declared={(m.upper(),p) for p,op in SPEC["paths"].items() for m in op}
    assert actual==declared==EXPECTED_PATHS,(actual,declared)
    assert SPEC["security"]==[{"localBearer":[]}] and not any(SPEC["x-altra-optional-protocols"].values())
    assert valid({},SPEC["components"]["schemas"]["EmptyControlRequest"])
    assert not valid({"model":"other"},SPEC["components"]["schemas"]["EmptyControlRequest"])
    for name in ("load","unload","drain","stop","pause","resume","cache-clear"):
        req=SPEC["paths"]["/altra/v1/lifecycle/"+name]["post"]["requestBody"]["content"]["application/json"]["schema"]
        assert valid({},req) and not valid({"force":True},req)
    assert valid({"input_ids":[31999],"max_tokens":16,"model":"tiny"},SPEC["components"]["schemas"]["RawInputTiny"])
    assert valid({"input_ids":[31999],"max_tokens":16},SPEC["components"]["schemas"]["RawInputTiny"])
    assert not valid({"input_ids":[32000],"max_tokens":16},SPEC["components"]["schemas"]["RawInputTiny"])
    assert valid({"input_ids":[151935],"max_tokens":1},SPEC["components"]["schemas"]["RawInputQwen"])
    assert not valid({"input_ids":[True],"max_tokens":1},SPEC["components"]["schemas"]["RawInputQwen"])
    try:import jsonschema
    except ImportError:pass
    else:
        for schema in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(schema)
    return len(declared)
def validate_wire(path,method,status,payload):
    operation=SPEC["paths"].get(path,{}).get(method.lower())
    if operation is None:
        # Known static routes are intentionally outside this API; a request
        # during loading/expiry may encounter 503 rather than ordinary 404.
        assert status in (404,503)
        schema={"oneOf":[{"$ref":"#/components/schemas/NativeError"},{"$ref":"#/components/schemas/LifecycleNonReady"}]}
    else:
        schema=operation["responses"][str(status)]["content"]["application/json"]["schema"]
    assert valid(payload,schema),(path,status,payload)
    if "lifecycle" in payload:
        inner=payload["lifecycle"]
        assert payload["live"] is True and payload["ready"]==payload["inference_ready"]==inner["ready"]
        assert payload["state"]==inner["status"]
        assert payload["selected_model"]==inner["catalog_alias"]
        assert payload["expected_model_sha256"]==inner["expected_model_sha256"]
    if "status" in payload:
        assert payload["release_count"]<=payload["load_count"]
        if payload["status"]=="paused":
            assert payload["ready"] is False and payload["admission_open"] is False and payload["models"]==[]
            assert payload["mapped_model_bytes"]==(26671328 if payload["expected_model_sha256"]==TINY_SHA else 675710816)
        if payload["ready"]:
            assert payload["models"][0]["id"]==payload["catalog_alias"]
            assert payload["models"][0]["sha256"]==payload["expected_model_sha256"]
            assert payload["mapped_model_bytes"]==(26671328 if payload["expected_model_sha256"]==TINY_SHA else 675710816)
TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN_SHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"

def call(binary,*args):
    p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=120)
    assert p.returncode==0,(p.returncode,p.stderr[:2000])
    return p.stdout
class Service:
    def __init__(self,binary,catalog,alias,ttl,mode,expected_sha=None):
        self.key=secrets.token_hex(32)
        self.validated_responses=0
        self.log=tempfile.TemporaryFile()
        self.child=subprocess.Popen([str(binary),"serve-local-catalog",str(catalog),alias,"0","512",str(ttl),mode,*([expected_sha] if expected_sha else [])],env={**os.environ,"ALTRA_HTTP_TOKEN":self.key},stdout=self.log,stderr=self.log)
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
            if m:self.base=f"http://127.0.0.1:{int(m.group(1))}";break
            assert self.child.poll() is None
            time.sleep(.02)
        else:self.close();raise AssertionError("listener did not open")
    def close(self):
        if self.child.poll() is None:self.child.terminate()
        try:self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
        self.log.close()
    def req(self,path,payload=None,auth=True,raw_body=None):
        headers={}
        if auth:headers["Authorization"]="Bearer "+self.key
        data=None
        if payload is not None:data=json.dumps(payload,separators=(",",":")).encode();headers["Content-Type"]="application/json"
        if raw_body is not None:data=raw_body;headers["Content-Type"]="application/json"
        method="POST" if data is not None else "GET"
        request=urllib.request.Request(self.base+path,data=data,headers=headers,method=method)
        try:
            with self.op.open(request,timeout=40) as r:
                status,row=r.status,json.load(r)
                assert r.headers["Content-Type"]=="application/json" and r.headers["Connection"]=="close"
        except urllib.error.HTTPError as e:
            status,row=e.code,json.load(e)
            assert e.headers["Content-Type"]=="application/json" and e.headers["Connection"]=="close"
            if status==401:assert e.headers["WWW-Authenticate"]=="Bearer"
        validate_wire(path,method,status,row);self.validated_responses+=1
        return status,row
    def props(self):
        n,row=self.req("/props/status");assert n==200;return row
    def listed(self):
        n,row=self.req("/v1/models");assert n==200;return row["data"]
    def status(self):
        n,row=self.req("/altra/v1/lifecycle/status");assert n==200 or (n==503 and row["status"]=="unloading");return row
    def ready(self,observe_loading=False):
        observed=False;deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            n,r=self.req("/health")
            if n==200 and r["ready"]:return r,observed
            assert n==503 and r["ready"] is False,r
            if r["status"]=="loading":assert r["mapped_model_bytes"] is None;observed=True
            if r["status"]=="faulted":raise AssertionError(r)
            time.sleep(.02)
        raise AssertionError("model not ready")
    def maps_contains(self,path):
        return str(path) in Path(f"/proc/{self.child.pid}/maps").read_text()
def verify(binary,tiny,qwen):
    declared=audit_schema()
    binary=Path(binary).resolve();tiny=Path(tiny).resolve();qwen=Path(qwen).resolve()
    for file,sha in ((tiny,TINY_SHA),(qwen,QWEN_SHA)):
        with file.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==sha
    with tempfile.TemporaryDirectory(prefix="altra-lifecycle-") as d:
        root=Path(d);cat=root/"catalog";call(binary,"catalog-init",cat)
        # Keep user originals read-only; stale replacement uses disposable file.
        witness=root/"tiny.gguf";shutil.copyfile(tiny,witness)
        call(binary,"catalog-add-reference",cat,"tiny",witness,TINY_SHA)
        call(binary,"catalog-add-reference",cat,"qwen",qwen,QWEN_SHA)
        s=Service(binary,cat,"tiny",1500,"lazy")
        try:
            assert s.status()["status"]=="unloaded" and not s.maps_contains(witness)
            assert s.props()["state"]=="unloaded" and s.props()["live"] and not s.props()["ready"]
            assert s.listed()==[]
            assert s.req("/props/status",auth=False)[0]==401 and s.req("/v1/models",auth=False)[0]==401
            assert s.req("/altra/v1/generate",{"model":"qwen","input_ids":[1],"max_tokens":3})[0]==404
            assert s.status()["load_count"]==0 and s.status()["generation_dispatches"]==0
            assert s.req("/altra/v1/lifecycle/load",{},auth=False)[0]==401
            assert s.status()["load_count"]==0
            assert s.req("/altra/v1/models")[1]["models"]==[]
            assert s.req("/altra/v1/capabilities")[1]["raw_tokens_only"] is True
            assert s.req("/altra/v1/lifecycle/load",raw_body=b"{ }")[0]==400
            for path in ("/altra/v1/tokenize","/altra/v1/apply-template","/v1/completions"):
                assert s.req(path,{})[0]==404
            assert s.req("/altra/v1/lifecycle/load",{"path":"/forbidden"})[0]==400
            n,r=s.req("/altra/v1/generate",{"model":"tiny","input_ids":[1],"max_tokens":3})
            assert n==503 and r["status"]=="loading"
            ready,_=s.ready();assert ready["load_count"]==1 and s.maps_contains(witness) and ready["mapped_model_bytes"]==witness.stat().st_size
            assert s.props()["ready"] and s.props()["expected_model_sha256"]==TINY_SHA
            listed=s.listed();assert len(listed)==1 and listed[0]["id"]=="tiny"
            assert abs(listed[0]["created"]-int(time.time()))<120
            before=s.status()["generation_dispatches"]
            assert s.req("/altra/v1/generate",{"model":"qwen","input_ids":[1],"max_tokens":3})[0]==404
            assert s.req("/altra/v1/generate",{"model":True,"input_ids":[1],"max_tokens":3})[0]==400
            assert s.req("/altra/v1/generate",raw_body=b'{"model":"tiny","model":"tiny","input_ids":[1],"max_tokens":3}')[0]==400
            assert s.status()["generation_dispatches"]==before
            seq=[]
            for ids,expected in [([1],[9038,2501,263]),([306,1724],[526,366,2599]),([1],[9038,2501,263])]:
                n,row=s.req("/altra/v1/generate",{"model":"tiny","input_ids":ids,"max_tokens":3})
                assert n==200 and row["token_ids"]==expected,(n,row)
                seq.append(row["token_ids"])
            assert s.status()["load_count"]==1
            n,r=s.req("/altra/v1/lifecycle/unload",{})
            assert n==200 and r["status"]=="unloading" and r["mapped_model_bytes"] is None
            unloaded=s.status()
            assert unloaded["status"]=="unloaded" and unloaded["mapped_model_bytes"]==0 and unloaded["release_count"]==1 and not s.maps_contains(witness)
            assert s.props()["state"]=="unloaded" and s.listed()==[]
            assert unloaded["last_released_mapping_bytes"]==witness.stat().st_size and unloaded["last_released_workspace_reservation_bytes"]>0
            assert s.req("/altra/v1/lifecycle/load",{})[0]==200
            ready,_=s.ready();assert ready["load_count"]==2 and s.maps_contains(witness)
            # Status polling must not postpone the idle eviction.
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                row=s.props()["lifecycle"]
                if row["status"]=="unloaded":break
                s.listed()
                time.sleep(.08)
            assert row["status"]=="unloaded" and row["last_transition"]=="idle-ttl" and row["release_count"]==2 and not s.maps_contains(witness)
            assert s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3})[0]==503
            ready,_=s.ready();assert ready["load_count"]==3
            n,r=s.req("/altra/v1/generate",{"input_ids":[1],"max_tokens":3});assert n==200 and r["token_ids"]==seq[0]
            changed=root/"replacement.gguf";shutil.copyfile(witness,changed)
            with changed.open("r+b") as f:f.write(b"BAD!")
            os.replace(changed,witness)
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                row=s.status()
                if row["status"]=="faulted":break
                time.sleep(.03)
            assert row["status"]=="faulted" and row["release_count"]==3 and not s.maps_contains(witness)
            assert s.props()["state"]=="faulted" and s.props()["live"] and not s.props()["ready"] and s.listed()==[]
            assert s.req("/altra/v1/lifecycle/load",{})[0]==200
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                row=s.status()
                if row["status"]=="faulted":break
                time.sleep(.03)
            assert row["status"]=="faulted" and row["load_count"]==3
        finally:s.close()
        # Startup load with a real 675 MB official Qwen file makes observable
        # concurrent loading readiness meaningful; no fixture delay.
        q=Service(binary,cat,"qwen",3000,"startup")
        try:
            loading=q.props();assert loading["state"]=="loading" and loading["live"] and not loading["ready"]
            assert q.listed()==[]
            assert q.req("/altra/v1/generate",{"model":"tiny","input_ids":[9707],"max_tokens":3})[0]==404
            ready,saw_loading=q.ready(True)
            assert saw_loading,"Did not observe actual loading readiness"
            assert ready["load_count"]==1 and q.maps_contains(qwen)
            assert q.props()["ready"] and q.props()["expected_model_sha256"]==QWEN_SHA
            assert q.listed()[0]["id"]=="qwen"
            assert q.req("/altra/v1/generate",{"model":"tiny","input_ids":[9707],"max_tokens":3})[0]==404
            assert q.status()["generation_dispatches"]==0
            for ids,expected in [([9707],[271,40,1079]),([16,488,220,16,284],[220,17,198]),([9707],[271,40,1079])]:
                n,row=q.req("/altra/v1/generate",{"model":"qwen","input_ids":ids,"max_tokens":3})
                assert n==200 and row["token_ids"]==expected,(n,row)
            assert q.status()["load_count"]==1
            assert q.req("/altra/v1/lifecycle/unload",{})[0]==200
            row=q.status()
            assert row["release_count"]==1 and not q.maps_contains(qwen) and row["last_released_mapping_bytes"]==qwen.stat().st_size
            assert row["actual_os_rss_reclaimed_bytes"] is None
            assert q.req("/altra/v1/lifecycle/stop",{})[0]==503
            assert q.req("/altra/v1/lifecycle/drain",{},auth=False)[0]==401
            assert q.req("/altra/v1/lifecycle/drain",raw_body=b"{ }")[0]==400
            assert q.req("/altra/v1/lifecycle/stop",raw_body=b"{ }")[0]==400
            n,drained=q.req("/altra/v1/lifecycle/drain",{})
            assert n==200 and drained["status"]=="drained" and drained["drain_latched"] and not drained["admission_open"]
            assert q.props()["state"]=="drained" and q.props()["live"] and not q.props()["ready"] and q.listed()==[]
            assert q.req("/altra/v1/lifecycle/load",{})[0]==503
            assert q.req("/altra/v1/generate",{"model":"tiny","input_ids":[9707],"max_tokens":3})[0]==404
            assert q.req("/altra/v1/generate",{"input_ids":[9707],"max_tokens":3})[0]==503
            n,stopping=q.req("/altra/v1/lifecycle/stop",{})
            assert n==200 and stopping["status"]=="stopping" and q.child.wait(timeout=5)==0
        finally:q.close()
    return {"schema":1,"wire_schema":"1.3.0","source_exact_routes":declared,"schema_validated_responses":s.validated_responses+q.validated_responses,"actual_model_sha256":[TINY_SHA,QWEN_SHA],"lazy_startup_both_observed":True,"loading_health_503_observed":True,
            "tiny_same_mapping_three_requests":True,"qwen_same_mapping_three_requests":True,"A_B_A_exact":True,
            "explicit_unload_reclaimed_mapping_and_reservation":True,"ttl_eviction_with_status_polling":True,"actual_proc_mapping_absence_after_release":True,
            "props_live_ready_identity_and_model_list":True,"selected_alias_wrong_rejected_before_load_and_dispatch":True,"props_polling_preserves_ttl":True,"lazy_reload_exact":True,"stale_source_refused":True,"private_auth_and_arbitrary_path_refused":True,"no_os_rss_claim":True}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("binary");p.add_argument("tiny");p.add_argument("qwen");a=p.parse_args()
    print(json.dumps(verify(a.binary,a.tiny,a.qwen),sort_keys=True,indent=2))
