#!/usr/bin/env python3
"""Real kernel-sealed memfd, actual Tiny inference, hostile disposable source mutation."""
import argparse, errno, fcntl, hashlib, json, mmap, os, shutil, signal, subprocess, tempfile
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("tiny",type=Path)
    a=p.parse_args();b=a.binary.resolve();m=a.tiny.resolve()
    assert os.uname().sysname=="Linux" and digest(m)==SHA
    def run(*args,ok=True):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(r.returncode,r.stderr[:1000],r.stdout[:500])
        if not ok:assert not r.stdout and b"snapshot ready" not in r.stderr
        return r.stdout
    steps=32;ids=["1","9038","2501"]
    baseline=[int(i) for i in run("run-ids",m,steps,*ids).splitlines()]
    assert baseline and baseline[:2]==[263,931]
    first=json.loads(run("sealed-run",m,SHA,steps,*ids))
    assert first["token_ids"]==baseline and first["kernel_seals"]==15 and first["write_shrink_grow_refused"]
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);src=d/"disposable.gguf";shutil.copyfile(m,src)
        # Stop only our own disposable verified process after the native
        # marker. The kernel retains its sealed memfd and live mapping.
        proc=subprocess.Popen([str(b),"sealed-run",str(src),SHA,str(steps),*ids],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        stopped=False
        try:
            marker=proc.stderr.readline()
            assert b"ALTRA sealed snapshot ready" in marker and proc.poll() is None,marker
            proc.send_signal(signal.SIGSTOP)
            _,status=os.waitpid(proc.pid,os.WUNTRACED)
            assert os.WIFSTOPPED(status),status
            stopped=True
            maps=Path(f"/proc/{proc.pid}/maps").read_text()
            assert "memfd:altra-sealed-gguf" in maps and str(src) not in maps
            candidates=[x for x in Path(f"/proc/{proc.pid}/fd").iterdir() if "memfd:altra-sealed-gguf" in os.readlink(x)]
            assert len(candidates)==1
            fd=os.open(candidates[0],os.O_RDWR|os.O_CLOEXEC)
            negatives=[]
            try:
                flags=fcntl.fcntl(fd,getattr(fcntl,"F_GET_SEALS",1034))
                assert flags&15==15 and os.fstat(fd).st_size==m.stat().st_size
                for k,action in [
                    ("pwrite",lambda:os.pwrite(fd,b"bad",0)),
                    ("shrink",lambda:os.ftruncate(fd,1)),
                    ("grow",lambda:os.ftruncate(fd,m.stat().st_size+1)),
                    ("writable-shared-map",lambda:mmap.mmap(fd,4096,flags=mmap.MAP_SHARED,prot=mmap.PROT_WRITE|mmap.PROT_READ)),
                    ("change-seals",lambda:fcntl.fcntl(fd,getattr(fcntl,"F_ADD_SEALS",1033),16)),
                ]:
                    try:result=action()
                    except OSError as e:assert e.errno==errno.EPERM,(k,e);negatives.append(k)
                    else:
                        if hasattr(result,"close"):result.close()
                        raise AssertionError(f"{k} unexpectedly succeeded")
                # Hostile source edit/truncate/replacement during the live
                # read-only mapping. Only disposable copy is affected.
                with src.open("r+b") as f:f.write(b"CORRUPTED");f.truncate(1)
                src.unlink();src.write_bytes(b"REPLACED")
                assert os.fstat(fd).st_size==m.stat().st_size
            finally:os.close(fd)
            proc.send_signal(signal.SIGCONT);stopped=False
            out,err=proc.communicate(timeout=120)
            assert proc.returncode==0,(proc.returncode,err,out[:500])
            row=json.loads(out)
            assert row["token_ids"]==baseline and row["sha256"]==SHA and row["immutable_snapshot"]
        finally:
            if stopped:proc.send_signal(signal.SIGCONT)
            if proc.poll() is None:proc.kill();proc.wait()
        wrong=d/"wrong.gguf";shutil.copyfile(m,wrong)
        with wrong.open("r+b") as f:f.seek(-1,os.SEEK_END);v=f.read(1);f.seek(-1,os.SEEK_END);f.write(bytes([v[0]^1]))
        too_large=d/"oversize.gguf";too_large.touch();os.truncate(too_large,64*1024*1024+1)
        link=d/"symlink.gguf";link.symlink_to(m)
        for args in [("sealed-run",wrong,SHA,1,*ids),("sealed-run",too_large,SHA,1,*ids),("sealed-run",link,SHA,1,*ids),("sealed-run",m,"0"*64,1,*ids),("sealed-run",m,SHA,0,*ids),("sealed-run",m,SHA,1,"32000")]:run(*args,ok=False)
        assert digest(m)==SHA and src.read_bytes()==b"REPLACED"
    print(json.dumps({"status":"pass","binary_sha256":digest(b),"artifact_sha256":SHA,"real_native_generation_ids":baseline,"actual_kernel_seal_mask":flags,"actual_external_kernel_eperm":negatives,"live_read_only_memfd_observed":True,"hostile_disposable_original_mutation_survived":True,"original_model_unchanged":True,"negative_cli_cases":6,"large_models_not_qualified":True,"other_os_not_qualified":True}))
if __name__=="__main__":main()
