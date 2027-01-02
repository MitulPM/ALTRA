#!/usr/bin/env python3
"""Observe real model inode open/close events for descriptor-bound decoder CLI."""
import argparse,ctypes,hashlib,json,os,struct,subprocess, tempfile,time
from pathlib import Path
EXPECTED_Q4="7f97716f475b25e2966cc9db78ee08751b89fcd61dc298899bf43a760ea141ef"
EXPECTED_QWEN="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def observed(binary,model,args):
    lib=ctypes.CDLL(None,use_errno=True)
    lib.inotify_init1.argtypes=[ctypes.c_int];lib.inotify_init1.restype=ctypes.c_int
    lib.inotify_add_watch.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_uint32];lib.inotify_add_watch.restype=ctypes.c_int
    fd=lib.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC)
    assert fd>=0
    events=[]
    def drain():
        while True:
            try:data=os.read(fd,65536)
            except BlockingIOError:return
            at=0
            while at<len(data):
                wd,mask,cookie,n=struct.unpack_from("iIII",data,at);at+=16+n
                assert not mask&0x4000,"inotify queue overflow"
                if mask&0x20:events.append("open")
                if mask&0x10:events.append("close-read")
                if mask&0x08:events.append("close-write")
    try:
        assert lib.inotify_add_watch(fd,os.fsencode(model),0x20|0x10|0x08)>=0
        with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
            t=time.monotonic_ns()
            p=subprocess.Popen([binary,*args],stdout=out,stderr=err)
            try:
                deadline=time.monotonic()+180
                while p.poll() is None:
                    drain()
                    if time.monotonic()>deadline:raise TimeoutError("native decoder")
                    time.sleep(.001)
                drain();ns=time.monotonic_ns()-t
                out.seek(0);err.seek(0);result=out.read()
                assert p.returncode==0,(p.returncode,err.read()[-500:])
            finally:
                if p.poll() is None:p.kill();p.wait(timeout=5)
    finally:os.close(fd)
    assert events.count("close-write")==0 and events.count("open")==events.count("close-read"),events
    return {"inode_events":events,"open_count":events.count("open"),"elapsed_ns":ns,"output_ids":[int(x) for x in result.splitlines()]}
def verify(candidate,model,baseline=None,qwen=False):
    expected=EXPECTED_QWEN if qwen else EXPECTED_Q4
    assert sha(model)==expected
    args=["llama-run-ids",str(model),"128","3","q8zen4" if qwen else "scalar","9707" if qwen else "1"]
    want=[271,40,1079] if qwen else [9038,2501,263]
    runs=[]
    for i in range(3):
        row={}
        order=[("candidate",candidate)] if baseline is None else ([("base",baseline),("candidate",candidate)] if i%2==0 else [("candidate",candidate),("base",baseline)])
        for name,bin in order:
            result=observed(bin,model,args);assert result["output_ids"]==want,result
            assert result["open_count"]==(1 if name=="candidate" else 2),result
            row[name]=result
        runs.append(row)
    assert sha(model)==expected
    return {"schema":1,"binary_sha256":sha(candidate),"baseline_sha256":sha(baseline) if baseline else None,
            "model_sha256":expected,"runs":runs,"model_unchanged":True,"exact_output_ids":want,
            "evidence_scope":"Linux inotify inode open/close notifications from isolated actual CLI; not syscall trace, no unrelated model users, no overflow", "physical_gpu_qualified":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",type=Path,required=True);p.add_argument("--model",type=Path,required=True)
    p.add_argument("--baseline",type=Path);p.add_argument("--qwen",action="store_true")
    a=p.parse_args()
    print(json.dumps(verify(a.candidate.resolve(),a.model.resolve(),a.baseline.resolve() if a.baseline else None,a.qwen),indent=2))
