#!/usr/bin/env python3
"""Independent matched CPU comparison; no model downloads, no ALTRA runtime code.

Both executables are fresh children on the same fixed logical CPU. Native
compute timing comes from actual BLOOD; b13368 timing from its C test consumer.
The current native/reference schemas expose first logits, NOT first emitted
token. Do not label them TTFT or subtract only native SHA overhead from wall.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import stat
import statistics
import subprocess
import tarfile
import tempfile
import time

MODEL_SHA="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
MODEL_BYTES=2874779648
ARCHIVE_SHA="20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83"
REFERENCE_COMMIT="7b923e60af99239b876f33c192b736623ab573cf"
HEADERS={
    "llama.h":"e2659bfcc2b84af14beba0839be386cac364756e106273a0390de6c27d84c9b8",
    "ggml.h":"f885ea05c6da8c85586a59a9754b92e8fc606d7fa7fd7686311e1380cbf4cac7",
    "ggml-cpu.h":"316279e004cdeb8e6ef78599acb602bf79a8abdf897fed9fd1914808c1518c6e",
    "ggml-backend.h":"b0068c964884b3dbbb39f9101dfaca0a1397cca78c993794b959462c9d5ac73a",
    "ggml-opt.h":"3586de1bc8a934b5c72339e2b6937b0641e8f149b512231e666f67de0736eea2",
    "ggml-alloc.h":"d759012aa9a7ec0bc9b23a690d17bb42d56d839b2131d7ac3e65d45f764eac84",
    "gguf.h":"108cb431b4e2c04e1ff1f1f21a8588a019da7d1f24ceca610d0d1ff0e24769fa",
}
LIBS={
    "llama-server":"83e9fb9dc312deff07f9fc13b8d1d1bba6c0f4831e0120f48ce020832ab2b006",
    "libllama.so.1.2.0":"464b1b49f8748b8408ac7500cce82712629c05467082b50f0c5fce991db1f33c",
    "libggml-base.so.1.3.0":"7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157",
    "libggml-cpu-zen4.so":"fcb1eb0149f3f6c1b603ecfb9a6a504564c953ffb913e876805cbcce073854eb",
}
PROMPTS={"bos":[124894],"hello":[124894,35808],"raw-mixed":[124894,1,10,16,22,229,25,358]}
SCOPE="fresh-process exact pinned one-thread LFM CPU graph; equal raw prompts, context128, F32 KV, no GPU/flash, serial causal prefill; no laptop, battery, cold page-cache or general quality inference"

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def signature(p):
    s=p.lstat()
    assert stat.S_ISREG(s.st_mode) and not p.is_symlink()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def snapshot_memory():
    return {l.split(":",1)[0]:int(l.split()[1])*1024 for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith(("MemTotal:","MemAvailable:"))}
def timing_child(argv,cwd,env,timeout=600):
    """Linux child-specific wait4 peak RSS and same external wall boundary."""
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        start=time.perf_counter_ns()
        p=subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
        reaped=False; timedout=False
        try:
            while True:
                pid,status,rusage=os.wait4(p.pid,os.WNOHANG)
                if pid:
                    reaped=True;break
                if time.perf_counter_ns()-start>timeout*1_000_000_000:
                    timedout=True;os.killpg(p.pid,signal.SIGKILL)
                    _,status,rusage=os.wait4(p.pid,0);reaped=True;break
                time.sleep(.005)
        finally:
            if not reaped:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                _,status,rusage=os.wait4(p.pid,0)
            p.returncode=os.waitstatus_to_exitcode(status)
        elapsed=time.perf_counter_ns()-start
        out.seek(0);err.seek(0)
        stdout=out.read(256*1024+1);stderr=err.read(2*1024*1024+1)
        # Retain exact process metadata, not local paths or arbitrary environment.
        observed=re.findall(rb'(libggml-cpu-[A-Za-z0-9_-]+\.so)',stderr)
        r={"external_process_wall_ns":elapsed,"peak_process_rss_bytes":rusage.ru_maxrss*1024,
           "user_cpu_s":rusage.ru_utime,"system_cpu_s":rusage.ru_stime,"major_faults":rusage.ru_majflt,
           "minor_faults":rusage.ru_minflt,"exit":p.returncode,"timeout":timedout,
           "observed_cpu_backend_files":sorted({v.decode() for v in observed}),
           "stdout_sha256":hashlib.sha256(stdout).hexdigest(),"stderr_prefix_sha256":hashlib.sha256(stderr).hexdigest(),
           "stderr_prefix_bytes":len(stderr),"stderr_truncated":len(stderr)>2*1024*1024}
        if p.returncode==0 and not timedout and len(stdout)<=256*1024:
            try:r["native_timing_record"]=json.loads(stdout)
            except (ValueError,UnicodeError):r["native_timing_record"]=None
        else:r["native_timing_record"]=None
        return r
def valid(r,prompt,steps):
    x=r["native_timing_record"]
    if r["exit"]!=0 or r["timeout"] or not isinstance(x,dict) or r["peak_process_rss_bytes"]<=0:return False
    ids=x.get("generated_ids")
    if not isinstance(ids,list) or not 2<=len(ids)<=steps or any(type(i) is not int or not 0<=i<128000 for i in ids):return False
    if x.get("finish_reason")!=("eos" if ids[-1]==124900 else "length"):return False
    if x["finish_reason"]=="length" and len(ids)!=steps:return False
    if (x.get("context"),x.get("workers"),x.get("prompt_tokens"),x.get("requested_tokens"))!=(128,1,len(prompt),steps):return False
    if x.get("process_reuse") is not False or x.get("os_cache_controlled") is not False:return False
    ticks=("setup_ns","prefill_ns","first_logits_ready_ns","first_logits_export_ns","decode_loop_ns","internal_total_ns")
    if any(type(x.get(k)) is not int or x[k]<0 for k in ticks):return False
    if x["setup_ns"]+x["prefill_ns"]!=x["first_logits_ready_ns"] or min(x["prefill_ns"],x["decode_loop_ns"])<=0:return False
    intervals=x.get("decode_step_ns")
    if not isinstance(intervals,list) or len(intervals)!=len(ids)-1 or any(type(t) is not int or t<=0 for t in intervals):return False
    if sum(intervals)>x["decode_loop_ns"]:return False
    if x["internal_total_ns"]<x["first_logits_ready_ns"]+x["first_logits_export_ns"]+x["decode_loop_ns"]:return False
    if not re.fullmatch("[0-9a-f]{64}",x.get("first_logits_f32le_sha256","")):return False
    return True
def derive(r):
    x=r["native_timing_record"]
    return {"fresh_process_wall_ns":r["external_process_wall_ns"],"peak_process_rss_bytes":r["peak_process_rss_bytes"],
            "process_setup_ns":x["setup_ns"],"resident_prefill_first_logits_ns":x["prefill_ns"],
            "first_logits_from_internal_setup_start_ns":x["first_logits_ready_ns"],
            "initial_logit_hash_export_ns":x["first_logits_export_ns"],
            "resident_decode_loop_ns":x["decode_loop_ns"],
            "resident_prefill_plus_decode_ns":x["prefill_ns"]+x["decode_loop_ns"],
            "resident_prefill_tokens_per_s":x["prompt_tokens"]*1e9/x["prefill_ns"],
            "resident_decode_tokens_per_s":(len(x["generated_ids"])-1)*1e9/x["decode_loop_ns"]}
def compare(a,b):
    x=a["native_timing_record"];y=b["native_timing_record"]
    return x["generated_ids"]==y["generated_ids"] and x["first_logits_f32le_sha256"]==y["first_logits_f32le_sha256"] and x["finish_reason"]==y["finish_reason"]
def main(a):
    assert platform.system()=="Linux" and platform.machine()=="x86_64","Linux x64 reference fixture only"
    assert 5<=a.repeats<=9 and 2<=a.steps<=32 and 30<=a.timeout<=600
    assert not a.output.exists()
    binary=a.binary.absolute();model=a.model.absolute();archive=a.archive.absolute();headers=a.headers.resolve()
    model_stat=signature(model);binary_stat=signature(binary);archive_stat=signature(archive)
    assert model_stat[2]==MODEL_BYTES and sha(model)==MODEL_SHA and sha(binary)==a.binary_sha256 and sha(archive)==ARCHIVE_SHA
    assert all(sha(headers/name)==digest for name,digest in HEADERS.items())
    cpus=os.sched_getaffinity(0);cpu=min(cpus) if a.cpu is None else a.cpu
    assert cpu in cpus
    prompt=PROMPTS[a.workload]
    src=Path(__file__).resolve().parent/"reference"/"lfm_serial_benchmark.c"
    r={"schema":1,"status":"held","reason":"not-started","scope":SCOPE,"binary_sha256":a.binary_sha256,
       "model_sha256":MODEL_SHA,"model_bytes":MODEL_BYTES,"reference_tag":"b13368","reference_commit":REFERENCE_COMMIT,
       "reference_archive_sha256":ARCHIVE_SHA,"reference_headers_sha256":HEADERS,"reference_consumer_source_sha256":sha(src),
       "workload":a.workload,"prompt_ids":prompt,"requested_tokens":a.steps,"paired_repeats":a.repeats,
       "logical_cpu":cpu,"caller_affinity":sorted(cpus),"kernel_release":platform.release(),"host_machine":platform.machine(),
       "host_cpu_model":next((l.split(":",1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")),None),
       "host_memory_before":snapshot_memory(),"fresh_child_each_arm":True,"process_execution_serial":True,"os_page_cache_controlled":False,
       "model_prehashed_before_first_run":True,"true_first_emitted_token_ttft_ns":None,
       "ttft_note":"Existing instrumentation timestamps first logits ready; neither reports first emitted-token time.",
       "wall_note":"Both fresh-process wall includes startup/teardown; native additionally verifies full source SHA before/after inference, independent reference source pre/post verification is outside child timing.",
       "compute_note":"Resident phase timings exclude process setup and explicit first-logit hash/export; one aligned token prefill per decode call.",
       "peak_rss_note":"Linux wait4 child ru_maxrss (KiB ×1024) includes child mapping/resident pages, not total host/physical unique memory.",
       "performance_win_claim":False,"quality_gate_scope":"exact generated IDs, first raw logits SHA and finish equality only; not general task correctness",
       "pairs":[]}
    def save():
        # Output file is an owned result created once; continue replacing it
        # atomically with partial evidence if a later pair fails.
        with tempfile.NamedTemporaryFile("w",dir=a.output.parent,prefix=".altra-lfm-paired-",delete=False) as f:
            json.dump(r,f,sort_keys=True,indent=2);f.write("\n");name=f.name
        os.replace(name,a.output)
    with a.output.open("x") as f:json.dump(r,f)
    try:
        with tempfile.TemporaryDirectory(prefix="altra-b13368-independent-") as td:
            t=Path(td)
            # Exact hash-pinned official archive, confined to owned temporary root.
            with tarfile.open(archive,"r:gz") as z:
                entries=z.getmembers()
                assert len(entries)<=512 and sum(e.size for e in entries)<=512*1024*1024
                z.extractall(t,members=entries,filter="data")
            ref=t/"llama-b13368"
            assert all(sha(ref/name)==digest for name,digest in LIBS.items())
            r["reference_libraries_sha256"]={p.name:sha(p) for p in sorted({x.resolve() for x in ref.iterdir() if x.is_file() and x.name.startswith(("libllama","libggml"))})}
            env={"PATH":"/usr/bin:/bin","LC_ALL":"C","HOME":str(t),"OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1"}
            refenv={**env,"LD_LIBRARY_PATH":str(ref)}
            version=subprocess.run([ref/"llama-server","--version"],cwd=ref,env=refenv,capture_output=True,timeout=20,check=True)
            assert "build 13368, commit 7b923e60a" in (version.stdout+version.stderr).decode("utf-8",errors="replace")
            comparator=t/"lfm-reference-bench"
            compile_args=["/usr/bin/cc","-std=c11","-O2",f"-I{headers}",str(src),f"-L{ref}",f"-Wl,-rpath,{ref}",f"-Wl,-rpath-link,{ref}","-lllama","-lggml","-lggml-base","-lcrypto","-lm","-o",str(comparator)]
            build=subprocess.run(compile_args,cwd=t,env=env,capture_output=True,timeout=60)
            assert build.returncode==0,(build.stderr[-1000:])
            r["reference_consumer_binary_sha256"]=sha(comparator)
            assert sha(src)==r["reference_consumer_source_sha256"]
            save()
            raw=list(map(str,prompt));prefix=["/usr/bin/taskset","-c",str(cpu)]
            commands={"native":(prefix+[str(binary),"lfm-run-ids-zen4",str(model),MODEL_SHA,str(a.steps),"benchmark",*raw],t,env),
                      "reference":(prefix+[str(comparator),str(model),str(a.steps),*raw],ref,refenv)}
            first=None
            for group in range(a.repeats+1):
                pair={"pair":group,"warmup":group==0,"order":["native","reference"] if group%2==0 else ["reference","native"],"runs":{},"parity":False}
                r["pairs"].append(pair);save()
                for mode in pair["order"]:
                    assert signature(model)==model_stat and signature(binary)==binary_stat and signature(archive)==archive_stat
                    cmd,cwd,child_env=commands[mode]
                    result=timing_child(cmd,cwd,child_env,a.timeout)
                    pair["runs"][mode]=result
                    if valid(result,prompt,a.steps):
                        if mode=="native":
                            assert result["native_timing_record"]["artifact_sha256"]==MODEL_SHA
                        result["derived"]=derive(result)
                    else:
                        r["reason"]="child-refused-timeout-or-invalid-timings";save();return 2
                    save()
                pair["parity"]=compare(pair["runs"]["native"],pair["runs"]["reference"])
                if first is None:first=pair["runs"]["native"]
                if not pair["parity"] or not compare(first,pair["runs"]["native"]):
                    r["reason"]="ids-raw-first-logits-or-finish-mismatch";save();return 2
                save()
            assert signature(model)==model_stat and sha(model)==MODEL_SHA
            assert signature(binary)==binary_stat and sha(binary)==a.binary_sha256 and signature(archive)==archive_stat and sha(archive)==ARCHIVE_SHA
            measured=r["pairs"][1:]
            keys=measured[0]["runs"]["native"]["derived"].keys()
            r["medians"]={key:{mode:statistics.median(row["runs"][mode]["derived"][key] for row in measured) for mode in ("native","reference")} for key in keys}
            r["per_metric_reference_over_native"]={k:(v["reference"]/v["native"] if v["native"]>0 else None) for k,v in r["medians"].items()}
            r["host_memory_after"]=snapshot_memory();r["source_and_binary_unchanged"]=True;r["status"]="complete-matched-pairs";r["reason"]="none";save()
            print(json.dumps({"status":r["status"],"paired_repeats":a.repeats,"medians":r["medians"],"true_first_emitted_token_ttft_ns":None,"performance_win_claim":False},sort_keys=True))
            return 0
    except Exception as e:
        r["reason"]="qualification-exception-"+type(e).__name__;save();raise
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("binary","model","archive","headers","output"):p.add_argument("--"+key,required=True,type=Path)
    p.add_argument("--binary-sha256",required=True);p.add_argument("--workload",choices=tuple(PROMPTS),default="hello")
    p.add_argument("--steps",type=int,default=8);p.add_argument("--repeats",type=int,default=5);p.add_argument("--cpu",type=int);p.add_argument("--timeout",type=int,default=300)
    raise SystemExit(main(p.parse_args()))
