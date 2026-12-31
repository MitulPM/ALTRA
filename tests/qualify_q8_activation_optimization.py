#!/usr/bin/env python3
"""Three-way paired resident TinyStories task witness: baseline, candidate,
and official llama.cpp, all exact raw outputs, one CPU, no prompt reuse.
Only this exact CPU workload is evaluated; not a full performance gate.
"""
import argparse
import json
import os
import platform
import secrets
import statistics
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from contextlib import ExitStack
from qualify_resident_cpu import (
    PROFILE, identity, pinned_files, request, task, start_altra,
    wait_llama, ENV, CAPTURE_LIMIT, BUILD, COMMIT, Refused, load_profile
)

ENGINES=("baseline","candidate","llama")

def summarize(profile, rows, repeats, stable, clean):
    valid=stable and clean and repeats>=5 and len(rows)==(repeats+1)*len(profile["cases"])
    cases=[]
    for case in profile["cases"]:
        subset=[r for r in rows if r["case_id"]==case["id"]]
        exact=(len(subset)==repeats+1 and
               [(r["phase"],r["pair"]) for r in subset]==[("warmup",0)]+[("measured",i) for i in range(1,repeats+1)] and
               all(r["quality"]=="exact_tokens" and r["baseline"]["tokens"]==subset[0]["baseline"]["tokens"] and
                   all(r[e]["status"]=="success" and r[e].get("tokens")==r["baseline"]["tokens"] and
                       type(r[e].get("completed_request_ns")) is int and r[e]["completed_request_ns"]>0
                       for e in ENGINES) for r in subset))
        measurements=[r for r in subset if r["phase"]=="measured"]
        valid=valid and exact and len(measurements)==repeats
        result={"case_id":case["id"],"exact_measured_pairs":sum(r["quality"]=="exact_tokens" for r in measurements),
                "exact":exact,"measured_pairs":len(measurements)}
        if exact and len(measurements)==repeats:
            for e in ENGINES:
                times=[r[e]["completed_request_ns"] for r in measurements]
                result[e]={"median_ns":statistics.median(times),"min_ns":min(times),"max_ns":max(times),
                           "mad_ns":statistics.median(abs(x-statistics.median(times)) for x in times)}
            # No ratio if any token mismatch. Per-case paired improvements
            # relative to the unchanged ALTRA baseline, not a universal claim.
            gains=[(r["baseline"]["completed_request_ns"]-r["candidate"]["completed_request_ns"])/r["baseline"]["completed_request_ns"] for r in measurements]
            result["paired_baseline_latency_reduction_median"]=statistics.median(gains)
            result["paired_reduction_min"]=min(gains)
            result["paired_reduction_max"]=max(gains)
        cases.append(result)
    # Conservative local adoption threshold: all case paired medians >=5%;
    # no case counterexample in measured medians and strict equality.
    gain=valid and len(cases)==len(profile["cases"]) and all(
        r.get("paired_baseline_latency_reduction_median",0)>=.05 for r in cases)
    return {"matched_short_resident_task_observed":bool(valid),"local_optimization_gate_passed":bool(gain),
            "v8_performance_gate_passed":False,"cases":cases}

