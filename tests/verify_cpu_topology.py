#!/usr/bin/env python3
"""Actual restricted-process CPU observation and admission witness, Linux."""
import argparse, json, os, pathlib, subprocess
p=argparse.ArgumentParser();p.add_argument("--binary",required=True,type=pathlib.Path);p.add_argument("--tiny",required=True,type=pathlib.Path)
a=p.parse_args()
cpu=min(os.sched_getaffinity(0))
command_prefix=["taskset","-c",str(cpu),str(a.binary.resolve())]
def run(*args,ok=True):
    r=subprocess.run([*command_prefix,*map(str,args)],capture_output=True,timeout=60)
    assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[:300])
    if not ok:assert not r.stdout
    return r.stdout
o=json.loads(run("cpu-topology"))
assert o["allowed_cpus"]==[cpu] and o["allowed_logical_cores"]==1
def parse_list(raw):
    values=[]
    for item in raw.split(','):
        part=item.split('-');lo=int(part[0]);hi=int(part[-1]);values.extend(range(lo,hi+1))
    return values
status=pathlib.Path('/proc/self/status').read_text()
mems=next((line.split(':',1)[1].strip() for line in status.splitlines() if line.startswith('Mems_allowed_list:')),None)
assert o['allowed_memory_nodes']==(parse_list(mems) if mems else None)
if o['numa_nodes'] is not None:
    for row in o['numa_nodes']:
        base=pathlib.Path('/sys/devices/system/node')/('node'+str(row['node']))
        assert row['allowed_cpus']==([cpu] if cpu in parse_list((base/'cpulist').read_text().strip()) else [])
        assert row['allocation_budget_certified'] is False
        path=base/'meminfo'
        if path.is_file():
            meminfo_prefix='Node '+str(row['node'])+' MemTotal:'
            total=next((int(line.split(':',1)[1].strip().split()[0])*1024 for line in path.read_text().splitlines() if line.startswith(meminfo_prefix)),None)
            assert row['kernel_memory_total_bytes']==total
        free=row['kernel_memory_free_bytes'];total=row['kernel_memory_total_bytes']
        assert free is None or (total is not None and 0<=free<=total)

opts=["--model",a.tiny.resolve(),"--sha256","2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6","--max-tokens",1,"--threads",1,"--ids",1]
assert run("generate",*opts)==run("cpu-policy-run",cpu,1,"inherit","inherit","cpu","cpu",*opts)==b"9038\n"
run("cpu-policy-run",cpu,2,"inherit","inherit","cpu","cpu",*opts,ok=False)
run("cpu-policy-run",cpu,1,"spread","inherit","cpu","cpu",*opts,ok=False)
run("cpu-policy-run",cpu,1,"inherit","high","cpu","cpu",*opts,ok=False)
run("cpu-policy-run",cpu,1,"inherit","inherit","gpu","cpu",*opts,ok=False)
print(json.dumps({"schema":1,"passed":True,"taskset_cpu":cpu,"observations":o,"ordinary_generation_unchanged":True,"unsupported_controls_refused":True},indent=2))
