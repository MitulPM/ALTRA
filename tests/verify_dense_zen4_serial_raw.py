#!/usr/bin/env python3
"""Matched serial comparator actual: independent C API raw F32, no tolerance."""
import hashlib,json,subprocess,sys,struct
from pathlib import Path
from verify_dense_reference_score import SHA,digest,identity,metrics
exe,server,model,cache,native_report,out=map(Path,sys.argv[1:])
assert digest(model)==SHA
ref=json.loads(cache.read_text());native=json.loads(native_report.read_text())
assert ref["model_sha256"]==native["model_sha256"]==SHA and digest(cache)==native["reference_sha256"]
assert identity(server)==ref["comparator_identity"]
records=[]
for i,(r,n) in enumerate(zip(ref["rows"],native["rows"])):
    ids=r["prompt_ids"];assert len(ids)==n["prompt_tokens"]
    trace=out.parent/f"serial-{len(ids)}.tsv";raw=out.parent/f"serial-{len(ids)}.f32";log=out.parent/f"serial-{len(ids)}.err"
    assert not trace.exists() and not raw.exists()
    with log.open("wb") as f:
        c=subprocess.run([str(exe),str(model),str(trace),str(raw),*map(str,ids)],cwd=server.parent,stdout=subprocess.PIPE,stderr=f,timeout=180)
    assert c.returncode==0,(c.returncode,log.read_text()[-1000:])
    vals=raw.read_bytes();assert len(vals)==128000*4
    actual=struct.unpack('<128000f',vals);greedy=list(map(int,c.stdout.split()));sha=hashlib.sha256(vals).hexdigest()
    q=metrics(r["first_logprobs"],actual);q.pop("reference_target_log_probability");q.pop("native_target_log_probability")
    match=sha==n["first_logit_sha256"] and greedy==n["native_ids"]
    print('actual serial raw',len(ids),sha,'greedy',greedy,'match',match,flush=True)
    records.append(dict(prompt_tokens=len(ids),raw_serial_sha256=sha,native_sha256=n["first_logit_sha256"],raw_logits_bit_exact=sha==n["first_logit_sha256"],reference_serial_greedy=greedy,native_greedy=n["native_ids"],serial_greedy_exact=greedy==n["native_ids"],trace_sha256=digest(trace),trace_rows=sum(1 for _ in trace.open()),serial_to_frozen_batch32_probability_comparison=q,matched_serial_gate_passed=match))
report=dict(schema=1,scope="same pinned exact CPU comparator, physical ubatch1, raw F32 logits and two greedy tokens; separate matched serial condition not replacement for prior batch32 gate",binary_sha256=native["binary_sha256"],model_sha256=SHA,reference_cache_sha256=digest(cache),comparator_identity=ref["comparator_identity"],c_test_consumer_sha256=digest(exe),all_matched_serial_passed=all(r["matched_serial_gate_passed"]for r in records),original_frozen_batch32_gate_passed=native["held_out_gate_passed"],whole_model_quality_gate_passed=False,default_changed=False,original_unchanged=digest(model)==SHA,actual_raw_values=128000*len(records),records=records)
with out.open("x")as f:json.dump(report,f,indent=2)
print(json.dumps({k:v for k,v in report.items() if k not in ("records","comparator_identity")}))
