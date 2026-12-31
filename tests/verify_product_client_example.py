#!/usr/bin/env python3
"""Actual example executed through separate SDK source/installed target and native loopback."""
import argparse, hashlib, json, os, re, secrets, select, subprocess, sys
from pathlib import Path

SHA="cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433"
ROOT=Path(__file__).resolve().parents[1]
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(b,m,sdk,wheel):
    assert digest(m/"model.safetensors")==SHA
    assert wheel.name.startswith("altra_client-0.0.2-")
    import zipfile
    with zipfile.ZipFile(wheel) as z:
        for name in ("altra_client/__init__.py","altra_client/client.py"):
            assert z.read(name)==(sdk/name).read_bytes()
    bearer=secrets.token_hex(32)
    env={**os.environ,"PYTHONPATH":str(sdk),"PYTHONDONTWRITEBYTECODE":"1","ALTRA_HTTP_TOKEN":bearer}
    req={"query":"cat sleeping","documents":[{"id":"pet","text":"a cat sleeping on a sofa"},{"id":"car","text":"a car driving on a highway"},{"id":"boat","text":"a boat on a blue lake"}],"top_n":2}
    raw=json.dumps(req).encode()
    def invoke(*args,data=raw,ok=True,token=bearer):
        r=subprocess.run([sys.executable,str(ROOT/"examples/local_document_search.py"),*map(str,args)],input=data,capture_output=True,timeout=120,env={**env,"ALTRA_HTTP_TOKEN":token})
        assert (r.returncode==0)==ok and bearer.encode() not in r.stderr
        if ok:return json.loads(r.stdout)
        assert not r.stdout and r.returncode==2
    direct=invoke("--binary",b,"--bundle",m)
    assert direct["model_sha256"]==SHA and direct["results"][0]["id"]=="pet" and not direct["calibrated_relevance"]
    original=bytes(raw)
    p=subprocess.Popen([str(b),"serve-local-minilm",str(m),SHA,"0","8"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        assert select.select([p.stderr],[],[],90)[0]
        line=p.stderr.readline().decode();match=re.search(r"127\.0\.0\.1:(\d+)",line);assert match,line
        port=int(match.group(1));http=invoke("--port",port);assert http==direct
        invoke("--port",port,token="0"*64,ok=False)
        bad=dict(req,documents=[req["documents"][0],dict(req["documents"][0])])
        invoke("--port",port,data=json.dumps(bad).encode(),ok=False)
        invoke("--binary",b,"--bundle",m,data=b'{"query":"x","query":"y","documents":[],"top_n":1}',ok=False)
        invoke("--binary",b,"--bundle",m,data=b' '*65537,ok=False)
        invoke("--port",port,data=json.dumps(dict(req,top_n=0)).encode(),ok=False)
    finally:
        p.terminate()
        try:o,e=p.communicate(timeout=10)
        except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
        assert bearer.encode() not in e
    assert raw==original and digest(m/"model.safetensors")==SHA
    return dict(schema=1,binary_sha256=digest(b),example_sha256=digest(ROOT/"examples/local_document_search.py"),model_sha256=SHA,installed_sdk_wheel_sha256=digest(wheel),
        actual_local_sdk_and_authenticated_http_equal=True,actual_top_ids=[r["id"] for r in direct["results"]],
        refusals=5,input_and_model_unchanged=True,remote_fallback=False,named_gui_qualified=False,calibrated_relevance=False)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--minilm",type=Path,required=True);p.add_argument("--sdk",type=Path,required=True);p.add_argument("--wheel",type=Path,required=True);a=p.parse_args()
    print(json.dumps(run(a.binary.resolve(),a.minilm.resolve(),a.sdk.resolve(),a.wheel.resolve()),sort_keys=True))
