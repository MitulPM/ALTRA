#!/usr/bin/env python3
"""Independent ctypes witness for native exact MiniLM ABI v2 and ordinary CLI."""
import argparse,ctypes as C,hashlib,json,mmap,struct,subprocess,threading
from pathlib import Path
import numpy as np
from verify_minilm_encoder import PINS,PIN,REV,digest,reference_embedding
U8,U32,U64,SZ,F32=C.c_uint8,C.c_uint32,C.c_uint64,C.c_size_t,C.c_float
TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
class Config(C.Structure):
    _fields_=[("size",U32),("version",U32),("dimensions",U32),("max_context",U32),("pooling_flags",U32),("reserved",U32)]
def verify(libpath,cli,bundle,tiny):
    assert {k:digest(bundle/k) for k in PINS}==PINS
    assert digest(tiny)==TINY_SHA
    lib=C.CDLL(str(libpath.resolve()));p8,p64,pf=C.POINTER(U8),C.POINTER(U64),C.POINTER(F32);B=C.byref
    def bind(name,args,ret=U32):
        f=getattr(lib,"altra_"+name+"_v2");f.argtypes=args;f.restype=ret;return f
    op=bind("encoder_open",[p8,SZ,p64]);cl=bind("encoder_close",[U64]);cfg=bind("encoder_config",[U64,C.POINTER(Config)])
    em=bind("encoder_embed",[U64,p64,SZ,U32,pf,SZ,p64]);cap=bind("capabilities",[],U64)
    mo=bind("model_open",[p8,SZ,p64]);mc=bind("model_close",[U64]);tc=bind("token_count",[U64,p8,SZ,U32,p64])
    enter=lib.altra_v2_thread_enter;enter.argtypes=[];enter.restype=C.c_int32
    leave=lib.altra_v2_thread_leave;leave.argtypes=[];leave.restype=None
    trap=lib.altra_v2_last_trap_code;trap.argtypes=[];trap.restype=C.c_int32
    assert enter()==0
    raw=(bundle/"model.safetensors").read_bytes();source=(U8*len(raw)).from_buffer_copy(raw);h=U64(987);t=U64(987)
    assert len(raw)==69569488 and C.sizeof(Config)==24 and cap()&128
    def call(handle,ids,mode,capacity=386):
        x=(F32*capacity)(*([999.0]*capacity));n=U64(987)
        v=(U64*len(ids))(*ids) if ids else None
        status=em(handle,v,len(ids),mode,x,capacity,B(n))
        return status,n.value,np.ctypeslib.as_array(x).copy()
    def refused(status,handle,ids,mode=0,capacity=386):
        r,n,x=call(handle,ids,mode,capacity);assert r==status and n==987 and np.all(x==999.0),(status,r,n,ids[:5],mode,capacity)
    try:
        assert op(source,1,B(h))==2 and h.value==987
        source[-1]^=1;assert op(source,len(raw),B(h))==3 and h.value==987
        source[-1]^=1;assert op(source,len(raw),B(h))==1 and h.value not in (0,987)
        source[0]=0;del source,raw
        c=Config(24,0x20000,0,0,0,0);assert cfg(h,B(c))==1 and (c.dimensions,c.max_context,c.pooling_flags)==(384,128,3)
        for c in (Config(23,0x20000,7,7,7,0),Config(24,0x10000,7,7,7,0),Config(24,0x20000,7,7,7,1)):
            before=bytes(c);assert cfg(h,B(c))==2 and bytes(c)==before
        tiny_raw=tiny.read_bytes();s=(U8*len(tiny_raw)).from_buffer_copy(tiny_raw);assert mo(s,len(s),B(t))==1;del s,tiny_raw
        assert cl(t)==6 and mc(h)==6
        c=Config(24,0x20000,0,0,0,0);assert cfg(t,B(c))==6 and c.dimensions==0
        refused(6,t,[101,7592,102]);text=(U8*1)(65);n=U64(987);assert tc(h,text,1,1,B(n))==6 and n.value==987
        failures=[(2,[101],0,386),(2,[],0,386),(5,[101]+[7592]*127+[102],0,386),(4,[101,0,102],0,386),(4,[101,30522,102],0,386),(4,[7592,102],0,386),(4,[101,7592],0,386),(4,[101,101,102],0,386),(4,[101,103,102],0,386),(4,[101,102,102],0,386),(3,[101,7592,102],2,386),(8,[101,7592,102],0,383),(5,[101,7592,102],0,513)]
        for status,ids,mode,capacity in failures:refused(status,h,ids,mode,capacity)
        foreign=[]
        def worker():
            assert enter()==0
            try:
                c=Config(24,0x20000,0,0,0,0);foreign.append((cfg(h,B(c)),c.dimensions,cl(h),trap()))
                refused(6,h,[101,7592,102])
            finally:leave()
        th=threading.Thread(target=worker);th.start();th.join();assert foreign==[(6,0,6,0)]
        cases=[("Hello, world!",0),("Hello, world!",1),("A cat is sitting on the mat.",1),("Héllo Café! 中文",0),("",0),("hello "*126,1)]
        rows=[];vectors=[]
        with (bundle/"model.safetensors").open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
            n=struct.unpack("<Q",mm[:8])[0];meta=json.loads(mm[8:8+n]);w={}
            for name,d in meta.items():
                if name=="__metadata__":continue
                start,end=d["data_offsets"];kind={"F32":"<f4","I64":"<i8"}[d["dtype"]]
                w[name]=np.frombuffer(mm,dtype=kind,count=(end-start)//np.dtype(kind).itemsize,offset=8+n+start).reshape(d["shape"])
            assert len(w)==56
            for text,mode in cases:
                policy="mean-l2" if mode else "mean"
                j=json.loads(subprocess.check_output([str(cli),"minilm-embed",str(bundle),PIN,policy,text],timeout=180,text=True))
                assert j["model_sha256"]==PIN and j["revision"]==REV and j["pooling"]==policy
                ids=j["tokens"];st,n,buf=call(h,ids,mode);assert st==1 and n==384 and np.all(buf[384:]==999.)
                native=buf[:384];expected=np.asarray(j["embedding"],dtype=np.float32)
                assert np.array_equal(native,expected),(text[:30],mode,float(np.max(np.abs(native-expected))))
                oracle=reference_embedding(w,ids,bool(mode));actual=native.astype(np.float64)
                mx=float(np.max(np.abs(actual-oracle)));cos=float(actual@oracle/(np.linalg.norm(actual)*np.linalg.norm(oracle)))
                assert mx<.00015 and cos>.999999,(text[:30],mode,mx,cos)
                if mode:assert abs(np.linalg.norm(actual)-1)<1e-6
                rows.append(dict(text=text[:30],mode=policy,tokens=len(ids),exact_cli_f32=True,max_abs=mx,cosine=cos));vectors.append(native)
            del w
        assert rows[-1]["tokens"]==128
        assert cl(h)==1 and cl(h)==6;refused(6,h,[101,7592,102]);stale=h.value
        source=(U8*69569488).from_buffer_copy((bundle/"model.safetensors").read_bytes());assert op(source,len(source),B(h))==1 and h.value!=stale;del source
        st,n,x=call(h,[101,7592,1010,2088,999,102],0);assert st==1 and n==384 and np.array_equal(x[:384],vectors[0])
        assert cl(h)==1 and cl(h)==6 and mc(t)==1 and mc(t)==6 and trap()==0
    finally:leave()
    assert {k:digest(bundle/k) for k in PINS}==PINS and digest(tiny)==TINY_SHA
    return dict(schema=1,library_sha256=digest(libpath),cli_sha256=digest(cli),model_sha256=PIN,revision=REV,dimensions=384,roles=56,cases=rows,values=len(rows)*384,max_abs=max(x["max_abs"] for x in rows),min_cosine=min(x["cosine"] for x in rows),invalid_request_refusals=len(failures),caller_snapshot_owned=True,stale_wrong_type_foreign_thread_refusal=True,source_unchanged=True,semantic_quality_qualified=False)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("library",type=Path);p.add_argument("cli",type=Path);p.add_argument("bundle",type=Path);p.add_argument("tiny",type=Path);a=p.parse_args();print(json.dumps(verify(a.library.resolve(),a.cli.resolve(),a.bundle.resolve(),a.tiny.resolve()),sort_keys=True))
