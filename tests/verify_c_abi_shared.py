#!/usr/bin/env python3
"""Independent ctypes consumer of ALTRA's generated C ABI, not engine code."""
import argparse
import ctypes as C
import hashlib
import json
import math
import platform
import re
import subprocess
from pathlib import Path
import queue
import threading

SHA = "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
U8, U32, U64, F32, SZ = C.c_uint8, C.c_uint32, C.c_uint64, C.c_float, C.c_size_t
P8, PF = C.POINTER(U8), C.POINTER(F32)

def bind(lib, name, result, args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn

def check_exports(path):
    expected = {"altra_abi_version_v1","altra_engine_version_v1","altra_codec_flags_v1",
                "altra_row_bytes_v1","altra_decode_row_v1","altra_encode_row_v1",
                "altra_gguf_preflight_v1","altra_v1_thread_enter","altra_v1_thread_leave",
                "altra_v1_last_trap_code","altra_v1_last_trap_msg","altra_v1_cdylib_last_trap"}
    system=platform.system()
    if system=="Windows":
        output=subprocess.check_output(["dumpbin.exe","/exports",str(path)],text=True,errors="replace")
        symbols=set(re.findall(r"^\s*\d+\s+[0-9A-Fa-f]+\s+[0-9A-Fa-f]{8}\s+(\S+)\s*$",output,re.M))
    elif system=="Darwin":
        output=subprocess.check_output(["nm","-gU",str(path)],text=True)
        symbols={line.split()[-1].removeprefix("_") for line in output.splitlines() if len(line.split())==3}
    elif system=="Linux":
        output=subprocess.check_output(["nm","-D","--defined-only",str(path)],text=True)
        symbols={line.split()[-1] for line in output.splitlines() if len(line.split())==3}
    else:
        raise ValueError(f"Unqualified export inspector for {system}")
    unexpected=symbols-expected
    exact=symbols==expected
    if not exact:
        raise AssertionError(f"ABI exports differ: missing={expected-symbols}, unexpected={unexpected}")
    return sorted(symbols),exact

def verify(path, model):
    exports,exact=check_exports(path.resolve(strict=True))
    with model.open("rb") as source:
        if hashlib.file_digest(source,"sha256").hexdigest()!=SHA:
            raise ValueError("Pinned official model required")
        source.seek(0)
        prefix=source.read(16*1024*1024)
        size=source.seek(0,2)
    lib=C.CDLL(str(path.resolve(strict=True)))
    windows_alias_refusal = None
    if platform.system()=="Windows":
        # Native loader proof, not just dumpbin text. Every retained ordinal
        # must resolve to the matching named entry; removed ordinals cannot.
        get_address=C.WinDLL("kernel32",use_last_error=True).GetProcAddress
        get_address.argtypes=[C.c_void_p,C.c_void_p]
        get_address.restype=C.c_void_p
        def by_name(name):
            return get_address(lib._handle,C.cast(C.c_char_p(name.encode("ascii")),C.c_void_p))
        for ordinal,name in enumerate(sorted(exports),start=1):
            address=by_name(name)
            assert address and address==get_address(lib._handle,ordinal)
        for name in ("blood_last_trap_code","blood_cdylib_last_trap","blood_thread_leave","blood_last_trap_msg","blood_thread_enter"):
            assert by_name(name) is None, f"Unexpected runtime lookup: {name}"
        for ordinal in range(13,18):
            assert get_address(lib._handle,ordinal) is None, f"Unexpected removed ordinal: {ordinal}"
        windows_alias_refusal=True
    v=bind(lib,"altra_abi_version_v1",U32,[])
    engine=bind(lib,"altra_engine_version_v1",U32,[])
    flags=bind(lib,"altra_codec_flags_v1",U32,[U32])
    row=bind(lib,"altra_row_bytes_v1",U64,[U32,U64])
    enc=bind(lib,"altra_encode_row_v1",U32,[U32,PF,SZ,P8,SZ])
    dec=bind(lib,"altra_decode_row_v1",U32,[U32,P8,SZ,PF,SZ])
    pre=bind(lib,"altra_gguf_preflight_v1",U32,[P8,SZ,U64])
    enter=bind(lib,"altra_v1_thread_enter",C.c_int32,[])
    leave=bind(lib,"altra_v1_thread_leave",None,[])
    trap=bind(lib,"altra_v1_last_trap_code",C.c_int32,[])
    msg=bind(lib,"altra_v1_last_trap_msg",C.c_char_p,[])
    bind(lib,"altra_v1_cdylib_last_trap",C.c_int32,[])
    def roundtrip():
        for code,n,b in [(8,64,68),(12,256,144)]:
            src=(F32*n)(*([1.0]*n))
            packed=(U8*b)()
            dst=(F32*n)(*([-321.0]*n))
            assert row(code,n)==b and flags(code)==3
            assert enc(code,src,n,packed,b)==1 and trap()==0
            assert dec(code,packed,b,dst,n)==1 and trap()==0
            assert all(abs(x-1)<0.05 for x in dst)
            assert dec(code,packed,b-1,dst,n)==2
            src[n-1]=math.nan
            before=bytes(packed)
            assert enc(code,src,n,packed,b)==4 and bytes(packed)==before
        assert all(flags(c)==1 for c in (16,17,18,19,20,21,22,23,29)) and flags(4)==0 and row(8,63)==0
        # New CLI IQ bulk support must not silently change the frozen v1 ABI.
        for code,n in ((16,256),(17,256),(18,256),(19,256),(20,32),(21,256),(22,256),(23,256),(29,256)):
            size=row(code,n);assert size>0
            src=(F32*n)(*([0.125]*n));packed=(U8*size)(*([0xA5]*size))
            before=bytes(packed);assert enc(code,src,n,packed,size)==3 and bytes(packed)==before and trap()==0
    assert enter()==0
    try:
        assert v()==0x10000 and engine()==1
        roundtrip()
        buf=(U8*len(prefix)).from_buffer_copy(prefix)
        assert pre(buf,len(prefix),size)==1
        assert pre(buf,4,size)==6 and pre(buf,len(prefix),len(prefix)-1)==2
        buf[0]=0
        assert pre(buf,len(prefix),size)==6
        output=(F32*32)()
        assert dec(8,None,34,output,32)==0 and trap()!=0 and msg()
        # The next independent valid call must reset the trap.
        roundtrip()
        assert trap()==0
        shared=(F32*64)()
        assert dec(8,C.cast(shared,P8),34,shared,32)==0 and trap()!=0 and msg()
        roundtrip()
        failures=queue.Queue()
        def worker():
            try:
                assert enter()==0
                try:
                    for _ in range(10):
                        roundtrip()
                finally:
                    leave()
            except BaseException as exc:
                failures.put(repr(exc))
        threads=[threading.Thread(target=worker) for _ in range(4)]
        for t in threads: t.start()
        for t in threads: t.join()
        if not failures.empty():
            raise AssertionError(failures.get())
        assert trap()==0
    finally:
        leave()
    return {"schema":1,"library_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
            "model_sha256":SHA,"version":"1.0","threaded_codec_roundtrips":80,
            "exact_gguf_preflight":True,"iq4_v1_decode_only_transactional":True,"iq3s_v1_decode_only_transactional":True,"iq2_v1_decode_only_transactional":True,"iq13_v1_decode_only_transactional":True,"transactional_refusal":True,"pointer_traps":True,"exports":exports,"export_gate_passed":exact,
            "windows_alias_lookup_refused":windows_alias_refusal}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("library",type=Path);p.add_argument("model",type=Path)
    a=p.parse_args()
    report=verify(a.library,a.model)
    print(json.dumps(report,sort_keys=True))
    raise SystemExit(0 if report["export_gate_passed"] else 2)
