#!/usr/bin/env python3
"""Independent ctypes witness: separately built native BLOOD ABI development v2."""
import argparse, ctypes as C, hashlib, json, subprocess, threading
from pathlib import Path

U8,U32,U64,SZ=C.c_uint8,C.c_uint32,C.c_uint64,C.c_size_t
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
class Config(C.Structure):
    _fields_=[("size",U32),("version",U32),("max_context",U32),("arithmetic",U32)]
def verify(libpath,model,cli):
    raw=model.read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA
    lib=C.CDLL(str(libpath.resolve()))
    names={"abi_version","model_open","model_close","context_open","context_close","context_position",
           "context_reset","token_count","tokenize","detokenize","generate"}
    export={line.split()[-1] for line in subprocess.check_output(["nm","-D","--defined-only",str(libpath)],text=True).splitlines() if len(line.split())==3}
    assert export=={"altra_"+s+"_v2" for s in names}|{"altra_v2_"+s for s in
        ("thread_enter","thread_leave","last_trap_code","last_trap_msg","cdylib_last_trap")}
    p8,p64=C.POINTER(U8),C.POINTER(U64)
    def bind(name,args):
        f=getattr(lib,"altra_"+name+"_v2");f.argtypes=args;f.restype=U32;return f
    ver=bind("abi_version",[])
    mo=bind("model_open",[p8,SZ,p64]);mc=bind("model_close",[U64])
    co=bind("context_open",[U64,C.POINTER(Config),p64]);cc=bind("context_close",[U64])
    cp=bind("context_position",[U64,p64]);cr=bind("context_reset",[U64])
    count=bind("token_count",[U64,p8,SZ,U32,p64]);tok=bind("tokenize",[U64,p8,SZ,U32,p64,SZ,p64])
    detok=bind("detokenize",[U64,p64,SZ,p8,SZ,p64])
    gen=bind("generate",[U64,p64,SZ,U32,p64,SZ,p64])
    enter=lib.altra_v2_thread_enter;enter.argtypes=[];enter.restype=C.c_int32
    leave=lib.altra_v2_thread_leave;leave.argtypes=[];leave.restype=None
    trap=lib.altra_v2_last_trap_code;trap.argtypes=[];trap.restype=C.c_int32
    B=C.byref
    assert enter()==0
    m=U64(12345);h=U64(12345);h2=U64(12345);n=U64(987)
    def ids(values):return (U64*len(values))(*values)
    def output(size=6):return (U64*size)(*([999999]*size))
    def pos(handle):
        p=U64(987);assert cp(handle,B(p))==1 and trap()==0;return p.value
    source=(U8*len(raw)).from_buffer_copy(raw)
    text=(U8*5)(*b"Hello")
    try:
        assert ver()==0x20000
        assert mo(source,1,B(m))==2 and m.value==12345
        source[0]=0
        assert mo(source,len(raw),B(m))==3 and m.value==12345
        source[0]=raw[0]
        assert mo(source,len(raw),B(m))==1 and m.value not in (0,12345)
        # No borrowed memory retained after model open.
        source[0]=0;del source
        cfg=Config(16,0x20000,16,0)
        invalid=Config(15,0x20000,16,0)
        assert co(m,B(invalid),B(h))==2 and h.value==12345
        invalid=Config(16,0x20000,129,0)
        assert co(m,B(invalid),B(h))==5
        assert co(m,B(cfg),B(h))==1 and co(m,B(cfg),B(h2))==1
        assert h.value!=h2.value and pos(h)==pos(h2)==0
        assert cc(m)==6 and mc(h)==6
        assert count(m,text,5,1,B(n))==1
        out=output(128);expected_count=n.value
        assert tok(m,text,5,1,out,0,B(n))==8 and n.value==expected_count
        assert tok(m,text,5,1,out,128,B(n))==1 and n.value==expected_count
        assert list(out)[:n.value]==[1,15043]
        assert tok(m,text,5,0,out,128,B(n))==1 and list(out)[:n.value]==[15043]
        assert count(m,text,5,0,B(n))==1 and n.value==1
        decoded=(U8*64)(*([177]*64));n.value=987
        assert detok(m,ids([1,15043]),2,decoded,0,B(n))==8 and n.value==987
        assert detok(m,ids([1,15043]),2,decoded,64,B(n))==1 and bytes(decoded[:n.value])==b" Hello"
        n.value=987;out=output()
        assert gen(h,ids([1,32000]),2,3,out,6,B(n))==4
        assert pos(h)==0 and n.value==987 and list(out)==[999999]*6
        assert gen(h,None,0,3,out,6,B(n))==2
        assert gen(h,ids([1,9038]),2,3,out,2,B(n))==8
        assert gen(h,ids([1,9038]),2,3,out,6,B(n))==1 and n.value==3
        observed=list(out)[:n.value];assert pos(h)==5 and pos(h2)==0
        command=[str(cli),"generate","--model",str(model),"--max-tokens","3","--output","json","--ids","1","9038"]
        expected=json.loads(subprocess.check_output(command,text=True,stderr=subprocess.DEVNULL))["token_ids"]
        assert observed==expected
        n.value=987
        assert gen(h,None,0,12,out,6,B(n))==8 and n.value==987 and pos(h)==5
        assert gen(h,None,0,1,out,6,B(n))==1 and pos(h)==6
        first_extra=out[0]
        assert cr(h)==1 and pos(h)==0
        assert gen(h,ids([1,9038]),2,4,out,6,B(n))==1 and list(out)[:n.value]==observed+[first_extra]
        # Foreign thread cannot borrow thread-pinned handles.
        foreign=[]
        def worker():
            assert enter()==0
            try:
                x=U64(987);status=cp(h,B(x));foreign.append((status,x.value,trap()))
            finally:leave()
        t=threading.Thread(target=worker);t.start();t.join()
        assert foreign==[(6,987,0)] and pos(h)==6
        stale=h.value;assert cc(h)==1 and cc(h)==6
        assert co(m,B(cfg),B(h))==1 and h.value!=stale
        assert cp(stale,B(n))==6
        assert mc(m)==1 and mc(m)==6
        n.value=987;assert gen(h2,ids([1]),1,1,out,6,B(n))==6 and n.value==987
        assert pos(h2)==0 and cr(h2)==6
        assert cc(h)==1 and cc(h2)==1
        assert mo(None,len(raw),B(m))==0 and trap()!=0
        assert ver()==0x20000 and trap()==0
    finally:leave()
    return {"schema":1,"library_sha256":hashlib.sha256(libpath.read_bytes()).hexdigest(),"model_sha256":SHA,
            "exports":sorted(export),"actual_cli_generation_parity":observed,"continued_token":first_extra,
            "transactional_error_and_buffer_refusal":True,"ownership_after_caller_buffer_release":True,
            "thread_pinned_refusal":True,"wrong_type_and_stale_handle_refusal":True,"independent_contexts":True,
            "close_invalidates_dependent_context":True,"exact_token_count_decode":True,"native_trap_recovery":True}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("library",type=Path);p.add_argument("model",type=Path);p.add_argument("cli",type=Path)
    a=p.parse_args();print(json.dumps(verify(a.library,a.model,a.cli),sort_keys=True))
