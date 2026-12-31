#!/usr/bin/env python3
"""Actual restricted-process CPU observation and admission witness, Linux."""
import argparse, json, os, pathlib, subprocess
p=argparse.ArgumentParser();p.add_argument("--binary",required=True,type=pathlib.Path);p.add_argument("--tiny",required=True,type=pathlib.Path)
a=p.parse_args()
cpu=min(os.sched_getaffinity(0))
prefix=["taskset","-c",str(cpu),str(a.binary.resolve())]
def run(*args,ok=True):
    r=subprocess.run([*prefix,*map(str,args)],capture_output=True,timeout=60)
    assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[:300])
    if not ok:assert not r.stdout
    return r.stdout
o=json.loads(run("cpu-topology"))
assert o["allowed_cpus"]==[cpu] and o["allowed_logical_cores"]==1
opts=["--model",a.tiny.resolve(),"--sha256","2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6","--max-tokens",1,"--threads",1,"--ids",1]
assert run("generate",*opts)==run("cpu-policy-run",cpu,1,"inherit","inherit","cpu","cpu",*opts)==b"9038\n"
run("cpu-policy-run",cpu,2,"inherit","inherit","cpu","cpu",*opts,ok=False)
run("cpu-policy-run",cpu,1,"spread","inherit","cpu","cpu",*opts,ok=False)
run("cpu-policy-run",cpu,1,"inherit","high","cpu","cpu",*opts,ok=False)
run("cpu-policy-run",cpu,1,"inherit","inherit","gpu","cpu",*opts,ok=False)
print(json.dumps({"schema":1,"passed":True,"taskset_cpu":cpu,"observations":o,"ordinary_generation_unchanged":True,"unsupported_controls_refused":True},indent=2))
