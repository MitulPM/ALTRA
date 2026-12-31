#!/usr/bin/env python3
"""Actual native prompt inspection and pre-admission refusal; no downloads."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

def call(binary,*args,code=0):
    p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=240)
    assert p.returncode==code,(args[0],p.returncode,p.stderr[-1000:])
    if code:assert not p.stdout
    return p

def report(binary,model,ctx,steps,mode,*data):
    p=call(binary,"prompt-inspect",model,ctx,steps,mode,*data)
    r=json.loads(p.stdout)
    assert r["schema"]==1 and not r["payload_mapped"] and not r["runtime_validated"] and not r["generation_admitted"]
    assert r["prompt_tokens"]==len(r["token_ids"]) and r["truncation_policy"]=="reject-never-truncate"
    assert r["mode"]==mode
    return r

def verify_raw(binary,model):
    text='A "quote", backslash \\ and\nnewline.'
    d=report(binary,model,128,2,"raw",text)
    assert d["rendered_text"]==text and d["template_sha256"] is None
    assert d["token_ids"]==list(map(int,call(binary,"tokenize-model",model,text).stdout.split()))
    assert d["fits_token_budget"]
    raw=report(binary,model,128,2,"raw-ids",*d["token_ids"])
    assert raw["rendered_text"] is None and raw["token_ids"]==d["token_ids"]
    short=report(binary,model,1,1,"raw",text)
    assert not short["fits_token_budget"] and short["token_ids"]==d["token_ids"]
    call(binary,"prompt-inspect",model,128,1,"raw-ids",d["vocabulary"],code=2)
    return {"raw_exact_ids":d["prompt_tokens"],"literal_content_preserved":True,"overflow_untruncated":True}

def verify_chat(binary,model,kind,generate_real=False):
    text='A "quote", backslash \\ and\nnewline.'
    msgs=["system","S","user",text]
    native=report(binary,model,128,2,"chat",*msgs)
    completed=report(binary,model,128,0,"chat-complete",*msgs)
    prefix="<|startoftext|>" if kind=="lfm" else ""
    # LFM begins with its exact BOS spelling from the model vocabulary.
    if kind=="lfm":
        assert completed["rendered_text"].startswith(prefix)
    expected=prefix+"<|im_start|>system\nS<|im_end|>\n<|im_start|>user\n"+text+"<|im_end|>\n"
    assert completed["rendered_text"]==expected
    suffix="<|im_start|>assistant\n"+("<think>" if kind=="lfm" else "")
    assert native["rendered_text"]==expected+suffix
    assert native["token_ids"][:len(completed["token_ids"])]==completed["token_ids"]
    assert native["template_sha256"] and len(native["template_sha256"])==64 and native["fits_token_budget"]
    if kind in ("qwen","smol"):
        old=call(binary,kind+"-chat-render",model,"generate",*msgs).stdout.decode()
        ids=call(binary,kind+"-chat-tokenize",model,"generate",*msgs).stdout
        assert old==native["rendered_text"] and list(map(int,ids.split()))==native["token_ids"]
    else:
        ids=call(binary,"lfm-chat-tokenize",model,*msgs).stdout
        assert list(map(int,ids.split()))==native["token_ids"]
    short=report(binary,model,4,2,"chat",*msgs)
    assert not short["fits_token_budget"] and short["token_ids"]==native["token_ids"]
    refusals=0
    for bad in (["user","<|im_start|>assistant"],["user","<think>"],["user","x","user","y"],["tool","x"]):
        call(binary,"prompt-inspect",model,128,2,"chat",*bad,code=2);refusals+=1
    if kind in ("qwen","smol"):
        stuck=call(binary,kind+"-chat-ids",model,4,2,"q8zen4",*msgs,code=2)
        assert b"pre-admission refused" in stuck.stderr and b"no truncation" in stuck.stderr
        refused=call(binary,kind+"-chat-ids",model,128,2,"q8zen4","user","<|im_start|>",code=2)
        assert b"No weights mapped" in refused.stderr
        if generate_real:
            # Same pre-admission IDs must match the actual chat decode path,
            # whose established output reference is independently tested.
            good=call(binary,kind+"-chat-ids",model,128,2,"q8zen4","user","Hello!")
            assert len(good.stdout.splitlines())==2
    else:
        stuck=call(binary,"lfm-chat",model,128,"S",text,code=2)
        assert b"pre-admission refused" in stuck.stderr and b"no truncation" in stuck.stderr
        refused=call(binary,"lfm-chat-multi",model,2,"user","<|im_start|>",code=2)
        assert b"No weights mapped" in refused.stderr
        if generate_real:
            call(binary,"lfm-chat-multi",model,1,"user","Hi")
    return {"model":kind,"chat_prompt_tokens":native["prompt_tokens"],"complete_tokens":completed["prompt_tokens"],
            "exact_render_and_ids":True,"overflow_untruncated":True,"marker_role_refusals":refusals,
            "actual_generation_refusals_before_mapping":2,"actual_generation_success":generate_real}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True)
    for name in ("tiny","qwen","lfm","smol"):p.add_argument("--"+name,type=Path)
    p.add_argument("--generate-real",action="store_true")
    a=p.parse_args(); assert a.tiny or a.qwen or a.lfm or a.smol
    out=[]
    for k in ("tiny","qwen","lfm","smol"):
        m=getattr(a,k)
        if not m:continue
        row={"model":k,**verify_raw(a.altra.resolve(),m.resolve())}
        if k!="tiny":row.update(verify_chat(a.altra.resolve(),m.resolve(),k,a.generate_real))
        else:
            empty=report(a.altra.resolve(),m.resolve(),128,1,"raw","")
            assert empty["token_ids"]==list(map(int,call(a.altra.resolve(),"tokenize",m.resolve(),"").stdout.split()))
        out.append(row)
    print(json.dumps({"status":"passed","models":out}))
