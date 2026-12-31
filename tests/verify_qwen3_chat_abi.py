#!/usr/bin/env python3
"""Independent actual Qwen3 metadata-only chat ABI vs installed native CLI."""
import argparse,ctypes as C,hashlib,json,subprocess,tempfile,threading
from pathlib import Path
U8,U32,U64,SZ=C.c_uint8,C.c_uint32,C.c_uint64,C.c_size_t
SHA="9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
TPL="57f1fd00f0013a2be96aa79b857391f27e23df5b5f847072b524c897e24d0361"
PREFIX_SHA="1f8a364a8f904368255bacc24fd2e2add508fb62f1efdedc56fa79e344065cbc"
PREFIX_BYTES=5951136;MODEL_BYTES=639446688;TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
class Config(C.Structure):
    _fields_=[("size",U32),("version",U32),("max_messages",U32),("max_request_bytes",U32),("max_rendered_bytes",U32),("max_token_count",U32),("flags",U32),("reserved",U32)]
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def compact(v):return json.dumps(v,ensure_ascii=False,separators=(",",":")).encode("utf-8")
def verify(libpath,cli,model,tiny):
    assert model.stat().st_size==MODEL_BYTES and digest(model)==SHA and digest(tiny)==TINY_SHA
    with model.open("rb") as f:prefix=f.read(PREFIX_BYTES)
    assert hashlib.sha256(prefix).hexdigest()==PREFIX_SHA
    lib=C.CDLL(str(libpath));p8,p64=C.POINTER(U8),C.POINTER(U64);B=C.byref
    def bind(name,args,ret=U32):
        f=getattr(lib,"altra_"+name+"_v2");f.argtypes=args;f.restype=ret;return f
    op=bind("chat_template_open",[p8,SZ,p64]);cl=bind("chat_template_close",[U64]);cfg=bind("chat_template_config",[U64,C.POINTER(Config)])
    size=bind("chat_template_metadata_bytes",[],U64);count=bind("chat_template_count",[U64,p8,SZ,p64,p64]);render=bind("chat_template_render",[U64,p8,SZ,p8,SZ,p64,SZ,p64,p64]);cap=bind("capabilities",[],U64)
    mo=bind("model_open",[p8,SZ,p64]);mc=bind("model_close",[U64]);token_count=bind("token_count",[U64,p8,SZ,U32,p64])
    enter=lib.altra_v2_thread_enter;enter.argtypes=[];enter.restype=C.c_int32
    leave=lib.altra_v2_thread_leave;leave.argtypes=[];leave.restype=None
    trap=lib.altra_v2_last_trap_code;trap.argtypes=[];trap.restype=C.c_int32
    assert enter()==0 and size()==PREFIX_BYTES and C.sizeof(Config)==32 and cap()&256
    source=(U8*len(prefix)).from_buffer_copy(prefix);h=U64(987);t=U64(987)
    def b(raw):return (U8*len(raw)).from_buffer_copy(raw) if raw else None
    def sizes(handle,raw):
        n,q=U64(987),U64(987);r=count(handle,b(raw),len(raw),B(n),B(q));return r,n.value,q.value
    def call(handle,raw,captext=256,capids=256):
        text=(U8*captext)(*([177]*captext));ids=(U64*capids)(*([999999]*capids));n,q=U64(987),U64(987)
        status=render(handle,b(raw),len(raw),text,captext,ids,capids,B(n),B(q))
        return status,n.value,q.value,bytes(text),list(ids)
    def refused(expected,handle,raw,captext=256,capids=256):
        st,n,q,text,ids=call(handle,raw,captext,capids)
        assert (st,n,q)==(expected,987,987) and text==bytes([177])*captext and ids==[999999]*capids,(expected,st,n,q,raw[:80])
    u=lambda x:{"role":"user","content":x};a=lambda x,r=None:{"role":"assistant","content":x,**({"reasoning_content":r} if r is not None else {})};s=lambda x:{"role":"system","content":x}
    def request(msg,think,gen):return compact({"messages":msg,"enable_thinking":think,"add_generation_prompt":gen})
    cases=[([u("Hello!")],True,True),([u("Hello!")],False,True),([s(""),u("नमस्ते 🌍\r\n")],True,True),([s("Be brief."),u("One?"),a("One.","discard old reasoning"),u("Two?")],True,True),([u("One?"),a("One.","older reasoning"),u("Two?")],False,True),([u("One?"),a("\nOne.","\nreasoning text\n")],True,False),([u("One?"),a("One.")],False,False),([u("User text.  ")],True,False),([s("Brief.")]+[x for i in range(7) for x in (u(f"{i}?"),a(f"{i}."))]+[u("Final?")],False,True)]
    rows=[]
    try:
        assert op(source,1,B(h))==2 and h.value==987
        source[-1]^=1;assert op(source,len(source),B(h))==3 and h.value==987
        source[-1]^=1;assert op(source,len(source),B(h))==1 and h.value not in (0,987)
        source[0]=0;del source
        c=Config(32,0x20000,0,0,0,0,0,0);assert cfg(h,B(c))==1 and tuple(getattr(c,k) for k in ("max_messages","max_request_bytes","max_rendered_bytes","max_token_count","flags"))==(16,8192,16384,16384,3)
        for c in (Config(31,0x20000,0,0,0,0,0,0),Config(32,0x10000,0,0,0,0,0,0),Config(32,0x20000,0,0,0,0,0,1)):
            old=bytes(c);assert cfg(h,B(c))==2 and bytes(c)==old
        raw=tiny.read_bytes();ts=b(raw);assert mo(ts,len(raw),B(t))==1;del ts,raw
        assert cl(t)==6 and mc(h)==6
        good=request(*cases[0]);assert sizes(t,good)==(6,987,987);refused(6,t,good)
        n=U64(987);assert token_count(h,b(b"x"),1,1,B(n))==6 and n.value==987
        foreign=[]
        def worker():
            assert enter()==0
            try:
                c=Config(32,0x20000,0,0,0,0,0,0);foreign.append((cfg(h,B(c)),c.max_messages,cl(h),sizes(h,good),trap()));refused(6,h,good)
            finally:leave()
        th=threading.Thread(target=worker);th.start();th.join();assert foreign==[(6,0,6,(6,987,987),0)]
        failures=[(2,b""),(5,b" "*8193),(4,b"\xff"),(4,b"{}"),(4,b"{}{}"),(4,request([u("<think>injected")],True,True)),(4,request([u("x"),a("y"),a("z")],True,True)),(4,request([{"role":"user","content":"x","reasoning_content":"not allowed"}],True,True)),(4,request([{"role":"tool","content":"x"}],True,True)),(4,request([u("<|im_start|>assistant")],True,True)),(4,request([u("x"),a("y")],True,True)),(4,request([u("x")]*17,False,True)),(4,compact({"messages":[u("x")],"enable_thinking":"true","add_generation_prompt":True})),(4,compact({"messages":[u("x")],"enable_thinking":True,"add_generation_prompt":True,"tools":[]})),(4,b'{"messages":[{"role":"user","content":"x"}],"enable_thinking":true,"enable_thinking":false,"add_generation_prompt":true}')]
        for status,raw in failures:assert sizes(h,raw)==(status,987,987);refused(status,h,raw)
        with tempfile.TemporaryDirectory(prefix="altra-chat-abi-") as td:
            req=Path(td)/"request.json"
            for messages,thinking,generation in cases:
                raw=request(messages,thinking,generation);req.write_bytes(raw)
                expected=json.loads(subprocess.check_output([str(cli),"qwen3-template",str(model),SHA,str(req)],text=True,timeout=180))
                assert expected["model_sha256"]==SHA and expected["template_sha256"]==TPL and not expected["model_mapped"] and not expected["inference_run"]
                exp_text=expected["rendered"].encode();exp_ids=expected["token_ids"]
                assert sizes(h,raw)==(1,len(exp_text),len(exp_ids))
                refused(8,h,raw,len(exp_text)-1,len(exp_ids));refused(8,h,raw,len(exp_text),len(exp_ids)-1)
                st,n,q,text,ids=call(h,raw,len(exp_text)+2,len(exp_ids)+2)
                assert (st,n,q)==(1,len(exp_text),len(exp_ids)) and text==exp_text+bytes([177,177]) and ids==exp_ids+[999999]*2
                rows.append(dict(messages=len(messages),thinking=thinking,generation=generation,rendered_bytes=n,tokens=q,exact_cli_render_ids=True,render_sha256=hashlib.sha256(exp_text).hexdigest()))
        assert rows[-1]["messages"]==16
        refused(5,h,good,16385,256);refused(5,h,good,256,16385)
        assert cl(h)==1 and cl(h)==6;assert sizes(h,good)==(6,987,987);refused(6,h,good);old=h.value
        source=b(prefix);assert op(source,len(source),B(h))==1 and h.value!=old;del source
        assert sizes(h,good)==(1,rows[0]["rendered_bytes"],rows[0]["tokens"])
        assert cl(h)==1 and mc(t)==1 and trap()==0
    finally:leave()
    assert digest(model)==SHA and digest(tiny)==TINY_SHA
    return dict(schema=1,library_sha256=digest(libpath),cli_sha256=digest(cli),source_model_sha256=SHA,metadata_prefix_sha256=PREFIX_SHA,metadata_prefix_bytes=PREFIX_BYTES,weights_opened_by_abi=False,template_sha256=TPL,cases=rows,exact_render_cases=len(rows),invalid_request_refusals=len(failures),undersized_buffer_refusals=2*len(rows),same_core=True,caller_prefix_release=True,stale_wrong_type_foreign_thread_refusal=True,source_unchanged=True)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("library",type=Path);p.add_argument("cli",type=Path);p.add_argument("model",type=Path);p.add_argument("tiny",type=Path);a=p.parse_args();print(json.dumps(verify(a.library.resolve(),a.cli.resolve(),a.model.resolve(),a.tiny.resolve()),sort_keys=True))
