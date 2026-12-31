#!/usr/bin/env python3
"""Actual Linux per-calling-thread scheduling class, independent kernel observations."""
import argparse,hashlib,json,os,select,subprocess
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def proc_state(pid,tid):
    slots=Path(f"/proc/{pid}/task/{tid}/stat").read_text().rsplit(")",1)[1].split()
    return {"nice":int(slots[16]),"rt_priority":int(slots[37]),"policy":int(slots[38])}
def verify(binary,model):
    assert digest(model)==SHA and os.sched_getscheduler(0)==os.SCHED_OTHER
    # Independent OS values, prior user process not modified.
    parent={"policy":os.sched_getscheduler(0),"priority":os.sched_getparam(0).sched_priority,"nice":os.getpriority(os.PRIO_PROCESS,0),"affinity":sorted(os.sched_getaffinity(0))}
    cpu=parent["affinity"][0];prefix=["taskset","-c",str(cpu),str(binary)]
    opts=["--model",model,"--sha256",SHA,"--mode","scalar","--context",128,"--max-tokens",32,"--threads",1,"--ids",1,9038,2501]
    def prepare(mode):
        # Applies to the independent disposable test child only, not caller.
        if mode!=os.SCHED_OTHER:os.sched_setscheduler(0,mode,os.sched_param(0))
    def cli(args,ok=True,initial=os.SCHED_OTHER):
        p=subprocess.run([*prefix,*map(str,args)],preexec_fn=lambda:prepare(initial),capture_output=True,timeout=120)
        assert p.returncode==(0 if ok else 2),(p.returncode,p.stderr[-1500:])
        if not ok:assert not p.stdout and b"ALTRA cpu-schedule-applied" not in p.stderr
        return p
    base=cli(["generate",*opts]).stdout;assert len(base.split())>0
    def policy(mode,options=opts,batch=1,numa="inherit",backend="cpu",device="cpu"):
        return ["cpu-policy-run",cpu,batch,numa,mode,backend,device,*options]
    inherited=cli(policy("inherit"));assert inherited.stdout==base and b"ALTRA cpu-schedule-applied" not in inherited.stderr
    rows=[]
    for initial,mode,expected in [(os.SCHED_OTHER,"sched-batch",os.SCHED_BATCH),(os.SCHED_OTHER,"sched-idle",os.SCHED_IDLE),(os.SCHED_BATCH,"sched-idle",os.SCHED_IDLE),(os.SCHED_IDLE,"sched-idle",os.SCHED_IDLE)]:
        p=subprocess.Popen([*prefix,*map(str,policy(mode))],preexec_fn=lambda:prepare(initial),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            before=proc_state(p.pid,p.pid);assert before=={"nice":parent["nice"],"rt_priority":0,"policy":initial},before
            applied=None
            for _ in range(30):
                assert select.select([p.stderr],[],[],15)[0],"schedule receipt timed out"
                line=p.stderr.readline()
                if not line:break
                if line.startswith(b"ALTRA cpu-schedule-applied "):
                    applied=json.loads(line.split(b"ALTRA cpu-schedule-applied ",1)[1]);break
            assert applied is not None,(p.poll(),p.stderr.read()[-800:] if p.poll() is not None else "running")
            assert applied["tid"]==p.pid and applied["before_policy"]==initial and applied["effective_policy"]==expected and applied["static_priority"]==0
            assert applied["nice_unchanged"] and applied["os_readback_verified"] and not applied["other_threads_or_processes_changed"] and not applied["host_settings_changed"] and not applied["fallback"] and applied["energy_measurement"] is None
            after=proc_state(p.pid,p.pid);independent=os.sched_getscheduler(p.pid)
            assert after=={"nice":parent["nice"],"rt_priority":0,"policy":expected} and independent==expected and os.sched_getparam(p.pid).sched_priority==0
            other=[proc_state(p.pid,int(t.name)) for t in Path(f"/proc/{p.pid}/task").iterdir() if int(t.name)!=p.pid]
            assert all(x==before for x in other)
            stdout,stderr=p.communicate(timeout=120)
            done=[json.loads(x.split(b"ALTRA cpu-schedule-complete ",1)[1]) for x in stderr.splitlines() if x.startswith(b"ALTRA cpu-schedule-complete ")]
            assert p.returncode==0 and stdout==base and len(done)==1,(p.returncode,stderr[-1200:])
            assert done[0]["effective_policy"]==expected and done[0]["tid"]==p.pid and done[0]["verified_after_generation"] and not done[0]["restore_attempted"] and done[0]["expires_with_cli_process"]
            rows.append({"before_proc":before,"after_proc":after,"independent_scheduler":independent,"other_thread_count":len(other),"applied":applied,"complete":done[0]})
        finally:
            if p.poll() is None:p.kill();p.communicate()
    count=0
    for mode in ["sched-other","sched-fifo","sched-rr","sched-deadline","SCHED_BATCH","sched-idle "]:
        cli(policy(mode),ok=False);count+=1
    cli(policy("sched-batch"),ok=False,initial=os.SCHED_IDLE);count+=1
    for args in [policy("sched-idle",batch=2),policy("sched-idle",numa="spread"),policy("sched-idle",backend="gpu"),policy("sched-idle",options=[("fast" if x=="scalar" else x) for x in opts]),policy("sched-idle",options=[("0"*64 if x==SHA else x) for x in opts])]:
        cli(args,ok=False);count+=1
    assert digest(model)==SHA and os.sched_getscheduler(0)==parent["policy"] and os.sched_getparam(0).sched_priority==parent["priority"] and os.getpriority(os.PRIO_PROCESS,0)==parent["nice"] and sorted(os.sched_getaffinity(0))==parent["affinity"]
    return {"schema":1,"binary_sha256":digest(binary),"model_sha256":SHA,"scope":"actual Linux calling-thread Tiny scalar; explicit non-real-time policy classes","cases":rows,"refusals":count,"exact_ids":list(map(int,base.split())),"caller_unchanged":True,"source_unchanged":True,"energy_or_latency_measured":False,"physical_gpu_qualified":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);a=p.parse_args();print(json.dumps(verify(a.binary.resolve(),a.tiny.resolve()),sort_keys=True))
