#!/usr/bin/env python3
"""Independent native declarative provider ABI on real GGUF and safetensors."""
import argparse,ctypes as C,hashlib,json,subprocess,tempfile,threading
from pathlib import Path
U8,U32,U64,SZ=C.c_uint8,C.c_uint32,C.c_uint64,C.c_size_t
TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
MINILM_SHA="cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433"
MAGIC="ALTRA_ADAPTER_V1:gguf-scalar-metadata-projection";SAFE="ALTRA_ADAPTER_V1:safetensors-structure-projection"
class Config(C.Structure):
    _fields_=[(k,U32) for k in ("size","version","provider_abi","kind","field_count","max_manifest_bytes","max_output_bytes","flags")]+[("max_artifact_bytes",U64)]
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(libpath,cli,tiny,minilm):
    assert digest(tiny)==TINY_SHA and digest(minilm)==MINILM_SHA
    lib=C.CDLL(str(libpath));p8,p64=C.POINTER(U8),C.POINTER(U64);B=C.byref
    def bind(name,args,ret=U32):
        f=getattr(lib,"altra_"+name+"_v2");f.argtypes=args;f.restype=ret;return f
    op=bind("provider_open",[p8,SZ,p8,SZ,p64]);cl=bind("provider_close",[U64]);cfg=bind("provider_config",[U64,C.POINTER(Config)]);desc=bind("provider_describe",[U64,p8,SZ,p64]);proj=bind("provider_project",[U64,p8,SZ,p8,SZ,p8,SZ,p64]);cap=bind("capabilities",[],U64)
    mo=bind("model_open",[p8,SZ,p64]);mc=bind("model_close",[U64]);enter=lib.altra_v2_thread_enter;leave=lib.altra_v2_thread_leave;trap=lib.altra_v2_last_trap_code
    assert enter()==0 and C.sizeof(Config)==40 and cap()&512
    def b(x):return (U8*len(x)).from_buffer_copy(x) if x else None
    def new(raw,sha=None):
        sha=hashlib.sha256(raw).hexdigest().encode() if sha is None else sha
        buf=b(raw);h=U64(987);st=op(buf,len(raw),b(sha),len(sha),B(h))
        if st==1:
            buf[0]=0 # caller memory may change immediately; provider owns manifest
        return st,h.value
    def describe(h,size=4096):
        out=(U8*size)(*([177]*size));n=U64(987);st=desc(h,out,size,B(n));return st,n.value,bytes(out)
    def project(h,raw,rawlen,sha,size=65536):
        out=(U8*size)(*([177]*size));n=U64(987);s=sha.encode();st=proj(h,raw,rawlen,b(s),len(s),out,size,B(n));return st,n.value,bytes(out)
    def refused(status,h,raw,rawlen,sha,size=4096):
        assert project(h,raw,rawlen,sha,size)==(status,987,bytes([177])*size)
    def run(*args):return subprocess.check_output([str(cli),*map(str,args)],timeout=60)
    cases=[(MAGIC,"abi_inventory",[("architecture","general.architecture"),("context","llama.context_length"),("tokenizer","tokenizer.ggml.model")],tiny,TINY_SHA,1),(SAFE,"tensor_inventory",[("tensors","tensor_count"),("metadata","metadata_count"),("payload","payload_bytes"),("data_offset","data_offset")],minilm,MINILM_SHA,2)]
    rows=[];bad_count=0
    try:
        for raw,expected in [(b"",2),(MAGIC.encode()+b"\n"+b"x"*5000,5),(b"ALTRA_ADAPTER_V2:gguf-scalar-metadata-projection\nid=test\nfield=a:general.architecture\n",4),(f"{MAGIC}\nid=test\ncommand=/bin/sh\n".encode(),4),(f"{MAGIC}\nid=test\nfield=x:../../etc/passwd\n".encode(),4),(f"{MAGIC}\nid=test\nfield=x:general.architecture\nfield=x:general.name\n".encode(),4),(f"{SAFE}\nid=test\nfield=x:private\n".encode(),4),(b"\xff",4)]:
            assert new(raw)==(expected,987);bad_count+=1
        valid=(f"{MAGIC}\nid=test\nfield=x:general.architecture\n").encode()
        assert new(valid,b"0"*64)==(3,987) and new(valid,b"x"*64)==(4,987) and new(valid,b"short")== (2,987);bad_count+=3
        with tempfile.TemporaryDirectory(prefix="altra-provider-abi-") as temp:
            tmp=Path(temp)
            for magic,name,fields,path,sha,kind in cases:
                raw=(f"{magic}\nid={name}\n"+"".join(f"field={a}:{k}\n" for a,k in fields)).encode();mh=hashlib.sha256(raw).hexdigest()
                manifest=tmp/(name+".adapter");manifest.write_bytes(raw);manifest.chmod(0o600)
                st,h=new(raw);assert st==1
                c=Config();c.size=40;c.version=0x20000;assert cfg(h,B(c))==1
                assert (c.provider_abi,c.kind,c.field_count,c.max_manifest_bytes,c.max_output_bytes,c.flags,c.max_artifact_bytes)==(1,kind,len(fields),4096,65536,1,128*1024*1024)
                invalid=Config();invalid.size=39;invalid.version=0x20000;before=bytes(invalid);assert cfg(h,B(invalid))==2 and bytes(invalid)==before
                st,n,out=describe(h);assert st==1 and out[n:]==bytes([177])*(len(out)-n);d=json.loads(out[:n]);assert d["provider_abi"]==1 and d["manifest_sha256"]==mh and d["id"]==name and d["fields"]==[dict(alias=a,key=k) for a,k in fields] and d["private_owner_handle"] and not d["artifact_retained"] and not d["executable_extension"]
                assert describe(h,1)==(8,987,b"\xb1")
                with path.open("rb") as f:artifact=b(f.read())
                limit=len(artifact);expected=run("extension-adapter-run",manifest,mh,path,sha,10000)
                other=json.loads(expected);assert other["metadata_only"] and not other["runtime_admission"]
                refused(4,h,artifact,limit,"0"*64);refused(8,h,artifact,limit,sha,1)
                st,n,out=project(h,artifact,limit,sha);assert st==1 and out[:n]==expected and out[n:]==bytes([177])*(len(out)-n)
                # Caller may change the input artifact after this call; no retained model.
                artifact[-1]^=1;refused(4,h,artifact,limit,sha);artifact[-1]^=1
                st,n,out=project(h,artifact,limit,sha);assert st==1 and out[:n]==expected
                foreign=[]
                def worker():
                    assert enter()==0
                    try:foreign.append((cl(h),describe(h,1),trap()));refused(6,h,artifact,limit,sha,1)
                    finally:leave()
                th=threading.Thread(target=worker);th.start();th.join();assert foreign==[(6,(6,987,b"\xb1"),0)]
                assert cl(h)==1 and cl(h)==6;refused(6,h,artifact,limit,sha,1);assert describe(h,1)==(6,987,b"\xb1")
                old=h;st,h=new(raw);assert st==1 and h!=old;assert cl(h)==1
                rows.append(dict(kind=kind,manifest_sha256=mh,artifact_sha256=sha,fields=len(fields),exact_cli_json=True,receipt_sha256=hashlib.sha256(expected).hexdigest()))
                del artifact
            # Same fixed worker process separation; no dynamic executable loaded.
            isolated=[]
            for mode in ("death","timeout","invalid"):
                r=json.loads(run("extension-adapter-probe",mode));assert r["parent_alive"] and not r["fallback"] and not r["arbitrary_plugin_executed"];isolated.append(mode)
            # Handle type confusion between genuine Tiny model and declarative provider.
            raw=tiny.read_bytes();source=b(raw);m=U64(987);assert mo(source,len(raw),B(m))==1;st,h=new(valid);assert st==1 and cl(m)==6 and mc(h)==6
            assert cl(h)==1 and mc(m)==1 and trap()==0
    finally:leave()
    assert digest(tiny)==TINY_SHA and digest(minilm)==MINILM_SHA
    return dict(schema=1,library_sha256=digest(libpath),cli_sha256=digest(cli),provider_abi=1,actual_cases=rows,fields=sum(r["fields"] for r in rows),incompatible_manifest_refusals=bad_count,typed_thread_owner_isolation=True,caller_manifest_release=True,caller_artifact_not_retained=True,actual_fixed_worker_isolation_probes=isolated,source_unchanged=True,arbitrary_executable_plugin=False)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("library",type=Path);p.add_argument("cli",type=Path);p.add_argument("tiny",type=Path);p.add_argument("minilm",type=Path);a=p.parse_args();print(json.dumps(verify(a.library.resolve(),a.cli.resolve(),a.tiny.resolve(),a.minilm.resolve()),sort_keys=True))
