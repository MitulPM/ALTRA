#!/usr/bin/env python3
"""Actual Linux calling-thread nice lowering with independent live /proc."""
import argparse,hashlib,json,os,select,subprocess
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def nice_stat(pid,tid=None):
    path=Path(f"/proc/{pid}/stat" if tid is None else f"/proc/{pid}/task/{tid}/stat")
    return int(path.read_text().rsplit(")",1)[1].split()[16])
def verify(binary,model):
    assert digest(model)==SHA
    owner=os.getpriority(os.PRIO_PROCESS,0);affinity=sorted(os.sched_getaffinity(0));cpu=affinity[0]
    assert 0<=owner<=12
    opts=["--model",model,"--sha256",SHA,"--mode","scalar","--context",128,"--max-tokens",32,"--threads",1,"--ids",1,9038,2501]
    prefix=["taskset","-c",str(cpu),str(binary)]
    def cli(*args,ok=True,initial_delta=0):
        def prepare():
            if initial_delta:os.nice(initial_delta)
        r=subprocess.run([*prefix,*map(str,args)],capture_output=True,timeout=120,preexec_fn=prepare)
        assert r.returncode==(0 if ok else 2),(args[0],r.returncode,r.stderr[-1200:],r.stdout[:100])
        if not ok:assert not r.stdout and b"ALTRA cpu-priority-applied" not in r.stderr
        return r
    baseline=cli("generate",*opts).stdout
    inherited=cli("cpu-policy-run",cpu,1,"inherit","inherit","cpu","cpu",*opts)
    assert inherited.stdout==baseline and b"ALTRA cpu-priority-applied" not in inherited.stderr
    rows=[]
    for initial,add in [(0,3),(2,5)]:
        before=owner+initial;expected=before+add
        def prepare():
            if initial:os.nice(initial)
        proc=subprocess.Popen([*prefix,"cpu-policy-run",str(cpu),"1","inherit",f"nice+{add}","cpu","cpu",*map(str,opts)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,preexec_fn=prepare)
        try:
            # Independent pre-change value (same child PID, before the
            # verified artifact scan and the explicit native setpriority).
            starting=nice_stat(proc.pid)
            assert starting==before,(starting,before)
            applied=None
            for _ in range(30):
                assert select.select([proc.stderr],[],[],30)[0], "native priority receipt timeout"
                line=proc.stderr.readline()
                if not line:break
                if line.startswith(b"ALTRA cpu-priority-applied "):
                    applied=json.loads(line.split(b"ALTRA cpu-priority-applied ",1)[1]);break
            assert applied is not None,(proc.poll(),proc.stderr.read()[-800:] if proc.poll() is not None else "")
            assert applied["tid"]==proc.pid and applied["before_nice"]==before and applied["effective_nice"]==expected and applied["requested_nice_increase"]==add
            assert applied["getpriority_and_proc_verified"] and not applied["other_threads_or_processes_changed"] and not applied["host_settings_changed"] and not applied["fallback"]
            observed=nice_stat(proc.pid,applied["tid"]);kernel=os.getpriority(os.PRIO_PROCESS,applied["tid"])
            assert observed==kernel==expected,(observed,kernel,expected)
            existing_threads={int(x.name):nice_stat(proc.pid,int(x.name)) for x in Path(f"/proc/{proc.pid}/task").iterdir()}
            # A pre-existing task pool may be present; only the caller may
            # be setpriority'd by this scoped single-worker command.
            assert all(n==before for t,n in existing_threads.items() if t!=proc.pid)
            out,rest=proc.communicate(timeout=120)
            assert proc.returncode==0,(proc.returncode,rest[-1000:]);assert out==baseline
            done=[json.loads(x.split(b"ALTRA cpu-priority-complete ",1)[1]) for x in rest.splitlines() if x.startswith(b"ALTRA cpu-priority-complete ")]
            assert len(done)==1 and done[0]["tid"]==proc.pid and done[0]["effective_nice"]==expected and done[0]["verified_after_generation"] and not done[0]["restore_attempted"] and done[0]["expires_with_cli_process"]
            rows.append(dict(before=before,after=expected,independent_proc_before=starting,independent_proc_after=observed,independent_getpriority=kernel,observed_other_threads=len(existing_threads)-1,applied=applied,completed=done[0]))
        finally:
            if proc.poll() is None:proc.kill();proc.communicate()
    denied=0
    for priority in ["nice-1","nice+0","nice+20","nice+01","high","nice+-2","nice+1.5"]:
        cli("cpu-policy-run",cpu,1,"inherit",priority,"cpu","cpu",*opts,ok=False);denied+=1
    cli("cpu-policy-run",cpu,1,"inherit","nice+2","cpu","cpu",*opts,ok=False,initial_delta=18-owner);denied+=1
    for batch,numa,device,opts2 in [(2,"inherit","cpu",opts),(1,"spread","cpu",opts),(1,"inherit","gpu",opts),(1,"inherit","cpu",[("fast" if x=="scalar" else x) for x in opts]),(1,"inherit","cpu",[("0"*64 if x==SHA else x) for x in opts])]:
        cli("cpu-policy-run",cpu,batch,numa,"nice+1","cpu",device,*opts2,ok=False);denied+=1
    assert os.getpriority(os.PRIO_PROCESS,0)==owner and sorted(os.sched_getaffinity(0))==affinity and digest(model)==SHA
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=SHA,caller_nice_unchanged=owner,caller_affinity_unchanged=True,actual_output_ids=list(map(int,baseline.split())),cases=rows,refusals=denied,inherited_equal_output=True,scope="Linux calling-thread Tiny scalar",source_unchanged=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);a=p.parse_args();print(json.dumps(verify(a.binary.resolve(),a.tiny.resolve()),sort_keys=True))
