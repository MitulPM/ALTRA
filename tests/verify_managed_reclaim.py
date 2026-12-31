#!/usr/bin/env python3
"""Destructive managed-store reclaim is exercised ONLY on disposable copied model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("model",type=Path)
a=p.parse_args();binary=str(a.binary.resolve());orig=a.model.resolve()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(*args,code=0):
    r=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=90)
    assert r.returncode==code,(args,r.returncode,r.stderr)
    return r
def j(*args):return json.loads(run(*args).stdout)
def rec(*args):return j(*args)["record"]["revision_sha256"]
def head(d):return j("catalog-list",d)["catalog_head_sha256"]
def denied(*args):return run(*args,code=2)
assert sha(orig)==SHA
with tempfile.TemporaryDirectory(prefix="altra-reclaim-") as t:
    root=Path(t);source=root/"source.gguf";shutil.copyfile(orig,source)
    d=root/"managed";j("catalog-managed-init",d)
    x=rec("catalog-import",d,"one","new",source,SHA)
    y=rec("catalog-copy",d,"one",x,"two")
    blob=d/"blobs"/(SHA+".model")
    denied("catalog-release-history",d,SHA,head(d),"RELEASE-HISTORY")
    dead1=rec("catalog-remove",d,"one",x)
    denied("catalog-release-history",d,SHA,head(d),"RELEASE-HISTORY")
    dead2=rec("catalog-remove",d,"two",y)
    h=head(d)
    denied("catalog-reclaim",d,SHA,h,"RECLAIM-BLOB")
    denied("catalog-release-history",d,SHA,h,"not-confirmed")
    denied("catalog-release-history",d,SHA,x,"RELEASE-HISTORY")
    release=rec("catalog-release-history",d,SHA,h,"RELEASE-HISTORY")
    assert release==head(d) and blob.exists()
    row=j("catalog-list",d)["blobs"][0]
    assert row["active_refcount"]==0 and row["historical_refcount"]==0
    assert row["release_sequence"]>0 and not row["retained_for_rollback"]
    assert not j("catalog-history",d,"one")["models"][0]["rollback_eligible"]
    denied("catalog-rollback",d,"one",dead1,x)
    denied("catalog-reclaim",d,SHA,h,"RECLAIM-BLOB")
    denied("catalog-reclaim",d,SHA,release,"not-confirmed")
    # Hardlinks and symlinks are not store-owned unique blobs.
    link=root/"external-hardlink";os.link(blob,link)
    denied("catalog-reclaim",d,SHA,release,"RECLAIM-BLOB")
    assert link.exists() and sha(link)==SHA
    link.unlink()
    # Corrupt only disposable store bytes; exact digest is required.
    with blob.open("r+b") as f:
        f.seek(-1,2);b=f.read(1);f.seek(-1,2);f.write(bytes([b[0]^1]))
    denied("catalog-reclaim",d,SHA,release,"RECLAIM-BLOB")
    with blob.open("r+b") as f:
        f.seek(-1,2);f.write(b)
    assert sha(blob)==SHA
    assert j("catalog-reclaim",d,SHA,release,"RECLAIM-BLOB")["reclaimed"]
    assert not blob.exists() and sha(source)==sha(orig)==SHA
    assert j("catalog-reclaim",d,SHA,release,"RECLAIM-BLOB")["already_absent"]
    # Fresh physical import after release is allowed, historical rollback isn't.
    f=rec("catalog-import",d,"fresh","new",source,SHA)
    denied("catalog-rollback",d,"two",dead2,y)
    denied("catalog-reclaim",d,SHA,release,"RECLAIM-BLOB")
    deadf=rec("catalog-remove",d,"fresh",f)
    release2=rec("catalog-release-history",d,SHA,head(d),"RELEASE-HISTORY")
    # Race reclaim vs new incoming alias on exact same blob. Regardless order,
    # no active alias can reference a deleted blob.
    commands=[
      ["catalog-reclaim",str(d),SHA,release2,"RECLAIM-BLOB"],
      ["catalog-import",str(d),"racing","new",str(source),SHA],
    ]
    children=[subprocess.Popen([binary,*cmd],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for cmd in commands]
    results=[(child.communicate(timeout=90),child.returncode) for child in children]
    assert all(code in (0,2) for _,code in results),results
    assert any(code==0 for _,code in results),results
    models=j("catalog-list",d)["models"]
    if models:
        assert blob.exists() and sha(blob)==SHA
        assert j("catalog-show",d,"racing")["verified_now"]
    else:
        assert not blob.exists()
        rec("catalog-import",d,"racing","new",source,SHA)
    # Crash while a process holds the mutation lock: observe busy, kill process,
    # reenter after process termination. Use actual native byte import into a
    # fresh store; no external process is killed.
    crash_dir=root/"crash";j("catalog-managed-init",crash_dir)
    # A bounded sparse structural fixture lengthens the actual native copy
    # window so faster CI machines do not accidentally finish before the observer.
    crash_source=root/"crash-fixture.safetensors"
    size=128*1024*1024
    header=json.dumps({"payload":{"dtype":"U8","shape":[size],"data_offsets":[0,size]}},separators=(",",":")).encode()
    with crash_source.open("wb") as f:
        f.write(len(header).to_bytes(8,"little")+header)
        f.truncate(8+len(header)+size)
    crash_sha=sha(crash_source)
    child=subprocess.Popen([binary,"catalog-import",str(crash_dir),"interrupted","new",str(crash_source),crash_sha],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    observed=False
    def holds_native_kernel_lock(pid):
        # Observe real kernel-owned lock rather than repeatedly launching a
        # competing binary that can consume the entire fast copy window.
        try:
            return any(len(row)>5 and row[4]==str(pid) and row[3]=="WRITE"
                       for row in (line.split() for line in Path('/proc/locks').read_text().splitlines()))
        except OSError:
            return False
    try:
        deadline=time.monotonic()+10
        while child.poll() is None and time.monotonic()<deadline:
            if holds_native_kernel_lock(child.pid):
                try: child.send_signal(signal.SIGSTOP)
                except ProcessLookupError: break
                # Confirm the actual process is stopped and its lock remains
                # kernel-owned before asking the native competing command.
                for _ in range(500):
                    if child.poll() is not None: break
                    try: stopped=next(line for line in Path(f'/proc/{child.pid}/status').read_text().splitlines() if line.startswith('State:')).split()[1]=='T'
                    except (OSError,StopIteration): break
                    if stopped: break
                    time.sleep(.001)
                if holds_native_kernel_lock(child.pid):
                    res=subprocess.run([binary,"catalog-list",str(crash_dir)],capture_output=True,timeout=10)
                    assert res.returncode==2 and b"busy" in res.stderr,(res.returncode,res.stderr)
                    observed=True;child.kill();child.wait(timeout=10);break
                if child.poll() is None: child.send_signal(signal.SIGCONT)
            time.sleep(.0005)
    finally:
        if child.poll() is None:child.kill();child.wait(timeout=10)
    assert observed,"did not observe a native held kernel lock before process exit"
    post=j("catalog-list",crash_dir)
    if post["models"]:
        assert j("catalog-show",crash_dir,"interrupted")["verified_now"]
    else:
        rec("catalog-import",crash_dir,"interrupted","new",crash_source,crash_sha)
    assert sha(crash_source)==crash_sha and sha(source)==sha(orig)==SHA
print(json.dumps({"status":"passed","explicit_two_phase_release_then_reclaim":True,"zero_active_retained_refs":True,
                  "stale_cas_refused":True,"hardlink_and_corrupt_blob_refused":True,"physical_blob_unlinked":True,
                  "idempotent_retry":True,"old_rollback_refused_after_reimport":True,"concurrent_import_reclaim_safe":True,
                  "actual_native_lock_owner_killed_recovery_passed":True,"external_model_unchanged":True}))
