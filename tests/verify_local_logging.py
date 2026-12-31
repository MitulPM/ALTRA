#!/usr/bin/env python3
"""Actual native logged generation, default privacy, levels, rotation and refusals."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("model",type=Path);p.add_argument("--expect-empty-env",action="store_true")
a=p.parse_args();binary=str(a.binary.resolve());model=str(a.model.resolve())
with open(model,"rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
args=["--model",model,"--sha256",SHA,"--max-tokens","3","--ids","1","9038","2501"]
env_marker="synthetic-private-env-marker"
probe_env=dict(os.environ,ALTRA_HTTP_TOKEN=env_marker,OPENAI_API_KEY=env_marker,ALTRA_LOG_TEST_PASSWORD=env_marker)
def call(*x,ok=True):
    r=subprocess.run([binary,*map(str,x)],capture_output=True,timeout=150,env=probe_env)
    assert (r.returncode==0)==ok,(x,r.returncode,r.stdout[:500],r.stderr[:500])
    if not ok:assert not r.stdout,(x,r.stdout[:500])
    return r
def j(*x):return json.loads(call(*x).stdout)
def segments(d):
    rows=[]
    for f in d.glob("segment-*.log"):
        assert f.stat().st_mode&0o077==0 and f.stat().st_nlink==1
        b=f.read_bytes()
        events=[json.loads(line) for line in b.splitlines()]
        assert events[0]["kind"]=="altra-log-segment"
        for e in events[1:]:
            assert e["schema"]==1 and e["level"] in ("error","warn","info","debug")
            assert datetime.fromisoformat(e["timestamp"].replace("Z","+00:00")).tzinfo is not None
        rows.append((events[0]["sequence"],b,events[1:]))
    return sorted(rows)
def latest(d):return segments(d)[-1][2]
def status(d):return j("logs-status",d)
def check_bounds(d):
    st=status(d);seg=segments(d)
    assert len(seg)==st["committed_files"]<=st["retain_files"]
    assert all(len(data)<=st["file_bytes_max"] for _,data,_ in seg)
    assert sum(len(data) for _,data,_ in seg)==st["committed_bytes"]<=st["payload_quota_bytes"]
    assert [i for i,_,_ in seg]==list(range(st["latest_sequence"]-len(seg)+1,st["latest_sequence"]+1))
with tempfile.TemporaryDirectory(prefix="altra-log-proof-") as td:
    root=Path(td);d=root/"jsonl";textdir=root/"text"
    ordinary=call("generate",*args).stdout
    assert ordinary==b"263\n931\n29892\n" and not d.exists()
    call("logs-init",root/"too-small","jsonl","2047","2",ok=False)
    assert j("logs-init",d,"jsonl","2048","2")["created_private_log_store"]
    assert status(d)["committed_files"]==0
    call("logs-init",d,"jsonl","2048","2",ok=False)
    secret="private-marker-12345"
    out=call("generate","--log",d,"info","redacted","--model",model,"--sha256",SHA,"--max-tokens","2","--prompt",secret,"--output","ids")
    ev=latest(d)[0]
    assert ev["event"]=="generation-complete" and ev["content"] is None
    assert ev["details"]["input_source"]=="argv-text"
    all_data=b"".join(x[1] for x in segments(d))
    assert secret.encode() not in all_data and env_marker.encode() not in all_data and model.encode() not in all_data and str(root).encode() not in all_data
    assert call("generate","--log",d,"info","redacted",*args).stdout==ordinary
    assert latest(d)[0]["content"] is None
    assert status(d)["latest_sequence"]==2
    # Lower verbosity suppresses successful invocation segments.
    assert call("generate","--log",d,"error","redacted",*args).stdout==ordinary
    assert call("generate","--log",d,"warn","redacted",*args).stdout==ordinary
    assert status(d)["latest_sequence"]==2
    r=call("generate","--log",d,"error","redacted","--model",model,"--gpu-layers",secret,"--ids","1",ok=False)
    ev=latest(d)[0]
    assert ev["level"]=="error" and ev["code"]=="backend-option-unsupported" and ev["remedy"]
    assert secret.encode() not in r.stderr and secret.encode() not in segments(d)[-1][1] and env_marker.encode() not in segments(d)[-1][1]
    assert [x[0] for x in segments(d)]==[2,3]
    call("generate","--log",d,"warn","redacted","--model",model,"--max-tokens","1","--mode","compat","--ids","1",ok=False)
    assert latest(d)[0]["code"]=="tiny-mode-unsupported"
    assert [x[0] for x in segments(d)]==[3,4]
    call("generate","--log",d,"error","redacted","--model",model,"--sha256","0"*64,"--max-tokens","1","--ids","1",ok=False)
    assert latest(d)[0]["code"]=="model-digest-mismatch"
    call("generate","--log",d,"error","redacted","--model",model,"--max-tokens","1","--ids","32000",ok=False)
    assert latest(d)[0]["code"]=="model-vocabulary-id-refused"
    # Explicit content policy is opt-in; actual native stdout is what is stored.
    content=call("generate","--log",d,"debug","content","--model",model,"--sha256",SHA,"--max-tokens","2","--prompt",secret,"--output","ids")
    events=latest(d)
    assert len(events)==2 and events[0]["level"]=="debug" and events[0]["content"] is None
    assert events[1]["content"]=={"input":secret,"output":content.stdout.decode()}
    check_bounds(d)
    # Quota and explicit error on unsupported logged input.
    call("generate","--log",d,"error","redacted","--model",model,"--stdin","--max-tokens","1",ok=False)
    assert latest(d)[0]["code"]=="logged-input-source-unsupported"
    check_bounds(d)
    # Pending file from interruption: generation refuses until explicit recovery.
    before={f.name:f.read_bytes() for f in d.glob("segment-*.log")}
    pending=d/"staging"/"pending.log";pending.write_bytes(b"disposable interrupted write");pending.chmod(0o600)
    assert status(d)["recovery_required"]
    call("generate","--log",d,"info","redacted",*args,ok=False)
    call("logs-recover",d,"not-confirmed",ok=False)
    assert pending.exists()
    assert j("logs-recover",d,"DISCARD-INCOMPLETE-LOG")["committed_segments_unchanged"]
    assert not pending.exists() and before=={f.name:f.read_bytes() for f in d.glob("segment-*.log")}
    # Concurrent logged invocations may refuse on lock contention; every
    # successful logged invocation emits actual output and unique sequence.
    start=status(d)["latest_sequence"]
    full=[binary,"generate","--log",str(d),"info","redacted",*args]
    with ThreadPoolExecutor(max_workers=2) as ex:
        results=list(ex.map(lambda _:subprocess.run(full,capture_output=True,timeout=150),range(2)))
    successes=sum(x.returncode==0 for x in results)
    assert successes>=1 and status(d)["latest_sequence"]==start+successes
    assert all(x.stdout==ordinary if x.returncode==0 else not x.stdout for x in results)
    check_bounds(d)
    env_empty_verified=False
    if a.expect_empty_env:
        # Only inspect the child of this test-owned logged generation. No real
        # credential is read or printed; the parent receives synthetic markers.
        invocation=[binary,"generate","--log",str(d),"info","redacted","--model",model,"--max-tokens","64","--ids","1"]
        proc=subprocess.Popen(invocation,env=probe_env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            for _ in range(1000):
                if proc.poll() is not None:break
                children=set()
                for task in Path(f"/proc/{proc.pid}/task").glob("*/children"):
                    try: children.update(task.read_text().split())
                    except (FileNotFoundError, ProcessLookupError, PermissionError):pass
                if not children:
                    # Some Linux sandboxes expose PPid but omit task/children.
                    # Identify only direct children through public process metadata;
                    # never read another process's environment.
                    for entry in Path("/proc").glob("[0-9]*"):
                        try:
                            parent=next(line.split()[1] for line in (entry/"status").read_text().splitlines() if line.startswith("PPid:"))
                            if parent==str(proc.pid):children.add(entry.name)
                        except (FileNotFoundError, ProcessLookupError, PermissionError, StopIteration):pass
                for pid in children:
                    try:
                        command=Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
                        if len(command)<2 or command[0]!=os.fsencode(binary) or command[1]!=b"generate":continue
                        env_bytes=Path(f"/proc/{pid}/environ").read_bytes()
                        if not env_bytes:
                            env_empty_verified=True;break
                        assert env_marker.encode() not in env_bytes,"synthetic secret inherited by native child"
                    except FileNotFoundError:pass
                if env_empty_verified:break
                time.sleep(.001)
            out,err=proc.communicate(timeout=150)
            assert proc.returncode==0 and out and env_empty_verified,(proc.returncode,env_empty_verified)
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
        check_bounds(d)
    # Text format escapes newlines, content only by opt-in; timestamp included.
    j("logs-init",textdir,"text","4096","2")
    msg="first-line\nsecond-line"
    textout=call("generate","--log",textdir,"info","content","--model",model,"--max-tokens","2","--prompt",msg,"--output","ids")
    lines=next(textdir.glob("segment-*.log")).read_text().splitlines()
    assert len(lines)==2 and lines[0].startswith("ALTRA_LOG_SEGMENT_V1 sequence=")
    assert "timestamp=" in lines[1] and "level=info" in lines[1]
    tr=json.loads(lines[1].split(" fields=",1)[1])
    assert tr["content"]=={"input":msg,"output":textout.stdout.decode()}
    # A symlink or hardlink at a managed slot refuses before generation; it
    # cannot authorize writing the target. Only disposable files are touched.
    external=root/"external.txt";external.write_text("unrelated-file")
    f=next(textdir.glob("segment-*.log"));f.unlink();f.symlink_to(external)
    call("generate","--log",textdir,"info","redacted",*args,ok=False)
    assert external.read_text()=="unrelated-file"
    f.unlink();os.link(external,f)
    call("generate","--log",textdir,"info","redacted",*args,ok=False)
    assert external.read_text()=="unrelated-file"
    with open(model,"rb") as original:assert hashlib.file_digest(original,"sha256").hexdigest()==SHA
print(json.dumps({"status":"passed","native_generation_stdout_exact":True,"ordinary_generation_no_log":True,
                  "verbosity_filters":True,"timestamp_rfc3339":True,"jsonl_and_text_rotating_quota":True,
                  "default_no_content_or_path_secrets":True,"synthetic_environment_secrets_not_logged":True,"native_child_empty_environment_verified":env_empty_verified,"explicit_content_matches_actual_stdout":True,
                  "exact_structured_unsupported_codes_and_remedies":True,
                  "pending_recovery_and_concurrency_safe":True,"symlink_hardlink_refused":True,
                  "external_model_and_unrelated_file_unchanged":True}))
