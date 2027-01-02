#!/usr/bin/env python3
"""Native benchmark telemetry: compare actual process readings with an OS observer."""
import argparse, hashlib, json, math, os, subprocess, tempfile, time
from pathlib import Path

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QSHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"

def digest(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def field(path,key,scale=1):
    try:
        for line in path.read_text().splitlines():
            if line.startswith(key+":"):
                return int(line.split(":",1)[1].split()[0])*scale
    except (OSError,ValueError): pass
    return None

def measured(p,model):
    proc=Path("/proc")/str(p.pid)
    rows=[]
    while p.poll() is None:
        try:
            rss=field(proc/"status","VmRSS",1024)
            peak=field(proc/"status","VmHWM",1024)
            mapped=any(str(model) in line for line in (proc/"maps").read_text().splitlines())
            io=field(proc/"io","read_bytes")
            pss=field(proc/"smaps_rollup","Pss",1024)
            if rss is not None and peak is not None:
                rows.append((rss,peak,mapped,io,pss))
        except OSError: pass
        time.sleep(.01)
    return rows

def check_contract(report,sha):
    c=report["measurement_contract"]
    assert c["expected_model_sha256"]==sha
    ok=report["status"]=="completed"
    assert c["verified_complete_run_model_sha256"]==(sha if ok else None)
    assert c["comparable_completed_run"] is ok
    assert c["cold_fresh_process"] is c["cold_storage_cache_controlled"] is False
    assert c["cold_scope"]=="fresh-admitted-model-mapping-same-process"
    assert c["first_token_scope"]=="native-token-ready-before-display-or-network"
    for phase in ("cold","warm"):
        rows=[r for r in report["samples"] if r["phase"]==phase]
        expected=dict(samples=len(rows),prompt_tokens=len(rows)*report["prompt_count"],
                      generated_tokens=sum(len(r["output_ids"]) for r in rows),
                      decode_tokens_excluding_first=sum(len(r["output_ids"])-1 for r in rows))
        for key in ("prefill_ns","decode_ns"):
            expected[key]=sum(r[key] for r in rows)
        for key in ("first_token_ready_ns","first_token_from_submission_ns","model_setup_ns","queue_wait_ns","end_to_end_ns"):
            expected[key+"_sum"]=sum(r[key] for r in rows)
        assert c[phase]==(expected if ok else None),phase
    t=report["telemetry"]
    pss=[r["pss_bytes"] for r in t["snapshots"] if r["pss_bytes"] is not None]
    assert t["max_observed_boundary_pss_bytes"]==(max(pss) if pss else None)
    assert t["peak_pss_bytes"] is t["process_vram_bytes"] is t["peak_process_vram_bytes"] is None
    assert t["device_memory_sampled"] is False

def refusal_and_single_token(b,m):
    args=[str(b),"bench-native","tiny",str(m),SHA,"128","1","1","1","json-telemetry","scalar","1"]
    completed=subprocess.run(args,capture_output=True,timeout=120,check=True)
    report=json.loads(completed.stdout);check_contract(report,SHA)
    assert all(r["generated_count"]==1 and r["decode_ns"]==0 for r in report["samples"])
    assert all(report["measurement_contract"][p]["decode_tokens_excluding_first"]==0 for p in ("cold","warm"))
    # Corrupt a disposable copy; the pinned expected hash must not masquerade
    # as an independently verified run digest.
    with tempfile.TemporaryDirectory() as d:
        bad=Path(d)/"corrupt.gguf";bad.write_bytes(m.read_bytes())
        with bad.open("r+b") as f:
            f.seek(-1,2);v=f.read(1);f.seek(-1,2);f.write(bytes([v[0]^1]))
        args[3]=str(bad)
        refused=subprocess.run(args,capture_output=True,timeout=120)
        assert refused.returncode==2
        invalid=json.loads(refused.stdout);check_contract(invalid,SHA)
        assert invalid["status"]=="refused-or-inconsistent" and not invalid["samples"]
    return dict(single_token_report=report,refused_report=invalid)

def run(b,m,kind,sha,mode,ids,repeats,clients,context):
    expected=list(map(int,subprocess.check_output([str(b),"generate","--model",str(m),"--sha256",sha,"--context",str(context),"--max-tokens","4","--mode",mode,"--ids",*map(str,ids)],timeout=120).split()))
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        args=[str(b),"bench-native",kind,str(m),sha,str(context),"4",str(repeats),str(clients),"json-telemetry",mode,*map(str,ids)]
        p=subprocess.Popen(args,stdout=out,stderr=err)
        observed=measured(p,m)
        assert p.wait()==0
        out.seek(0);report=json.load(out)
    assert report["model_sha256"]==sha and report["binary_sha256"]==digest(b) and report["status"]=="completed"
    check_contract(report,sha)
    rows=report["samples"];assert len(rows)==repeats*(1+clients)
    assert all(r["output_ids"]==expected for r in rows)
    t=report["telemetry"];s=t["snapshots"]
    assert t["sampling_inside_graph_timing"] is False
    assert t["gpu_transfer_ns"] is t["whole_device_energy_uj"] is t["noise_db"] is None
    assert [x["phase"] for x in s]==["before"]+["loaded-after-warm"]*repeats+["after"]
    assert [x["repeat"] for x in s]==[None]+list(range(repeats))+[None]
    assert all(a["monotonic_ns"]<z["monotonic_ns"] for a,z in zip(s,s[1:]))
    assert all(x["logical_cpus"]==len(os.sched_getaffinity(0)) for x in s)
    assert all(x["rss_bytes"] is not None and x["peak_rss_bytes"]>=x["rss_bytes"]>0 and x["pss_bytes"]>0 for x in s)
    assert all(x["available_ram_upper_bound_bytes"]>0 for x in s)
    for key in ("process_read_chars","process_read_bytes","main_thread_runtime_ns","main_thread_wait_ns"):
        assert all(isinstance(x[key],int) for x in s),key
        assert all(a[key]<=z[key] for a,z in zip(s,s[1:])),key
    # VmHWM is a raw kernel-reported RSS reading, not an exact monotonically
    # increasing allocator counter. Preserve any observed decreases rather
    # than hiding them behind a max or failing unrelated telemetry.
    peak_decreases=sum(a["peak_rss_bytes"]>z["peak_rss_bytes"] for a,z in zip(s,s[1:]))
    assert s[-1]["main_thread_runtime_ns"]>s[0]["main_thread_runtime_ns"]
    assert all(x["rss_bytes"]>s[0]["rss_bytes"] for x in s[1:-1])
    assert observed and any(r[2] for r in observed)
    observed_mapped=[r for r in observed if r[2]]
    assert max(r[0] for r in observed_mapped)>=m.stat().st_size//2
    observed_pss=[r[4] for r in observed_mapped if r[4] is not None]
    assert observed_pss and max(observed_pss)>=m.stat().st_size//2
    # Peak may change after final serialization; compare the actual loaded
    # observation against the independently observed process lifetime range.
    assert max(x["peak_rss_bytes"] for x in s)>=min(r[1] for r in observed_mapped)
    interval=t["interval"]
    assert interval["elapsed_ns"]==s[-1]["monotonic_ns"]-s[0]["monotonic_ns"]
    assert interval["process_read_bytes_delta"]==s[-1]["process_read_bytes"]-s[0]["process_read_bytes"]
    assert interval["main_thread_runtime_ns_delta"]==s[-1]["main_thread_runtime_ns"]-s[0]["main_thread_runtime_ns"]
    for x in s:
        ids_pow=[d["id"] for d in x["powercap_top_level"]]
        assert len(ids_pow)==len(set(ids_pow)) and all(k.count(":")==1 for k in ids_pow)
        for zone in x["thermal_zones"]:
            assert zone["name"].startswith("thermal_zone")
            assert zone["temperature_millideg_c"] is None or isinstance(zone["temperature_millideg_c"],int)
    assert report["graph_counters"]=={
        "completed_samples_only":True,
        "actual_prefill_graph_tokens":len(ids)*len(rows),
        "actual_decode_graph_steps":sum(len(r["decode_intervals_ns"]) for r in rows),
        "prefill_graph_elapsed_ns":sum(r["prefill_ns"] for r in rows),
        "decode_loop_elapsed_ns":sum(r["decode_ns"] for r in rows),
        "persistent_prefix_cache_tokens":0,"prefix_cache_active":False,
        "isolated_kernel_timing_ns":None,"gpu_transfer_active":False}
    assert all(rows[i]["queue_wait_ns"]>0 for i in range(len(rows)) if rows[i]["phase"]=="warm")
    assert digest(m)==sha
    return dict(model_sha256=sha,actual_native_output_ids=expected,actual_samples=len(rows),
        independent_process_observations=len(observed),actual_mapping_observations=len(observed_mapped),
        observed_mapped_peak_rss_bytes=max(r[1] for r in observed_mapped),
        kernel_reported_peak_decreases=peak_decreases,
        independent_mapped_pss_range_bytes=[min(observed_pss),max(observed_pss)],
        actual_measurement_contract=report["measurement_contract"],actual_telemetry=t,actual_graph_counters=report["graph_counters"],actual_queue_ns=[r["queue_wait_ns"] for r in rows],
        originals_unchanged=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("--tiny",type=Path);p.add_argument("--qwen",type=Path);a=p.parse_args()
    assert os.name=="posix" and Path("/proc/self/status").exists() and (a.tiny or a.qwen)
    b=a.binary.resolve();proof=[]
    if a.tiny:proof.append(run(b,a.tiny.resolve(),"tiny",SHA,"scalar",[1,9038,2501,263,931],3,2,128))
    if a.qwen:proof.append(run(b,a.qwen.resolve(),"qwen2",QSHA,"q8zen4",[9707,271,9707,271],1,2,32))
    extra=refusal_and_single_token(b,a.tiny.resolve()) if a.tiny else None
    print(json.dumps(dict(schema=1,edge_cases=extra,binary_sha256=digest(b),actual_models=proof,noise_sensor_qualified=False,physical_gpu_qualified=False,performance_win_claimed=False),indent=2))
