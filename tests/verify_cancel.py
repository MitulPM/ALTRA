#!/usr/bin/env python3
"""Disposable actual-process cancellation qualification for the opt-in ALTRA CLI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import time

EXPECTED=[263,931,29892,727,471,263,2217,7826]
ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C"}
MODEL_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"

def hashfile(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def live_cancel(binary,model,stage,sig,ids):
    cmd=[str(binary),"run-ids-cancellable",str(model),"32","fast","0",*ids]
    # Tiny loading may finish before the external observer is scheduled.
    # On Linux, share one allowed CPU and lower only the disposable child
    # priority for this boundary test. No production hooks/sleeps; the actual
    # signal and exact observed cancellation phase still decide acceptance.
    affinity=None
    controlled_cpu=None
    if stage=="loading" and hasattr(os,"sched_getaffinity") and hasattr(os,"sched_setaffinity"):
        affinity=os.sched_getaffinity(0)
        controlled_cpu=min(affinity)
        os.sched_setaffinity(0,{controlled_cpu})
    try:
        p=subprocess.Popen(cmd,env=ENV,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                           preexec_fn=(lambda:os.nice(10)) if affinity is not None else None)
    except BaseException:
        if affinity is not None:os.sched_setaffinity(0,affinity)
        raise
    sel=selectors.DefaultSelector()
    sent=False
    start=time.monotonic_ns()
    sent_ns=None
    raw={"stdout":bytearray(),"stderr":bytearray()}
    try:
        for name,pipe in (("stdout",p.stdout),("stderr",p.stderr)):
            sel.register(pipe,selectors.EVENT_READ,data=name)
        deadline=start+15_000_000_000
        while sel.get_map() and time.monotonic_ns()<deadline:
            for key,_ in sel.select(.05):
                b=os.read(key.fd,4096)
                if not b:
                    sel.unregister(key.fileobj)
                    continue
                raw[key.data].extend(b)
                target=(b"phase=loading" if stage=="loading" else b"status=running phase=prefill")
                ready=(bool(raw["stdout"].splitlines()) if stage=="decode" else target in raw["stderr"])
                if ready and not sent and p.poll() is None:
                    p.send_signal(sig)
                    sent_ns=time.monotonic_ns()
                    sent=True
        if p.poll() is None:
            p.kill()
        code=p.wait(timeout=5)
    finally:
        sel.close()
        if p.poll() is None:p.kill();p.wait()
        p.stdout.close()
        p.stderr.close()
        if affinity is not None:os.sched_setaffinity(0,affinity)
    text=raw["stderr"].decode("utf-8",errors="replace")
    lines=raw["stdout"].splitlines()
    tokens=[int(b) for b in lines if b.isdigit()]
    match=re.search(r"status=cancelled reason=(sigint|sigterm) phase=(loading|prefill|decode) committed_count=(\d+)",text)
    release= "status=released phase=cleanup" in text
    expected_code=130 if sig==signal.SIGINT else 143
    good=bool(sent and code==expected_code and match and match[1]==("sigint" if sig==signal.SIGINT else "sigterm")
        and match[2]==stage and int(match[3])==len(tokens)
        and "release_failed" not in text and len(tokens)==len(lines)
        and (release if stage!="loading" else True)
        and (not raw["stdout"] if stage!="decode" else bool(tokens) and tokens==EXPECTED[:len(tokens)]))
    return {"observer_cpu":controlled_cpu,"child_nice_increment":10 if affinity is not None else None,"stage_requested":stage,"signal":sig.name,"sent":sent,"exit":code,"status":"cooperative_cancel" if good else "unqualified",
            "tokens":tokens,"stdout_hex":raw["stdout"].hex(),"stderr":text,"signal_to_exit_ns":time.monotonic_ns()-sent_ns if sent_ns else None,
            "elapsed_ns":time.monotonic_ns()-start}

def clean_loading_window_miss(r):
    # A clean actual prefill cancellation can show the observer lost the
    # tiny loading window. Only retry that precise race, retaining the
    # complete attempt; no other failure is eligible for retry.
    return (r["stage_requested"]=="loading" and r["signal"]=="SIGTERM" and
            r["sent"] and r["exit"]==143 and not r["tokens"] and not r["stdout_hex"] and
            "status=running phase=loading committed_count=0" in r["stderr"] and
            "status=running phase=prefill committed_count=0" in r["stderr"] and
            "status=cancelled reason=sigterm phase=prefill committed_count=0" in r["stderr"] and
            "status=released phase=cleanup committed_count=0" in r["stderr"] and
            "release_failed" not in r["stderr"] and r["status"]=="unqualified")

def completed(binary,model):
    cmd=[str(binary),"run-ids-cancellable",str(model),"8","fast","0","1","9038","2501"]
    p=subprocess.run(cmd,env=ENV,capture_output=True,stdin=subprocess.DEVNULL,timeout=30)
    tokens=[int(x) for x in p.stdout.splitlines() if x.isdigit()]
    text=p.stderr.decode()
    ok=p.returncode==0 and tokens==EXPECTED and "status=completed phase=completed committed_count=8" in text and "status=released phase=cleanup" in text
    return {"status":"completed" if ok else "failed","exit":p.returncode,"tokens":tokens,"stderr":text}

def deadline(binary,model):
    cmd=[str(binary),"run-ids-cancellable",str(model),"8","fast","1","1","9038","2501"]
    p=subprocess.run(cmd,env=ENV,capture_output=True,stdin=subprocess.DEVNULL,timeout=30)
    text=p.stderr.decode()
    ok=p.returncode==124 and b"status=cancelled reason=deadline" in p.stderr and not p.stdout
    return {"status":"deadline" if ok else "failed","exit":p.returncode,"stdout_hex":p.stdout.hex(),"stderr":text}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary",type=Path,required=True)
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    binary=args.binary.resolve(strict=True);model=args.model.resolve(strict=True)
    before=hashfile(model)
    assert before==MODEL_SHA
    report={"schema":1,"binary_sha256":hashfile(binary),"model_sha256":before,
        "cancellation_boundaries":"synchronous loading/prefill/decode, no GPU or parallel guarantee",
        "runs":[],"loading_window_misses":[]}
    # Long prefill gives a deterministic in-boundary signal window.
    for stage,sig,ids in (("loading",signal.SIGTERM,["1","9038","2501"]),
                         ("prefill",signal.SIGTERM,["1"]+["9038","2501"]*24),
                         ("decode",signal.SIGINT,["1","9038","2501"])):
        row=live_cancel(binary,model,stage,sig,ids)
        if stage=="loading":
            # Do not rerun real logic defects, crashes or timeouts. Bound
            # observation retries; an exact loading cancellation is required.
            for _ in range(5):
                if not clean_loading_window_miss(row):break
                report["loading_window_misses"].append(row)
                row=live_cancel(binary,model,stage,sig,ids)
        report["runs"].append(row)
    report["deadline"]=deadline(binary,model)
    report["clean_restart"]=completed(binary,model)
    report["model_unchanged"]=hashfile(model)==before
    report["passed"]=report["model_unchanged"] and all(r["status"]=="cooperative_cancel" for r in report["runs"]) and report["deadline"]["status"]=="deadline" and report["clean_restart"]["status"]=="completed"
    with args.output.open("x") as f:json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2))
    return 0 if report["passed"] else 1

if __name__=="__main__":raise SystemExit(main())
