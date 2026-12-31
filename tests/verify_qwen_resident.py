#!/usr/bin/env python3
"""Actual pinned Qwen raw service safety and cross-request state isolation."""
import argparse,json,os,re,secrets,subprocess,tempfile,time,urllib.request,urllib.error
from pathlib import Path
from qualify_llama_server import request
from qualify_resident_cpu import QWEN_SHA
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--altra",type=Path,required=True);ap.add_argument("--model",type=Path,required=True);ap.add_argument("--wrong-model",type=Path,required=True);a=ap.parse_args()
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    base=[str(a.altra),"serve-local-qwen"]
    for argv,e in ((base+[str(a.wrong_model),"0","1"],env),(base+[str(a.model),"65536","1"],env),(base+[str(a.model),"0","0"],env),(base+[str(a.model),"0","1"],{**env,"ALTRA_HTTP_TOKEN":""})):
        out=subprocess.run(argv,env=e,capture_output=True,timeout=60)
        assert out.returncode!=0 and b"local HTTP ready" not in out.stderr and key.encode() not in out.stderr
    with tempfile.TemporaryFile() as log:
        child=subprocess.Popen(base+[str(a.model),"0","3"],env=env,stdout=log,stderr=log)
        try:
            port=None;deadline=time.monotonic()+90
            while time.monotonic()<deadline:
                if child.poll() is not None:raise RuntimeError("startup refusal")
                log.seek(0);m=re.search(rb"127\.0\.0\.1:(\d+); bearer required",log.read())
                if m:port=int(m.group(1));break
                time.sleep(.03)
            assert port
            op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            results=[]
            for ids,expected in (([9707],[271,40,1079]),([16,488,220,16,284],[220,17,198]),([9707],[271,40,1079])):
                r=request(op,f"http://127.0.0.1:{port}/altra/v1/generate",key,{"input_ids":ids,"max_tokens":3},timeout=45)
                assert r=={"schema":1,"model":"qwen25-pinned-q8","sha256":QWEN_SHA,"token_ids":expected,"finish_reason":"length"},r
                results.append(r["token_ids"])
            assert child.wait(timeout=10)==0
            assert results[0]==results[2]!=results[1]
        finally:
            if child.poll() is None:child.kill();child.wait()
    print(json.dumps({"status":"passed","startup_refusals":4,"isolated_A_B_A_tokens":results,"no_hidden_KV":True}))
if __name__=="__main__":main()
