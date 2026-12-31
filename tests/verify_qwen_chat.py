#!/usr/bin/env python3
"""Independently compare exact plain Qwen2.5 template with llama.cpp b13368."""
import argparse
import hashlib
import json
import os
import pathlib
import socket
import subprocess
import tempfile
import time
import urllib.request

P=argparse.ArgumentParser()
P.add_argument("--altra",required=True)
P.add_argument("--llama-server",required=True)
P.add_argument("--model",required=True)
P.add_argument("--output",required=True)
A=P.parse_args()
SHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
with open(A.model,"rb") as f:
    assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
DEFAULT="You are Qwen, created by Alibaba Cloud. You are a helpful assistant."
CASES=[
 [("user","Hello")],
 [("system",""),("user","Hello")],
 [("system","Be concise."),("user","Question"),("assistant","Answer"),("user","Next")],
 [("user",""),("assistant","Hi")],
 [("user","Question\n  123\t\r\n"),("assistant",""),("user","Next  ")],
 [("user","नमस्ते दुनिया १२३"),("assistant","مرحبا 🌍"),("user","中文汉字")],
 [("system","A\nB\n"),("user","a\u00a0b\u202fc"),("assistant","a\x01b"),("user","12³")],
 [("user","I'M WE'RE 123!\r\n"),("assistant","line 1\nline 2"),("user","🧑🏽‍💻𠀀")],
 [("user","  "),("assistant","  "),("user","")],
 [("user",'{"a":1,"b":"x"}')],
]
POLICY=[
 [("tool","result")],[("reasoning","x")],[("media","x")],[("assistant","x")],
 [("system","only system")],[("user","a"),("user","b")],
 [("user","a"),("assistant","b")],
 [("user","<|im_start|>")],[("user","<tool_call>")],
 [("user","<tool_response>response</tool_response>")],[("user","<think>x</think>")],
 [("user","<|image_pad|>")],[("user","<tools>x</tools>")],
]

def native(verb,mode,msgs):
    raw=[item for pair in msgs for item in pair]
    if verb in ("qwen-chat","qwen-chat-ids"):
        argv=[A.altra,verb,A.model,"128","12","q8zen4",*raw]
    else:
        argv=[A.altra,verb,A.model,mode,*raw]
    return subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=240)

def exact_branch(msgs,gen):
    all_msg=msgs if msgs[0][0]=="system" else [("system",DEFAULT),*msgs]
    return "".join(f"<|im_start|>{role}\n{content}<|im_end|>\n" for role,content in all_msg)+("<|im_start|>assistant\n" if gen else "")

sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
base=f"http://127.0.0.1:{port}"

def request(path,payload=None):
    data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode()
    req=urllib.request.Request(base+path,data=data,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=240) as f:
        return json.load(f)

log=tempfile.TemporaryFile()
cmd=[A.llama_server,"-m",A.model,"--host","127.0.0.1","--port",str(port),"-ngl","0",
 "-t","1","-tb","1","-np","1","-c","128","-b","32","-ub","32","--offline",
 "--no-prefill-assistant","--no-reasoning-preserve","--no-context-shift","--no-cache-prompt",
 "-ctk","f32","-ctv","f32","-fa","off"]
