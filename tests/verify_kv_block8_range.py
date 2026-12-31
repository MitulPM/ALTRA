#!/usr/bin/env python3
"""Actual frozen F32-K/Q8-block8-MSE-V full Tiny128, independent byte geometry."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(b,m,raw):
    assert digest(m)==SHA;bd=digest(b);ids=([1,306,1724]*43)[:128]
    cmd=["taskset","-c",str(min(os.sched_getaffinity(0))),str(b),"llama-kv-block-range",str(m),SHA,"128","1","f32","kv-q8-block8-mse",*map(str,ids)]
    r=subprocess.run(cmd,capture_output=True,timeout=120);assert r.returncode==0,(r.returncode,r.stderr[-1000:]);raw.write_bytes(r.stdout);x=json.loads(r.stdout)
    expected=lambda n:((n+15)//16)*6*288*16*11//2
    assert x["committed_positions"]==128 and x["reserved_kv_payload_bytes"]==expected(128)
    assert x["actual_page_payload_bytes_by_position"]==[expected(c) for c in range(1,129)]
    assert x["changed_model_refused"] and x["changed_K_and_V_dtype_refused"] and x["changed_rope_refused"] and x["over_capacity_refused_without_mutation"]
    for row in x["cache_boundary_checks"]:
        assert row["cached_state_sha256"]==row["uninterrupted_state_sha256"] and row["cached_logits_sha256"]==row["uninterrupted_logits_sha256"] and row["cached_raw_payload_sha256"]==row["uninterrupted_raw_payload_sha256"] and row["wrong_model_dtype_rope_refused_without_mutation"]
    assert digest(m)==SHA and digest(b)==bd
    return {"binary_sha256":bd,"model_sha256":SHA,"native_receipt_sha256":hashlib.sha256(r.stdout).hexdigest(),"actual_positions":128,"layout":["f32","kv-q8-block8-mse"],"actual_boundary_count":x["cache_boundary_count"],"actual_reserved_bytes":expected(128),"native_f32_bytes":128*6*288*8,"actual_full_raw_and_logits_equal":True,"refusals":True,"source_unchanged":True,"observed_process_memory":x.get("observed_process_memory")}
if __name__=="__main__":print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
