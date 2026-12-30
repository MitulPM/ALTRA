#!/usr/bin/env python3
"""Independent CPU sustained qualification runner; explicit short smoke mode.

Sustained means at least 600 s per condition (paired scalar/fast interleaving),
not automatically a thermally stabilized laptop result. Only local disposable
bounded CPU/RAM pressure is generated. Never changes OS or hardware settings.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time

MODEL_SHA = "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
CASES = {
    (1,): [9038,2501,263,931,29892,727,471,263],
    (1,9038,2501): [263,931,29892,727,471,263,2217,7826],
    (1,306,1724): [471,278,8760,29889,739,471,263,1407],
}
ENV = {"PATH":"/usr/bin:/bin","LC_ALL":"C","OMP_NUM_THREADS":"1"}
MAX_CAPTURE = 262144
MIB = 1024*1024

def identity(path):
    a=path.stat()
    with path.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
    b=path.stat()
    if (a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns,a.st_ctime_ns)!=(b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns,b.st_ctime_ns):
        raise ValueError("file changed during hashing")
    return {"path":str(path),"sha256":digest,"bytes":a.st_size}

def emit(file,obj):
    file.write(json.dumps(obj,allow_nan=False,separators=(",",":"))+"\n")
    file.flush()

def parse_profile(raw,mode,expected):
    lines=raw.decode("utf-8",errors="strict").splitlines()
    if not lines or not lines[0].startswith("ALTRA phase-profile "):
        raise ValueError("missing phase profile")
    fields=dict(x.split("=",1) for x in lines[0].split()[2:])
    if fields.get("schema")!="2" or fields.get("model")!="tinystories-q8" or fields.get("mode")!=("cpu-simd" if mode=="fast" else "cpu-scalar"):
        raise ValueError("wrong phase profile schema or mode")
    keys=("setup_ns","prefill_ns","first_token_ready_ns","end_to_end_in_process_ns","prompt_count","output_count","worker_cap")
    info={key:int(fields[key]) for key in keys}
    if any(info[x]<=0 for x in keys) or info["worker_cap"]!=1:
        raise ValueError("invalid phase duration/count")
    if info["setup_ns"]+info["prefill_ns"]>info["first_token_ready_ns"] or info["first_token_ready_ns"]>info["end_to_end_in_process_ns"]:
        raise ValueError("invalid chronology")
    tokens=[]
    decode=[]
    memory={}
    for line in lines[1:]:
        if line.startswith("committed_token="):
            tokens.append(int(line.split("=",1)[1]))
        elif line.startswith("decode_token_index="):
            d=dict(x.split("=",1) for x in line.split())
            if int(d["decode_token_index"])!=len(decode)+1 or int(d["elapsed_ns"])<=0:
                raise ValueError("invalid decode sequence")
            decode.append(int(d["elapsed_ns"]))
        elif line.startswith("memory "):
            memory={k:(None if v=="unknown" else int(v)) for k,v in (x.split("=",1) for x in line.split()[1:])}
    if len(tokens)!=info["output_count"] or len(decode)!=len(tokens)-1:
        raise ValueError("invalid committed output accounting")
    if tokens!=expected:
        raise ValueError(f"quality mismatch: {tokens}")
    if info["first_token_ready_ns"]+sum(decode)>info["end_to_end_in_process_ns"]:
        raise ValueError("intervals exceed run")
    return {"phase_ns":info,"decode_inter_token_ns":decode,"tokens":tokens,"memory":memory}

def invoke(binary,model,mode,ids):
    argv=[str(binary),"tiny-profile-run",str(model),"8",mode,*map(str,ids)]
    begin=time.monotonic_ns()
    try:
        p=subprocess.run(argv,env=ENV,capture_output=True,stdin=subprocess.DEVNULL,timeout=30,check=False)
    except subprocess.TimeoutExpired as e:
        return {"status":"timeout","wall_ns":time.monotonic_ns()-begin,"argv":argv,
                "stdout_hex":(e.stdout or b"")[:MAX_CAPTURE].hex(),"stderr_hex":(e.stderr or b"")[:MAX_CAPTURE].hex()}
    except OSError as e:
        return {"status":"launch_error","wall_ns":time.monotonic_ns()-begin,"argv":argv,"error":str(e)}
    row={"status":"nonzero_exit" if p.returncode else "success","wall_ns":time.monotonic_ns()-begin,
        "argv":argv,"returncode":p.returncode,"stdout_hex":p.stdout[:MAX_CAPTURE].hex(),"stderr_hex":p.stderr[:MAX_CAPTURE].hex()}
    if len(p.stdout)>MAX_CAPTURE or len(p.stderr)>MAX_CAPTURE:
        row["status"]="capture_truncated"
    elif p.returncode==0:
        try:
            row.update(parse_profile(p.stdout,mode,CASES[ids]))
            if row["phase_ns"]["prompt_count"]!=len(ids):
                raise ValueError("prompt count mismatch")
        except (ValueError,UnicodeError,KeyError) as e:
            row["status"]="invalid_profile_or_quality"
            row["error"]=str(e)
    return row

def available_bytes():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1])*1024
    except (OSError,ValueError): pass
    return None

def pressure_worker(mib, duty_pct):
    """One cooperative CPU worker and a fixed, page-touched memory block."""
    buf=bytearray(mib*MIB)
    for i in range(0,len(buf),4096): buf[i]=(i//4096)%251
    print("ready",flush=True)
    window=20_000_000
    while True:
        begin=time.monotonic_ns()
        while time.monotonic_ns()-begin<window*duty_pct//100:
            # Real application CPU activity; no external process or device effects.
            if buf: buf[(time.monotonic_ns()%len(buf))] ^= 1
        remaining=max(0,window-(time.monotonic_ns()-begin))
        time.sleep(remaining/1e9)

def start_pressure(mib,duty):
    available=available_bytes()
    if available is None or available < (mib+256)*MIB:
        raise RuntimeError("pressure fixture refused: insufficient observed host headroom")
    # On cgroup v2 root, ensure any visible finite cap leaves headroom. Unknown
    # nested cgroup identity remains a diagnostic limitation, not authorization.
    try:
        cap=Path("/sys/fs/cgroup/memory.max").read_text().strip()
        current=Path("/sys/fs/cgroup/memory.current").read_text().strip()
        if cap!="max" and int(cap)-int(current)<(mib+256)*MIB:
            raise RuntimeError("pressure fixture refused by cgroup cap")
    except FileNotFoundError: pass
    p=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"--pressure-worker",str(mib),str(duty)],
        env=ENV,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL)
    # Bounded readiness wait using selectors to avoid a blocked read.
    import selectors
    sel=selectors.DefaultSelector()
    try:
        sel.register(p.stdout,selectors.EVENT_READ)
        if not sel.select(timeout=5) or p.stdout.readline()!=b"ready\n" or p.poll() is not None:
            raise RuntimeError("pressure fixture did not become ready")
        return p
    except BaseException:
        p.terminate()
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: p.kill();p.wait()
        raise
    finally: sel.close()

def stop_pressure(p):
    if p is not None:
        if p.poll() is None: p.terminate()
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: p.kill();p.wait()
        if p.stdout: p.stdout.close()

def run_condition(out,binary,model,condition,seconds,smoke,pressure_mib,duty):
    worker=None
    try:
        if condition=="pressure": worker=start_pressure(pressure_mib,duty)
        emit(out,{"type":"condition_start","condition":condition,"monotonic_ns":time.monotonic_ns(),
                "pressure":{"bytes":pressure_mib*MIB if worker else 0,"cpu_duty_pct":duty if worker else 0}})
        # Each measured work cycle alternates order, rotating frozen prompts.
        # Warm each path once before the measured interval; preserve results.
        warm_case=next(iter(CASES))
        for mode in ("scalar","fast"):
            row=invoke(binary,model,mode,warm_case)
            emit(out,{"type":"sample","condition":condition,"phase":"warmup","pair":0,"mode":mode,"prompt_ids":list(warm_case),**row})
            if row["status"]!="success":
                return {"condition":condition,"status":"warmup_failed","accepted":False}
        begin=time.monotonic_ns()
        records={"scalar":[],"fast":[]}
        failures=0
        pair=0
        case_list=list(CASES)
        while pair<5 or time.monotonic_ns()-begin < seconds*10**9:
            pair+=1
            case=case_list[(pair-1)%len(case_list)]
            order=("scalar","fast") if pair%2 else ("fast","scalar")
            for mode in order:
                row=invoke(binary,model,mode,case)
                emit(out,{"type":"sample","condition":condition,"phase":"measured","pair":pair,
                        "mode":mode,"prompt_ids":list(case),**row})
                if row["status"]=="success": records[mode].append(row["phase_ns"]["end_to_end_in_process_ns"])
                else: failures+=1
            # Abort repeated hard failures instead of silently measuring 10 min of broken work.
            if failures>=4: break
            if worker and worker.poll() is not None:
                return {"condition":condition,"status":"pressure_worker_exited","accepted":False}
        elapsed=time.monotonic_ns()-begin
        accepted=failures==0 and pair>=5 and elapsed>=seconds*10**9
        result={"condition":condition,"status":"smoke_only" if smoke and accepted else "sustained_observed" if accepted else "unqualified",
                "wall_ns":elapsed,"measured_pairs":pair,"failures":failures,"accepted":accepted,
                "thermally_stabilized":None,"laptop_qualification":False}
        if accepted:
            result["internal_phase_median_ns"]={m:statistics.median(records[m]) for m in records}
            result["internal_phase_min_ns"]={m:min(records[m]) for m in records}
            result["internal_phase_max_ns"]={m:max(records[m]) for m in records}
        return result
    except (OSError,RuntimeError) as e:
        return {"condition":condition,"status":"pressure_or_runtime_failure","accepted":False,"error":str(e)}
    finally: stop_pressure(worker)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary",type=Path,required=True)
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--duration-seconds",type=int,default=600)
    parser.add_argument("--smoke-seconds",type=int)
    parser.add_argument("--pressure-mib",type=int,default=32)
    parser.add_argument("--cpu-duty-pct",type=int,default=20)
    args=parser.parse_args()
    smoke=args.smoke_seconds is not None
    seconds=args.smoke_seconds if smoke else args.duration_seconds
    if not ((1<=seconds<=60) if smoke else (600<=seconds<=3600)) or not 1<=args.pressure_mib<=128 or not 1<=args.cpu_duty_pct<=50:
        parser.error("invalid duration or bounded pressure configuration")
    binary=args.binary.resolve(strict=True)
    model=args.model.resolve(strict=True)
    before=[identity(binary),identity(model)]
    if before[1]["sha256"]!=MODEL_SHA: parser.error("pinned Stories Q8_0 fixture required")
    with args.output.open("x",encoding="utf-8") as out:
        emit(out,{"type":"manifest","schema":1,"identities":before,"capture":"explicit synthetic fixture prompt IDs",
            "host_os":platform.system(),"host_kernel":platform.release(),"architecture":platform.machine(),
            "logical_affinity":len(os.sched_getaffinity(0)),"duration_seconds_per_condition":seconds,
            "smoke_only":smoke,"environment":ENV,"cache_policy":"fresh process, OS page cache uncontrolled",
            "quality_reference":"frozen independent NumPy dequantized FP32 greedy outputs",
            "cases":[{"prompt_ids":list(k),"oracle_ids":v} for k,v in CASES.items()],
            "external_comparison":"unavailable for identical phase boundary; no GPU/laptop claim"})
        results=[]
        for condition in ("normal","pressure"):
            result=run_condition(out,binary,model,condition,seconds,smoke,args.pressure_mib,args.cpu_duty_pct)
            results.append(result)
            emit(out,{"type":"condition_summary",**result})
        stable=[identity(binary),identity(model)]==before
        summary={"type":"summary","input_hashes_stable":stable,"smoke_only":smoke,
                 "sustained_runs_observed":not smoke and stable and all(x["accepted"] for x in results),
                 "quality_passed":stable and all(x["accepted"] for x in results),"conditions":results,
                 "laptop_qualified":False}
        emit(out,summary)
    print(json.dumps(summary,indent=2))
    return 0 if summary["quality_passed"] else 1

if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--pressure-worker":
        m,d=map(int,sys.argv[2:])
        if not 1<=m<=128 or not 1<=d<=50:raise SystemExit(2)
        pressure_worker(m,d)
    else: raise SystemExit(main())
