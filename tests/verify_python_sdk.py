#!/usr/bin/env python3
"""Actual wheel consumer; tests native process and authenticated loopback."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading
import os
from pathlib import Path
import re
import secrets
import select
import subprocess
from altra_client import AltraError, LocalEngine, LoopbackClient, __version__

p=argparse.ArgumentParser()
p.add_argument("binary",type=Path);p.add_argument("model",type=Path);a=p.parse_args()
binary=a.binary.resolve();model=a.model.resolve()
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
local=LocalEngine(binary)
assert __version__=="0.0.2" and "ALTRA" in local.version().upper()
assert local.negotiate()["schema"]==1
try: local.negotiate(major=2)
except AltraError: pass
else: raise AssertionError("unsupported CLI major accepted")
ids=local.tokenize(model,"Once upon")
assert local.token_count(model,"Once upon")==len(ids)
assert local.tokenizer_info(model)["vocab_size"]==32000
expected=[263,931,29892,727,471,263,2217,7826]
assert local.generate_ids(model,[1,9038,2501],max_tokens=8,sha256=SHA)==expected
try: local.generate_ids(model,[1],max_tokens=1,sha256="0"*64)
except AltraError: pass
else: raise AssertionError("bad identity not refused")
key=secrets.token_hex(32)
env=dict(os.environ,ALTRA_HTTP_TOKEN=key)
server=subprocess.Popen([binary,"serve-local",str(model),"0","7"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
try:
    ready,_,_=select.select([server.stderr],[],[],30)
    assert ready,"Native service startup timed out"
    line=server.stderr.readline().decode()
    m=re.search(r"127\.0\.0\.1:(\d+)",line)
    assert m,line
    client=LoopbackClient(int(m[1]),key)
    cap=client.negotiate()
    assert cap["protocol"]=="altra-native-http-v1" and cap["openai_completions_subset"] is True
    try: client.negotiate(major=2)
    except AltraError: pass
    else: raise AssertionError("unsupported HTTP major accepted")
    assert client.health()["status"]=="ready"
    model_id=client.models()["data"][0]["id"]
    raw=client.generate_ids([1,9038,2501],max_tokens=8)
    assert raw["token_ids"]==expected
    output=client.completion(model_id,"Once upon",max_tokens=8)
    expected_text=local.detokenize(model,local.generate_ids(model,ids,max_tokens=8)).decode()
    assert output["choices"][0]["text"]==expected_text
    events=list(client.stream_completion(model_id,"Once upon",max_tokens=8))
    assert "".join(x["choices"][0]["text"] for x in events)==expected_text
    assert events[-1]["choices"][0]["finish_reason"] in ("stop","length")
    try: LoopbackClient(int(m[1]),"0"*64).models()
    except AltraError as e: assert e.status==401
    else: raise AssertionError("bad bearer accepted")
    out,err=server.communicate(timeout=15)
    assert server.returncode==0 and not out and key.encode() not in err
finally:
    if server.poll() is None: server.kill();server.wait()
# Independent protocol peer: a real loopback response advertises an
# incompatible future major. No inference route is invoked or retried.
seen=[]
class IncompatiblePeer(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_GET(self):
        seen.append(self.path)
        assert self.headers["Authorization"]=="Bearer "+key
        body=json.dumps({"schema":2,"protocol":"altra-native-http-v2",
                         "network_fallback":False,"loopback_only":True}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)));self.end_headers()
        self.wfile.write(body)
    def do_POST(self):
        seen.append(self.path);self.send_error(400)
with HTTPServer(("127.0.0.1",0),IncompatiblePeer) as peer:
    thread=threading.Thread(target=peer.handle_request,daemon=True)
    thread.start()
    try: LoopbackClient(peer.server_port,key).negotiate()
    except AltraError as e: assert "Incompatible" in str(e)
    else: raise AssertionError("incompatible peer accepted")
    thread.join(5)
    assert not thread.is_alive() and seen==["/altra/v1/capabilities"]
print("Installed pure Python SDK wheel passed actual local CLI, token APIs, strict digest, authenticated native HTTP, text/SSE parity and future-major refusal.")
