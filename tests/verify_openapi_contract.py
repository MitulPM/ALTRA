#!/usr/bin/env python3
"""Offline route/schema audit plus actual fixed-artifact service checks."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import select
import subprocess

DOC = Path(__file__).resolve().parents[1] / "docs/openapi-v1.json"
SPEC = json.loads(DOC.read_bytes())
EXPECTED = {
    "tiny": ("serve-local", "tinystories-llama-reference", 32000, "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6", [1]),
    "qwen": ("serve-local-qwen", "qwen25-pinned-q8", 151936, "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e", [9707]),
    "moe": ("serve-local-moe-compat", "lfm2-moe-pinned-q8", 65536, "3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20", [1]),
}
def valid(data, schema):
    """Strict interpreter of the limited JSON Schema keywords in this file."""
    if "$ref" in schema:
        assert schema["$ref"].startswith("#/components/schemas/")
        return valid(data, SPEC["components"]["schemas"][schema["$ref"].split("/")[-1]])
    if "oneOf" in schema:
        return sum(valid(data,x) for x in schema["oneOf"]) == 1
    supported={"type","const","enum","minimum","maximum","minItems","maxItems","items","required","properties","additionalProperties","pattern","maxLength","default","description","not"}
    assert not set(schema)-supported, set(schema)-supported
    if "not" in schema and valid(data,schema["not"]):return False
    def equal(a,b):
        return (type(a)==type(b) or (type(a) in (int,float) and type(b) in (int,float))) and a==b
    if "const" in schema and not equal(data,schema["const"]):return False
    if "enum" in schema and not any(equal(data,x) for x in schema["enum"]):return False
    if "type" in schema:
        types=schema["type"] if isinstance(schema["type"],list) else [schema["type"]]
        kind={dict:"object",list:"array",str:"string",int:"integer",bool:"boolean",type(None):"null",float:"number"}.get(type(data))
        if kind not in types:return False
    if type(data)==dict:
        props=schema.get("properties",{})
        if any(x not in data for x in schema.get("required",[])):return False
        if schema.get("additionalProperties") is False and not set(data)<=set(props):return False
        if any(not valid(v,props[k]) for k,v in data.items() if k in props):return False
    if type(data)==int:
        if data<schema.get("minimum",data) or data>schema.get("maximum",data):return False
    if type(data)==list:
        if not schema.get("minItems",0)<=len(data)<=schema.get("maxItems",len(data)):return False
        if "items" in schema and not all(valid(x,schema["items"]) for x in data):return False
    if type(data)==str:
        if "pattern" in schema and re.search(schema["pattern"],data) is None:return False
        if len(data)>schema.get("maxLength",len(data)):return False
    return True

def audit():
    assert SPEC["openapi"]=="3.1.0" and SPEC["info"]["version"]=="1.0.0"
    assert set(SPEC["paths"])=={"/health","/altra/v1/models","/altra/v1/capabilities","/altra/v1/generate","/v1/models","/v1/completions","/altra/v1/tokenize","/altra/v1/token-count","/altra/v1/detokenize","/altra/v1/apply-template"}
    root=DOC.parent.parent
    routes=re.findall(r'"(GET|POST) (/[\w/-]+) HTTP/1\.1"=>\.Some', (root/"src/local_http.blood").read_text())
    declared={(m.upper(),p) for p,o in SPEC["paths"].items() for m in o}
    assert declared==set(routes), (declared,routes)
    assert SPEC["security"]==[{"localBearer":[]}]
    assert not any(SPEC["x-altra-optional-protocols"].values())
    for mid,(_,model_id,vocab,_,_) in EXPECTED.items():
        schema=SPEC["paths"]["/altra/v1/generate"]["post"]["x-altra-profile-schemas"][model_id]
        assert valid({"input_ids":[vocab-1],"max_tokens":16},schema)
        for data in ({"input_ids":[vocab],"max_tokens":1},{"input_ids":[],"max_tokens":1},{"input_ids":[True],"max_tokens":1},{"input_ids":[1],"max_tokens":17},{"input_ids":[1],"max_tokens":1,"unknown":1}):
            assert not valid(data,schema),data
    # Independently validate schema syntax when jsonschema is already installed.
    try:import jsonschema
    except ImportError:pass
    else:
        for s in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(s)
    return len(declared)

def check(binary,artifact,profile):
    cmd,mid,vocab,sha,prompt=EXPECTED[profile]
    with artifact.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==sha
    key=secrets.token_hex(32)
    # Include environment only for local toolchain dependencies; never log it.
    env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    requests=0
    p=subprocess.Popen([str(binary),cmd,str(artifact),"0","24"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    def request(path,method="GET",payload=None,status=200,auth=True):
        nonlocal requests
        h={"Authorization":"Bearer "+key} if auth else {}
        body=None
        if payload is not None:h["Content-Type"]="application/json";body=json.dumps(payload).encode()
        c=http.client.HTTPConnection("127.0.0.1",port,timeout=60)
        try:
            c.request(method,path,body=body,headers=h);r=c.getresponse();data=r.read();requests+=1
            assert r.status==status,(path,r.status,status,data)
            content=r.getheader("Content-Type").split(";")[0]
            assert r.getheader("Connection")=="close"
            if path in SPEC["paths"]:
                response=SPEC["paths"][path][method.lower()]["responses"][str(status)]["content"][content]
            else:
                response={"schema":{"$ref":"#/components/schemas/OpenAIError" if path.startswith("/v1/") else "#/components/schemas/NativeError"}}
            if content=="application/json":
                result=json.loads(data);assert valid(result,response["schema"]),(path,result,response)
                if status==401:assert r.getheader("WWW-Authenticate")=="Bearer"
                return result
            assert content=="text/event-stream"
            events=data.decode().split("\n\n");assert events[-1]=="" and events[-2]=="data: [DONE]"
            frames=[json.loads(x[len("data: "):]) for x in events[:-2]]
            assert frames and all(valid(x,response["x-event-payload-schemas"][0]) for x in frames)
            assert frames[-1]["choices"][0]["finish_reason"] in ("stop","length")
            assert frames[-1]["choices"][0]["text"]==""
            assert all(x["choices"][0]["finish_reason"] is None for x in frames[:-1])
            return frames
        finally:c.close()
    try:
        ready,_,_=select.select([p.stderr],[],[],180);assert ready,"startup timeout"
        while True:
            line=p.stderr.readline().decode()
            if not line:raise RuntimeError("service exited before readiness")
            match=re.search(r"http://127\.0\.0\.1:(\d+)",line)
            if match:break
        port=int(match.group(1))
        assert request("/health")["status"]=="ready"
        request("/health",status=401,auth=False)
        models=request("/altra/v1/models")["models"]
        assert models[0]["id"]==mid and models[0]["sha256"]==sha and models[0]["vocabulary"]==vocab
        request("/altra/v1/capabilities")
        native=request("/altra/v1/generate","POST",{"input_ids":prompt,"max_tokens":2})
        assert native["model"]==mid and native["sha256"]==sha
        request("/altra/v1/generate","POST",{"input_ids":[vocab],"max_tokens":1},400)
        request("/altra/v1/generate","POST",{"input_ids":prompt,"max_tokens":17},400)
        if profile=="tiny":
            assert request("/v1/models")["data"][0]["id"]==mid
            completion={"model":mid,"prompt":prompt,"max_tokens":2}
            ordinary=request("/v1/completions","POST",completion)
            chunks=request("/v1/completions","POST",{**completion,"stream":True})
            assert "".join(x["choices"][0]["text"] for x in chunks)==ordinary["choices"][0]["text"]
            request("/v1/completions","POST",{**completion,"temperature":.1},400)
        else:
            request("/v1/models",status=404)
            request("/v1/completions","POST",{"model":mid,"prompt":prompt},404)
        caps=request("/altra/v1/capabilities")
        if profile in ("tiny","qwen"):
            assert caps["tokenizer_routes"] is True
            ids=request("/altra/v1/tokenize","POST",{"text":"Hello","bos":"no-bos"})["token_ids"]
            assert request("/altra/v1/token-count","POST",{"text":"Hello","bos":"no-bos"})["count"]==len(ids)
            decoded=request("/altra/v1/detokenize","POST",{"input_ids":ids})
            assert bytes.fromhex(decoded["bytes_hex"]).decode()==decoded["text"]
            messages={"messages":[{"role":"user","content":"Hello"}],"add_generation_prompt":True}
            request("/altra/v1/apply-template","POST",messages,200 if profile=="qwen" else 404)
        else:
            assert not caps.get("tokenizer_routes",False)
            request("/altra/v1/tokenize","POST",{"text":"Hello"},404)
            request("/altra/v1/apply-template","POST",{"messages":[{"role":"user","content":"Hello"}],"add_generation_prompt":True},404)
        for path in ("/api/generate","/api/v1/generate","/v1/chat/completions","/altra/v1/generate.ndjson"):
            request(path,"POST",{},404)
        # Consume remaining allowed connections to exercise normal closure.
        while requests<24:request("/health")
        out,err=p.communicate(timeout=30)
        assert p.returncode==0 and out==b"" and key.encode() not in err
        print(json.dumps({"profile":profile,"requests":requests,"model":mid,"actual_tokens":native["token_ids"],"wire_schema":"1.0.0","status":"pass"}))
    finally:
        if p.poll() is None:p.kill();p.wait()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--altra",type=Path,required=True)
    for name in EXPECTED:parser.add_argument("--"+name,type=Path)
    a=parser.parse_args()
    print(json.dumps({"declared_routes":audit(),"schema":SPEC["info"]["version"],"route_inventory":"source-exact"}))
    assert any(getattr(a,p) for p in EXPECTED),"at least one actual model required"
    for name in EXPECTED:
        if getattr(a,name):check(a.altra.resolve(),getattr(a,name).resolve(),name)
