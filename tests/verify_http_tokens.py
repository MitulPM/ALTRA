#!/usr/bin/env python3
"""Actual native authenticated token/template routes through installed Python wheel."""
import argparse,hashlib,http.client,json,os,re,secrets,subprocess,tempfile,time
from pathlib import Path
from altra_client import AltraError,LocalEngine,LoopbackClient
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
def run(binary,model,profile,checksum):
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==checksum
    cli=LocalEngine(binary);key=secrets.token_hex(32)
    cmd="serve-local" if profile=="tiny" else "serve-local-qwen"
    with tempfile.TemporaryFile() as log:
        p=subprocess.Popen([str(binary),cmd,str(model),"0","24"],stdout=log,stderr=log,env={**os.environ,"ALTRA_HTTP_TOKEN":key})
        try:
            port=None;deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                if p.poll() is not None:raise AssertionError("service exited before ready")
                log.seek(0);m=re.search(rb"127\.0\.0\.1:(\d+); bearer required",log.read())
                if m:port=int(m.group(1));break
                time.sleep(.03)
            assert port
            client=LoopbackClient(port,key)
            n=0
            def counted(fn,*args,**kw):
                nonlocal n
                n+=1;return fn(*args,**kw)
            def refuse(fn,status,*args,**kw):
                try:counted(fn,*args,**kw)
                except AltraError as e:assert e.status==status,(e.status,status)
                else:raise AssertionError("unsupported request accepted")
            caps=counted(client.negotiate)
            assert caps["tokenizer_routes"] is True and caps["apply_template"] is (profile=="qwen")
            for text in ("Hello"," café 🌍"):
                if profile=="tiny":expected=cli.tokenize(model,text)
                else:expected=cli.tokenize_qwen(model,text)
                actual=counted(client.tokenize,text)
                assert actual["token_ids"]==expected and actual["count"]==len(expected)
                assert counted(client.token_count,text)["count"]==len(expected)
                no_bos=expected[1:] if profile=="tiny" else cli.tokenize_qwen(model,text,bos="no-bos")
                assert counted(client.tokenize,text,bos="no-bos")["token_ids"]==no_bos
                raw=cli.detokenize(model,expected) if profile=="tiny" else cli.detokenize_qwen(model,expected)
                decoded=counted(client.detokenize,expected)
                assert bytes.fromhex(decoded["bytes_hex"])==raw
                assert decoded["text"]==raw.decode("utf-8")
            # Byte-fallback fragment for Tiny: exact raw byte, null safe text.
            if profile=="tiny":
                assert counted(client.detokenize,[3+0xF0])=={"schema":1,"bytes_hex":"f0","text":None}
                refuse(client.detokenize,400,[1],include_special=True)
                refuse(client.apply_template,404,[{"role":"user","content":"Hello"}],add_generation_prompt=True)
            else:
                bos=cli.tokenize_qwen(model,"Hello",bos="bos")
                assert counted(client.tokenize,"Hello",bos="bos")["token_ids"]==bos
                raw=cli.detokenize_qwen(model,[151643],include_special=True)
                assert bytes.fromhex(counted(client.detokenize,[151643],include_special=True)["bytes_hex"])==raw
                rows=[{"role":"user","content":"Hello!"}]
                response=counted(client.apply_template,rows,add_generation_prompt=True)
                assert response["text"]==cli.apply_template_qwen(model,rows,add_generation_prompt=True)
                assert response["token_ids"]==cli.apply_template_qwen(model,rows,add_generation_prompt=True,token_ids=True)
                assert response["template_sha256"]=="d5495a1e5db0611132a97e46a65dbb64a642a499421228b9c8b93229097fa9a4"
                refuse(client.apply_template,400,[{"role":"user","content":"<|im_start|>"}],add_generation_prompt=True)
                refuse(client.tokenize,400,"<|im_start|>")
            refuse(client.detokenize,400,[32000 if profile=="tiny" else 151936])
            refuse(LoopbackClient(port,"0"*64).tokenize,401,"Hello")
            # Raw duplicate JSON keys must fail server-side before engine work.
            c=http.client.HTTPConnection("127.0.0.1",port,timeout=30)
            c.request("POST","/altra/v1/tokenize",'{"text":"a","text":"b"}',{"Authorization":"Bearer "+key,"Content-Type":"application/json"})
            resp=c.getresponse();resp.read();assert resp.status==400;c.close();n+=1
            while n<24:assert counted(client.health)["status"]=="ready"
            assert p.wait(timeout=15)==0
            log.seek(0);assert key.encode() not in log.read()
            return {"profile":profile,"requests":n,"exact_cli_sdk_http_token_count_decode":True,"bos_policy":True,
                "plain_template":profile=="qwen","special_include":profile=="qwen","auth_and_duplicate_refusal":True,
                "non_utf8_exact_bytes":profile=="tiny","input_artifact_sha256":checksum}
        finally:
            if p.poll() is None:p.kill();p.wait()
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--altra",type=Path,required=True)
    a.add_argument("--tiny",type=Path);a.add_argument("--qwen",type=Path)
    x=a.parse_args();assert x.tiny or x.qwen
    proofs=[]
    if x.tiny:proofs.append(run(x.altra.resolve(),x.tiny.resolve(),"tiny",TINY))
    if x.qwen:proofs.append(run(x.altra.resolve(),x.qwen.resolve(),"qwen",QWEN))
    print(json.dumps({"schema":1,"proofs":proofs}))
