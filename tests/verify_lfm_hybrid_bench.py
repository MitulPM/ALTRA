#!/usr/bin/env python3
"""Independent consumer of native BLOOD hardware benchmark JSON, no inference.
No-device negative must execute before any model access; hosted GPU success is
never synthesized by this test. Validate a real user-owned positive receipt by
passing --receipt and the actual benchmark binary.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

PIN="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
MODES=("cpu-graph","hybrid-serial","hybrid-overlap")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def negative(binary):
    with tempfile.TemporaryDirectory(prefix="altra-gpu-held-") as td:
        fifo=Path(td)/"never-open.gguf"
        os.mkfifo(fifo)
        for changes,reason in (({},{"no-correlated-physical-opencl-gpu","physical-linux-pci-correlation-not-supported"}),({1:"0"*64},{"invalid-or-unbounded-configuration"}),({4:"100"},{"invalid-or-unbounded-configuration"}),({3:"2"},{"invalid-or-unbounded-configuration"}),({6:"512"},{"invalid-or-unbounded-configuration"})):
            args=[str(fifo),PIN,"8","3","50","512","256","stream","124894"]
            for index,value in changes.items():args[index]=value
            q=subprocess.run([binary,"lfm-hybrid-bench",*args],capture_output=True,timeout=10)
            assert q.returncode==2,(q.returncode,q.stdout,q.stderr)
            r=json.loads(q.stdout)
            assert r["schema"]==1 and r["status"]=="held" and not r["model_accessed"] and not r["qualified"] and not r["samples"] and r["reason"] in reason
    return {"negative_refusals":5,"native_binary_sha256":sha(binary),"model_accessed":False,"physical_hardware_qualified":False}
def receipt(path,binary):
    r=json.loads(path.read_bytes())
    assert r["schema"]==1 and r["binary_sha256"]==sha(binary) and r["model_sha256"]==PIN
    assert r["status"]=="completed" and r["qualified"] and r["source_unchanged"] and r["model_accessed"] and r["model_closed"]
    assert r["mapped_bytes"]==2874779648==r["model_bytes"] and r["workspace_reserved_bytes"]>0
    assert r["common_model_mapping"] and r["fresh_runtime_each_trial"] and r["device_event_and_host_clock_distinct"]
    assert not any(r[k] for k in ("cold_os_cache_controlled","host_settings_changed","fallback_allowed","gpu_only_control","external_competitor_comparison","performance_win_claim"))
    d=r["device"];assert not d["software_icd_admitted"] and d["kernel_pci_class"].startswith("0x03") and d["drm_render_node"].startswith("renderD")
    assert len(r["samples"])==3*(r["paired_repeats"]+1)
    first=r["samples"][0]["output_ids"]
    assert 2<=len(first)<=r["requested_output_tokens"]
    for i,s in enumerate(r["samples"]):
        g,o=divmod(i,3)
        assert (s["group"],s["order"],s["warmup"],s["mode"])==(g,o,g==0,MODES[(g+o)%3])
        assert s["output_ids"]==first and s["generated_count"]==len(first) and s["trial_valid"] and s["graph_runtime_closed"]
        assert s["finish_reason"]==("eos" if first[-1]==124900 else "length")
        if s["finish_reason"]=="length":assert len(first)==r["requested_output_tokens"]
        assert len(s["decode_intervals_ns"])==len(first)-1 and all(x>0 for x in s["decode_intervals_ns"])
        assert sum(s["decode_intervals_ns"])==s["decode_ns"]>0
        assert s["ttft_from_runtime_start_ns"]>=s["runtime_setup_ns"]+s["prefill_including_first_logits_ns"]>0
        assert s["request_ns"]>=s["ttft_from_runtime_start_ns"]+s["decode_ns"]
        assert s["request_plus_close_ns"]==s["request_ns"]+s["runtime_close_ns"]
        if r["gpu_cache_policy"]=="full-prefix" and s["mode"]!="cpu-graph":
            assert s["full_resident_tensor_count"]==r["planned_resident_tensors"]>0
            assert s["full_resident_device_bytes"]==r["planned_resident_device_bytes"]>0
            assert s["full_resident_host_stage_bytes"]==r["planned_resident_host_stage_bytes"]>0
            assert s["full_resident_dispatches"]==s["prefill"]["matvecs"]+s["decode"]["matvecs"]
        for phase in ("prefill","decode"):
            m=s[phase];assert m["matvecs"]>0 and m["cpu_projection_rows"]>0 and m["fallbacks"]==0
            if s["mode"]=="cpu-graph":
                assert not any(m[k] for k in ("gpu_projection_rows","uploaded_bytes","downloaded_bytes","device_complete_timing_samples","device_kernel_samples","resident_weight_hits"))
            else:
                assert m["gpu_projection_rows"]>0 and m["uploaded_bytes"]>0 and m["downloaded_bytes"]>0
                assert 0<m["device_complete_timing_samples"]<=m["device_kernel_samples"]
    import statistics
    timing={mode:{key:statistics.median(s[key] for s in r["samples"] if s["mode"]==mode and not s["warmup"]) for key in ("request_ns","request_plus_close_ns","ttft_from_runtime_start_ns","decode_ns")} for mode in MODES}
    return {"paired_repeats":r["paired_repeats"],"equal_output_ids":first,"native_binary_sha256":sha(binary),"receipt_sha256":sha(path),"median_raw_ns":timing,"independent_hardware_activity_attested":False,"performance_win_claim":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--binary",required=True,type=Path);g=p.add_mutually_exclusive_group(required=True);g.add_argument("--no-device",action="store_true");g.add_argument("--receipt",type=Path)
    a=p.parse_args();b=a.binary.resolve();r=negative(b) if a.no_device else receipt(a.receipt,b);print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
