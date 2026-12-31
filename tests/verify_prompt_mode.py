#!/usr/bin/env python3
"""Actual explicit prompt intent resolution and ordinary pinned generation."""
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
from verify_special_policy import PINNED
def verify(binary,models):
    records=[]
    def call(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=300)
        assert (r.returncode==0)==ok,(args[:9],r.returncode,r.stdout[:300],r.stderr[-600:])
        if not ok:assert not r.stdout
        return r
    for kind,path in models:
        sha=PINNED[kind]
        with path.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==sha
        def mode(request,action,source,*data,ok=True,ctx=128,n=1,expected=sha):
            return call("prompt-mode",path,expected,request,action,ctx,n,source,*data,ok=ok)
        def inspect(request,source,*data,**kw):
            d=json.loads(mode(request,"inspect",source,*data,**kw).stdout)
            assert d["requested_mode"]==request and d["model_sha256"]==sha
            assert not d["automatic_fallback"] and not d["truncated"]
            return d
        if kind=="coder":
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/"a";s=Path(td)/"b";p.write_text("def add(a,b):\n    return ");s.write_text("\n")
                a=inspect("auto","fim-files",p,s)
                b=inspect("fim","fim-files",p,s)
                old=json.loads(call("qwen-fim-inspect",path,sha,128,p,s).stdout)
                assert a["effective_mode"]==b["effective_mode"]=="fim"
                assert a["token_ids"]==b["token_ids"]==old["token_ids"] and a["rendered_text"]==old["rendered_text"]
                assert a["token_ids"][0]==151659 and a["token_ids"][-1]==151660
                r=json.loads(mode("auto","run","fim-files",p,s).stdout)
                oldr=json.loads(call("qwen-fim",path,sha,128,1,p,s).stdout)
                assert r["token_ids"]==oldr["token_ids"]
                mode("auto","inspect","text","hello",ok=False)
                mode("fim","inspect","fim-files",p,s,ctx=len(a["token_ids"]),ok=False)
                p.write_text("<|fim_prefix|>");mode("auto","inspect","fim-files",p,s,ok=False)
                records.append(dict(profile=kind,auto="fim",native_ids=a["token_ids"],actual_dispatch_match=True))
            continue
        text="Hello"
        a=inspect("auto","text",text);b=inspect("completion","text",text)
        raw=json.loads(call("prompt-inspect",path,128,1,"raw",text).stdout)
        assert b["effective_mode"]=="completion" and b["token_ids"]==raw["token_ids"]
        if kind=="tiny":
            assert a["effective_mode"]=="completion" and a["token_ids"]==b["token_ids"]
            mode("instruction","inspect","text",text,ok=False);mode("chat","inspect","roles","user",text,ok=False)
        else:
            instruction=inspect("instruction","text",text);chat=inspect("auto","roles","user",text)
            old=json.loads(call("prompt-inspect",path,128,1,"chat","user",text).stdout)
            assert a["effective_mode"]==instruction["effective_mode"]=="instruction" and chat["effective_mode"]=="chat"
            assert a["template_sha256"]==chat["template_sha256"]==old["template_sha256"]
            assert a["token_ids"]==instruction["token_ids"]==chat["token_ids"]==old["token_ids"]
            assert a["rendered_text"]==old["rendered_text"]
            assert a["token_ids"]!=b["token_ids"]
            mode("auto","inspect","roles","user","<|im_end|>",ok=False)
        ids=inspect("auto","ids",*b["token_ids"])
        assert ids["effective_mode"]=="completion" and ids["token_ids"]==b["token_ids"]
        arithmetic={"tiny":"scalar","lfm":"compat","smol":"q8zen4","qwen":"q8zen4"}[kind]
        r=mode("auto","run","text",text).stdout
        old=call("generate","--model",path,"--sha256",sha,"--context",128,"--max-tokens",1,"--mode",arithmetic,"--ids",*a["token_ids"]).stdout
        assert r==old and r.strip()
        mode("auto","inspect","text",text,expected="0"*64,ok=False)
        mode("chat","inspect","text",text,ok=False);mode("completion","inspect","roles","user",text,ok=False)
        mode("fim","inspect","fim-files","missing","missing",ok=False)
        records.append(dict(profile=kind,auto=a["effective_mode"],template_sha256=a["template_sha256"],native_ids=a["token_ids"],actual_dispatch_match=True))
    return dict(schema=1,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),profiles=records,filename_inference=False,unsupported_mode_fallback=False)
if __name__=="__main__":print(json.dumps(verify(Path(sys.argv[1]),[(n,Path(p)) for n,p in (x.split("=",1) for x in sys.argv[2:])]),indent=2))
