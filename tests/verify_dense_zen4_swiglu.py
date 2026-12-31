#!/usr/bin/env python3
"""Frozen dense comparator probe; distinct arithmetic, never a universal quality claim."""
import argparse, json, struct, math, hashlib
from pathlib import Path
from verify_dense_reference_score import SHA,VOCAB,IDS,FLAGS,BASE,digest,identity,metrics,native
def main():
    p=argparse.ArgumentParser()
    p.add_argument("binary",type=Path);p.add_argument("server",type=Path);p.add_argument("model",type=Path);p.add_argument("reference",type=Path);p.add_argument("reference_sha");p.add_argument("out",type=Path)
    a=p.parse_args(); assert digest(a.model)==SHA and digest(a.reference)==a.reference_sha
    ref=json.loads(a.reference.read_text());assert ref["comparator_identity"]==identity(a.server) and ref["comparator_flags"]==FLAGS and ref["sampling"]==BASE and ref["teacher_forced_ids"]==IDS and ref["model_sha256"]==SHA
    modes={}
    for mode in ("fast","compat","compat-zen4-swiglu","compat-zen4-swiglu-conv","compat-zen4-attention"):
        d=native(a.binary,a.model,mode);assert d["artifact_sha256"]==SHA and d["arithmetic"]==mode and d["context"]==128 and not d["quality_gate_passed"] and d["full_logits_exported"]
        rows=[]
        for i,(n,r) in enumerate(zip(d["positions"],ref["positions"])):
            raw=bytes.fromhex(n["logits_f32le_hex"]);assert len(raw)==VOCAB*4
            assert hashlib.sha256(raw).hexdigest()==n["logits_f32le_sha256"]
            vals=struct.unpack("<%sf"%VOCAB,raw);assert all(map(math.isfinite,vals))
            q=metrics(r["raw_logprobs"],vals);la=q.pop("reference_target_log_probability");lb=q.pop("native_target_log_probability")
            best=max(range(VOCAB),key=lambda k:(vals[k],-k));assert best==n["greedy_id"]
            target=IDS[i+1];assert abs(lb[target]-n["target_log_probability"])<1e-7
            rows.append(dict(position=i+1,target=target,native_greedy=best,reference_greedy=r["greedy_id"],native_target_lp=lb[target],reference_target_lp=la[target],decisive_margin_22_minus_1278=vals[22]-vals[1278],native_logit_sha256=n["logits_f32le_sha256"],**q))
        assert len(rows)==4
        modes[mode]=rows
    old=modes["fast"];compat=modes["compat"];candidate=modes["compat-zen4-attention"]
    assert old[2]["native_greedy"]==1278 and compat[2]["native_greedy"]==22 and compat[2]["reference_greedy"]==22
    matched=all(v["native_greedy"]==v["reference_greedy"] for v in candidate)
    no_regression=all(v["reference_to_native_kl"]<=c["reference_to_native_kl"]+1e-12 for v,c in zip(candidate,compat))
    improvement=any(v["reference_to_native_kl"]<c["reference_to_native_kl"]-1e-12 for v,c in zip(candidate,compat))
    accepted=matched and no_regression and improvement
    near_exact=matched and all(v["reference_to_native_kl"]<=1e-12 and v["normalized_logprob_max_abs"]<=2e-6 for v in candidate)
    report=dict(schema=1,binary_sha256=digest(a.binary),model_sha256=SHA,reference_cache_sha256=digest(a.reference),reference_identity=ref["comparator_identity"],comparator_flags=FLAGS,greedy_all_four=matched,kl_nonregression_each=no_regression,kl_improvement_any=improvement,diagnostic_improvement=accepted,frozen_four_near_exact=near_exact,near_exact_max_kl=1e-12,near_exact_max_normalized_lp_abs=2e-6,whole_model_quality_gate_passed=False,default_changed=False,modes=modes,original_unchanged=digest(a.model)==SHA)
    with a.out.open("x") as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ("modes","reference_identity")}))
if __name__=="__main__":main()