def run(baseline,candidate,server,model,profile,mhash,repeats,timeout):
    if not 5<=repeats<=20 or not 1<=timeout<=180:raise ValueError("invalid repeats or timeout")
    if not hasattr(os,"sched_getaffinity"):raise ValueError("Linux CPU affinity required")
    original=os.sched_getaffinity(0);cpu=min(original)
    paths={"baseline":baseline,"candidate":candidate,"llama":server,"model":model}
    identities={k:identity(v) for k,v in paths.items()}
    if identities["model"]["sha256"]!=profile["model_sha256"]:raise ValueError("pinned model mismatch")
    if identities["baseline"]["sha256"]==identities["candidate"]["sha256"]:raise ValueError("baseline and candidate same bytes")
    libs=pinned_files(server)
    version=subprocess.run([str(server),"--version"],env=ENV,capture_output=True,timeout=10,check=False)
    v=(version.stdout+version.stderr).decode(errors="replace")
    if version.returncode or f"build {BUILD}, commit {COMMIT}" not in v:raise ValueError("comparator mismatch")
    report={"schema":1,"profile":profile,"manifest_sha256":mhash,"profile_id":PROFILE,
            "identities":identities,"comparator_libraries":libs,"llama_version":v,
            "host":{"os":platform.system(),"release":platform.release(),"machine":platform.machine()},
            "cpu_affinity_before":sorted(original),"cpu_affinity_benchmark":[cpu],
            "repeats":repeats,"cache_policy":"resident model, no prompt reuse, uncontrolled host page cache",
            "clock":"monotonic_ns","timing_boundary":"same completed HTTP request through parsed response; startup excluded",
            "arithmetic":"X86Q8Activation both ALTRA implementations; comparator strict raw greedy",
            "status":"started","pairs":[]}
    keys={e:secrets.token_hex(32) for e in ENGINES}
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    children={};urls={};clean=False
    with ExitStack() as stack:
        logs={e:stack.enter_context(tempfile.TemporaryFile()) for e in ENGINES}
        try:
            os.sched_setaffinity(0,{cpu})
            count=2+len(profile["cases"])*(repeats+1)
            for e in ENGINES:
                if e=="llama":cp,port,elapsed,args=wait_llama(server,model,keys[e],profile,timeout,logs[e],opener)
                else:cp,port,elapsed,args=start_altra(paths[e],model,keys[e],count,"x86-q8-activation",timeout,logs[e])
                children[e]=cp;urls[e]=f"http://127.0.0.1:{port}"
                report.setdefault("startup_ns",{})[e]=elapsed
                report.setdefault("argv",{})[e]=args
            for e in ("baseline","candidate"):
                health=request(opener,urls[e]+"/health",keys[e],timeout=timeout)
                models=request(opener,urls[e]+"/altra/v1/models",keys[e],timeout=timeout)
                report.setdefault("health",{})[e]=health
                report.setdefault("models",{})[e]=models
                if health.get("status")!="ready" or health.get("workers")!=1 or health.get("model_validated") is not True:
                    raise Refused("ALTRA readiness mismatch")
                if not any(m.get("sha256")==profile["model_sha256"] and m.get("context")==profile["context"] and
                           m.get("backend")=="cpu-q8-activation" for m in models.get("models",[])):
                    raise Refused("ALTRA identity or arithmetic mismatch")
            for case in profile["cases"]:
                # rotate three engines; baseline and candidate alternate
                # relative order in consecutive measured pairs.
                permutations=(("baseline","candidate","llama"),("candidate","llama","baseline"),
                              ("llama","baseline","candidate"),("candidate","baseline","llama"),
                              ("baseline","llama","candidate"),("llama","candidate","baseline"))
                for pair in range(repeats+1):
                    order=permutations[pair%6]
                    row={"case_id":case["id"],"pair":pair,"phase":"warmup" if pair==0 else "measured","order":order}
                    for e in order:
                        row[e]=task(opener,urls[e],keys[e],case,profile,"llama" if e=="llama" else "altra",timeout)
                    row["quality"]="exact_tokens" if all(row[e]["status"]=="success" and row[e]["tokens"]==row["baseline"]["tokens"] for e in ENGINES) else "mismatch_or_unqualified"
                    report["pairs"].append(row)
            for e in ("baseline","candidate"):children[e].wait(timeout=5)
            live=children["llama"].poll() is None
            children["llama"].terminate();children["llama"].wait(timeout=5)
            clean=live and all(children[e].returncode==0 for e in ("baseline","candidate")) and children["llama"].returncode in (0,-15,143)
            report["status"]="observed" if clean else "cleanup_failure"
        except (OSError,ValueError,Refused,subprocess.SubprocessError) as e:
            report.update(status="startup_or_runtime_failure",error=str(e))
        finally:
            for e,c in children.items():
                if c.poll() is None:c.terminate()
                try:c.wait(timeout=5)
                except subprocess.TimeoutExpired:c.kill();c.wait()
                report.setdefault("cleanup_exit",{})[e]=c.returncode
                if e!="llama":
                    raw=c.stderr.read(CAPTURE_LIMIT+1);c.stderr.close()
                    logs[e].write(raw.replace(keys[e].encode(),b"[redacted]"))
            for e,log in logs.items():
                log.seek(0);raw=log.read(CAPTURE_LIMIT+1)
                report.setdefault("logs",{})[e]=raw[:CAPTURE_LIMIT].decode(errors="replace").replace(keys[e],"[redacted]")
                report.setdefault("logs_truncated",{})[e]=len(raw)>CAPTURE_LIMIT
            os.sched_setaffinity(0,original)
    try:stable=all(identity(paths[k])==v for k,v in identities.items()) and pinned_files(server)==libs
    except (OSError,ValueError):stable=False
    report["input_hashes_stable"]=stable
    if not stable:report["status"]="changed_input"
    report["summary"]=summarize(profile,report["pairs"],repeats,stable,clean)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,default=Path(__file__).with_name("benchmark_profiles.json"))
    for key in ("baseline","candidate","server","model","output"):p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--repeats",type=int,default=5);p.add_argument("--timeout",type=int,default=30)
    a=p.parse_args();profile,h=load_profile(a.manifest,PROFILE)
    with a.output.open("x") as f:
        try:r=run(a.baseline.resolve(strict=True),a.candidate.resolve(strict=True),a.server.resolve(strict=True),a.model.resolve(strict=True),profile,h,a.repeats,a.timeout)
        except (OSError,ValueError,subprocess.SubprocessError) as e:
            r={"schema":1,"status":"configuration_or_identity_failure","error":str(e),"summary":{"local_optimization_gate_passed":False,"v8_performance_gate_passed":False}}
        json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print(json.dumps({"status":r["status"],"summary":r["summary"]},indent=2))
    return 0 if r["summary"]["local_optimization_gate_passed"] else 1
if __name__=="__main__":raise SystemExit(main())
