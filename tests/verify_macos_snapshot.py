#!/usr/bin/env python3
"""Actual macOS explicit unlinked read-only snapshot, disposable source mutation."""
import argparse, hashlib, json, os, select, shutil, signal, subprocess, tempfile
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
SIZE=26671328
def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("tiny",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args();b=a.binary.resolve();m=a.tiny.resolve()
    assert os.uname().sysname=="Darwin" and digest(m)==SHA and m.stat().st_size==SIZE
    steps=32;ids=["1","9038","2501"]
    def run(*args,ok=True,env=None):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120,env=env)
        assert (r.returncode==0)==ok,(r.returncode,r.stderr[:500],r.stdout[:500])
        if not ok:assert not r.stdout and b"snapshot ready" not in r.stderr
        return r.stdout
    baseline=[int(x) for x in run("run-ids",m,steps,*ids).splitlines()]
    assert baseline[:2]==[263,931]
    expected={"schema":1,"sha256":SHA,"artifact_bytes":SIZE,"admitted_bytes":2*SIZE+1024*1024+16*1024*1024,
       "unlinked_before_copy":True,"source_independent_read_only_mapping":True,"writable_descriptor_closed_before_map":True,
       "kernel_seals":False,"same_process_admin_protection_claimed":False,"source_modified_by_engine":False,"token_ids":baseline}
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);tmp=d/"private-tmp";tmp.mkdir(mode=0o700)
        env={**os.environ,"TMPDIR":str(tmp)}
        assert json.loads(run("mac-snapshot-run",m,SHA,steps,0,*ids,env=env))==expected
        src=d/"source.gguf";shutil.copyfile(m,src)
        proc=subprocess.Popen([str(b),"mac-snapshot-run",str(src),SHA,str(steps),"5000",*ids],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
        stopped=False
        try:
            assert select.select([proc.stderr],[],[],30)[0],"bounded ready marker absent"
            marker=proc.stderr.readline()
            assert b"ALTRA macOS unlinked snapshot ready" in marker and proc.poll() is None,marker
            proc.send_signal(signal.SIGSTOP)
            _,status=os.waitpid(proc.pid,os.WUNTRACED)
            assert os.WIFSTOPPED(status),status
            stopped=True
            # Native process RSS sample; deliberately not attributed solely to model.
            rss_kib=int(subprocess.check_output(["ps","-o","rss=","-p",str(proc.pid)],timeout=5).strip())
            assert rss_kib>0
            # The product-specific private temp root contains no backing file.
            assert not list(tmp.rglob("*")), "unexpected persistent temporary backing"
            with src.open("r+b") as f:
                f.write(b"CORRUPTED");f.truncate(1)
            src.unlink();src.write_bytes(b"REPLACED")
            proc.send_signal(signal.SIGCONT);stopped=False
            out,err=proc.communicate(timeout=120)
            assert proc.returncode==0,(proc.returncode,err[:500],out[:500])
            assert json.loads(out)==expected
        finally:
            if stopped:proc.send_signal(signal.SIGCONT)
            if proc.poll() is None:proc.kill();proc.wait()
        wrong=d/"wrong.gguf";shutil.copyfile(m,wrong)
        with wrong.open("r+b") as f:f.seek(-1,os.SEEK_END);v=f.read(1);f.seek(-1,os.SEEK_END);f.write(bytes([v[0]^1]))
        too_large=d/"oversized.gguf";too_large.touch();os.truncate(too_large,SIZE+1)
        link=d/"link.gguf";link.symlink_to(m)
        for args in [(wrong,SHA,1,0,*ids),(too_large,SHA,1,0,*ids),(link,SHA,1,0,*ids),(m,"0"*64,1,0,*ids),(m,SHA,0,0,*ids),(m,SHA,1,0,"32000")]:
            run("mac-snapshot-run",*args,ok=False,env=env)
        assert not list(tmp.rglob("*")) and digest(m)==SHA and src.read_bytes()==b"REPLACED"
    result={**expected,"status":"passed","binary_sha256":digest(b),"actual_disposable_external_overwrite_truncate_replace_survived":True,"original_model_unchanged":True,
            "observed_whole_process_rss_bytes":rss_kib*1024,"negative_cli_cases":6,"no_named_snapshot_left":True,
            "large_models_qualified":False,"default_mmap_changed":False}
    wire=json.dumps(result,sort_keys=True);print(wire)
    if a.output:a.output.write_text(wire+"\n")
if __name__=="__main__":main()
