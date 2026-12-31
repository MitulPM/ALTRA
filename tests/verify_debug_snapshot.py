#!/usr/bin/env python3
"""Actual bounded native state fingerprint/replay/profile using exact Tiny model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("model",type=Path)
a=p.parse_args();binary=str(a.binary.resolve());model=str(a.model.resolve())
with open(model,"rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>1
ids=["1","9038","2501"]
def call(*args,cpu=cpus[0],ok=True):
    r=subprocess.run(["taskset","-c",str(cpu),binary,*map(str,args)],capture_output=True,timeout=90)
    assert (r.returncode==0)==ok,(args,r.returncode,r.stderr[:500])
    if not ok:assert not r.stdout,(args,r.stdout[:500])
    return r.stdout
def hash_ids(domain,values):
    return hashlib.sha256(domain.encode()+struct.pack("<Q",len(values))+b"".join(struct.pack("<Q",int(x)) for x in values)).hexdigest()
def file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix="altra-debug-proof-") as td:
    root=Path(td)
    raw=call("debug-snapshot",model,SHA,"3","scalar",*ids)
    assert raw==call("debug-snapshot",model,SHA,"3","scalar",*ids)
    s=json.loads(raw);w=s["witness"]
    assert s["model_sha256"]==SHA and s["binary_sha256"]==file_digest(Path(binary))
    assert s["state_payload_bytes_hashed_per_checkpoint"]==6*128*288*2*4
    assert s["logits_bytes_hashed_per_checkpoint"]==32000*4
    assert not s["input_values_stored"] and not s["raw_state_stored"]
    assert w["input_count"]==3 and w["output_count"]==3 and w["final_position"]==5
    expected=list(map(int,call("run-ids",model,"3",*ids).splitlines()))
    assert expected==[263,931,29892]
    assert w["input_sha256"]==hash_ids("ALTRA-TINY-INPUT-IDS-U64-LE-V1",ids)
    assert w["output_sha256"]==hash_ids("ALTRA-TINY-OUTPUT-IDS-U64-LE-V1",expected)
    assert w["prefill_state_sha256"]!=w["final_state_sha256"]
    assert w["prefill_logits_sha256"]!=w["final_logits_sha256"]
    for text in (model,binary,str(root)):
        assert text.encode() not in raw
    f=root/"snapshot.json";f.write_bytes(raw);f.chmod(0o600)
    rs=json.loads(call("debug-replay",f,file_digest(f),model,*ids))
    assert rs["status"]=="exact-debug-replay" and rs["prefill_kv_logits_exact"] and rs["final_kv_logits_exact"]
    assert rs["output_ids_digest_exact"] and rs["raw_state_restored"] is False
    # Different valid prompt IDs and different same-count CPU affinity refuse.
    call("debug-replay",f,file_digest(f),model,"1","9038","2502",ok=False)
    call("debug-replay",f,file_digest(f),model,*ids,cpu=cpus[1],ok=False)
    call("debug-replay",f,"0"*64,model,*ids,ok=False)
    # Canonical but forged fingerprint passes external receipt hash only;
    # actual replay still detects changed state.
    bad=root/"forged.json"
    bad.write_bytes(raw.replace(w["final_state_sha256"].encode(),b"a"*64));bad.chmod(0o600)
    call("debug-replay",bad,file_digest(bad),model,*ids,ok=False)
    f.chmod(0o644);call("debug-replay",f,file_digest(f),model,*ids,ok=False);f.chmod(0o600)
    link=root/"symlink.json";link.symlink_to(f)
    call("debug-replay",link,file_digest(f),model,*ids,ok=False)
    for badargs in (
        [model,"0"*64,"3","scalar",*ids],
        [model,SHA,"9","scalar",*ids],
        [model,SHA,"3","unsupported",*ids],
        [model,SHA,"3","scalar","32000"],
        [model,SHA,"3","scalar",*(["1"]*33)],
    ):
        call("debug-snapshot",*badargs,ok=False)
    profile_raw=call("debug-profile",model,SHA,"3","scalar",*ids)
    for text in (model,binary,str(root)):assert text.encode() not in profile_raw
    p=json.loads(profile_raw)
    assert p["snapshot"]==s and p["state_and_output_exact_across_passes"]
    assert p["trace_bounds"]["passes"]==2 and p["trace_bounds"]["per_output_stamps_max"]==8
    assert p["trace_bounds"]["wall_clock_ceiling_guaranteed"] is False
    assert p["baseline"]["decode_intervals_ns"]==[]
    assert len(p["traced"]["decode_intervals_ns"])==w["output_count"]
    assert p["cpu"]["executed_model_steps_per_pass"]==5
    assert p["gpu"]["executed_gpu_ops"]==0 and p["gpu"]["gpu_execution_time_ns"] is None
    assert p["gpu"]["transferred_bytes"]==0
    if p["gpu"]["presence_status"] in ("no-opencl-platform","no-opencl-gpu"):
        assert p["gpu"]["reported_gpu_devices"]==0
    elif p["gpu"]["presence_status"]=="opencl-gpu-reported":
        assert p["gpu"]["reported_gpu_devices"]>0
    else:assert p["gpu"]["reported_gpu_devices"] is None
    assert p["baseline"]["compute_ns"]>0 and p["traced"]["compute_ns"]>0
    assert p["observed_extra_compute_ns"]==max(0,p["traced"]["compute_ns"]-p["baseline"]["compute_ns"])
    assert p["setup_and_verified_model_hash_ns"]>0
    # Actual declared output trace boundary; EOS can produce fewer than the cap.
    cap=json.loads(call("debug-profile",model,SHA,"8","scalar",*ids))
    assert 1<=len(cap["traced"]["decode_intervals_ns"])<=8
    assert len(cap["traced"]["decode_intervals_ns"])==cap["snapshot"]["witness"]["output_count"]
    assert cap["state_and_output_exact_across_passes"]
    wrong=root/"wrong-model.gguf";wrong.write_bytes(b"disposable malformed GGUF")
    call("debug-snapshot",wrong,SHA,"3","scalar",*ids,ok=False)
    # Second arithmetic route independently reconstructs state.
    fast=call("debug-snapshot",model,SHA,"2","fast",*ids)
    fastf=root/"fast.json";fastf.write_bytes(fast);fastf.chmod(0o600)
    assert json.loads(call("debug-replay",fastf,file_digest(fastf),model,*ids))["status"]=="exact-debug-replay"
    with open(model,"rb") as original:assert hashlib.file_digest(original,"sha256").hexdigest()==SHA
print(json.dumps({"status":"passed","official_sha256":SHA,"scalar_and_fast_exact_replay":True,
                  "actual_output_digest_matches_native_ids":True,"state_and_logit_fingerprints":True,
                  "same_count_affinity_refused":True,"wrong_input_digest_and_forged_state_refused":True,
                  "private_snapshot_and_bounds_refused":True,"profile_two_pass_exact":True,
                  "profile_timing":{"baseline_ns":p["baseline"]["compute_ns"],"traced_ns":p["traced"]["compute_ns"],
                                    "extra_observed_ns":p["observed_extra_compute_ns"],
                                    "hash_baseline_ns":p["baseline"]["state_and_logit_hash_ns"],
                                    "hash_traced_ns":p["traced"]["state_and_logit_hash_ns"]},
                  "actual_gpu_observation":p["gpu"],"profile_redacted_paths":True,"actual_max_trace_request":8,"actual_max_trace_records":len(cap["traced"]["decode_intervals_ns"]),"original_model_unchanged":True}))