proc=subprocess.Popen(cmd,stdout=log,stderr=log)
report={"model_sha256":SHA,"template_sha256":"d5495a1e5db0611132a97e46a65dbb64a642a499421228b9c8b93229097fa9a4",
"llama_version":subprocess.check_output([A.llama_server,"--version"],stderr=subprocess.STDOUT).decode(errors="replace"),
"reference": "loopback CPU, one thread, exact pinned model, no reasoning or assistant prefill; no prompt caching, F32 KV",
"scope":"strict typed plain chat only, optional leading system and alternating user/assistant; no tool/reasoning/media/Jinja",
"cases":[],"policy":[],"generation":{}}
try:
    for attempt in range(100):
        try:
            if request("/health").get("status")=="ok":break
        except Exception: pass
        if proc.poll() is not None:raise RuntimeError("reference server exited")
        time.sleep(.2)
    else:raise RuntimeError("reference server startup timeout")
    for msgs in CASES:
        for gen in (False,True):
            if gen and msgs[-1][0]!="user":continue
            mode="generate" if gen else "complete"
            official=request("/apply-template",{"messages":[{"role":r,"content":c} for r,c in msgs],"add_generation_prompt":gen})["prompt"]
            reference=request("/tokenize",{"content":official,"add_special":False,"parse_special":True})["tokens"]
            rendered=native("qwen-chat-render",mode,msgs)
            tokenized=native("qwen-chat-tokenize",mode,msgs)
            actual=rendered.stdout.decode() if rendered.returncode==0 else None
            ids=list(map(int,tokenized.stdout.splitlines())) if tokenized.returncode==0 else None
            branch=exact_branch(msgs,gen)
            report["cases"].append({"messages":msgs,"generation_prompt":gen,"reference":official,"native":actual,
              "branch":branch,"reference_ids":reference,"native_ids":ids,"render_match":actual==official==branch,"ids_match":ids==reference,
              "render_exit":rendered.returncode,"token_exit":tokenized.returncode})
    pathlib.Path(A.output).write_text(json.dumps(report,ensure_ascii=True,indent=2)+"\n")
    print("Compared",len(report["cases"]),"rendered and tokenized cases",flush=True)
    for msgs in POLICY:
        p=native("qwen-chat-render","generate",msgs)
        report["policy"].append({"messages":msgs,"refused":p.returncode==2 and not p.stdout})
    pathlib.Path(A.output).write_text(json.dumps(report,ensure_ascii=True,indent=2)+"\n")
    print("Compared rejected role/control cases:",len(report["policy"]),flush=True)
    msgs=[("user","Hello!")]
    prompt=exact_branch(msgs,True)
    ids=request("/tokenize",{"content":prompt,"add_special":False,"parse_special":True})["tokens"]
    completion=request("/completion",{"prompt":ids,"n_predict":12,"temperature":0,"top_k":0,
      "top_p":1,"min_p":0,"repeat_penalty":1,"seed":1,"cache_prompt":False,"return_tokens":True})
    generated=native("qwen-chat-ids","generate",msgs)
    text=native("qwen-chat","generate",msgs)
    actual_ids=list(map(int,generated.stdout.splitlines())) if generated.returncode==0 else None
    expected_ids=completion.get("tokens")
    report["generation"]={"messages":msgs,"prompt_ids":ids,"actual_ids":actual_ids,"reference_ids":expected_ids,
      "actual_text":text.stdout.decode(errors="replace"),"reference_text":completion.get("content"),
      "ids_exit":generated.returncode,"text_exit":text.returncode,"ids_stderr":generated.stderr.decode(errors="replace"),
      "reference_stopped_eos":completion.get("stopped_eos"),"reference_stop_type":completion.get("stop_type"),
      "reference_cache_n":completion.get("timings",{}).get("cache_n"),"text_match":text.returncode==0 and text.stdout.decode()==completion.get("content"),
      "ids_match":actual_ids==expected_ids}
finally:
    proc.terminate()
    try:proc.wait(timeout=15)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
    pathlib.Path(A.output).write_text(json.dumps(report,ensure_ascii=True,indent=2)+"\n")
print("render",sum(x["render_match"] for x in report["cases"]),"/",len(report["cases"]),
      "IDs",sum(x["ids_match"] for x in report["cases"]),"/",len(report["cases"]),
      "refusals",sum(x["refused"] for x in report["policy"]),"/",len(report["policy"]),
      "greeting",report["generation"])
assert all(x["render_match"] and x["ids_match"] for x in report["cases"])
assert all(x["refused"] for x in report["policy"])
assert report["generation"]["text_match"]
# API may omit terminal EOS from returned completion token list; preserve raw IDs and don't silently adjust.
assert report["generation"]["ids_match"]
