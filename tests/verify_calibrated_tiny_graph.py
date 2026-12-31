#!/usr/bin/env python3
"""An actual full Tiny graph, consuming bounded exact operator cost profiles."""
import hashlib,json,os,statistics,subprocess,sys,tempfile
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def hs(data):return hashlib.sha256(data).hexdigest()
def canonical(obj):return json.dumps(obj,separators=(",",":"),ensure_ascii=False).encode()
def verify(binary,model):
    bd=digest(binary);assert digest(model)==SHA
    def call(*args,refuse=False,affinity=False):
        cmd=[str(binary),*map(str,args)]
        if affinity:cmd=["taskset","-c",str(min(os.sched_getaffinity(0))),*cmd]
        r=subprocess.run(cmd,capture_output=True,timeout=120)
        if refuse:assert r.returncode==2 and not r.stdout,(cmd[:3],r.returncode,r.stdout[:300],r.stderr[-1000:])
        else:assert r.returncode==0,(cmd[:3],r.returncode,r.stdout[:300],r.stderr[-1000:])
        return r.stdout
    with tempfile.TemporaryDirectory(prefix="altra-calibrated-graph") as d:
        root=Path(d);profiles=[];pins=[];raw=[]
        roles=[("blk.0.attn_q.weight",288),("blk.1.attn_v.weight",288),("blk.2.ffn_gate.weight",768),("blk.3.ffn_up.weight",768),("blk.4.ffn_down.weight",288),("blk.5.attn_output.weight",288)]
        for i,(role,n) in enumerate(roles):
            path=root/f"{i}.altra-cpu-calibration.json"
            r=call("calibrate-cpu-matrix",model,SHA,role,n,1,"decode-matvec","simd",path)
            assert path.read_bytes()==r
            p=json.loads(r);assert p["payload"]["numeric_match"] and p["payload"]["key"]["rows"]==n
            profiles.append(p);pins.extend([path,hs(r)]);raw.append(r)
        assert any(p["payload"]["selected"]=="simd" for p in profiles),"No SIMD profile passed conservative measured selection; no affirmative candidate closure."
        def cmd(pins,ids):return ("tiny-calibrated-run",model,SHA,4,len(pins)//2,*pins,"--ids",*ids)
        cases=[]
        for ids in ([1],[1,9038,2501],[1,9038,2501],[1],[1],[1,9038,2501]):
            r=json.loads(call(*cmd(pins,ids)))
            baseline=list(map(int,call("generate","--model",model,"--sha256",SHA,"--mode","scalar","--context",128,"--max-tokens",4,"--ids",*ids).split()))
            assert r["binary_sha256"]==bd and r["model_sha256"]==SHA and r["output_ids"]==baseline
            d=r["decode_positions"];assert d==3 and len(r["position_checks"])==3 and r["whole_graph_greedy_parity"]
            assert r["prefill_scalar"] and r["output_head_scalar"] and not r["physical_gpu_claimed"] and not r["auto_apply"]
            assert len(r["profiles"])==len(profiles) and r["max_abs_state_or_logit_error"]<=.002
            expected_simd=0
            for i,(x,p) in enumerate(zip(r["profiles"],profiles)):
                pr=x["profile"];q=p["payload"];sel=q["selected"]
                assert pr["receipt_sha256"]==pins[2*i+1] and pr["key"]==q["key"]
                assert pr["reference_ns"]==q["reference_ns"] and pr["candidate_ns"]==q["candidate_ns"]
                assert pr["selected"]==sel and pr["cost_samples_ns"]==q["candidate_ns" if sel=="simd" else "reference_ns"]
                assert pr["cost_p50_ns"]==statistics.median(pr["cost_samples_ns"])
                assert x["actual_calls"]==d and x["actual_simd_calls"]==(d if sel=="simd" else 0) and x["selected_elapsed_ns"]>0
                expected_simd+=x["actual_simd_calls"]
            assert r["actual_calibrated_simd_calls"]==expected_simd>0
            for v in r["position_checks"]:
                assert all(0<=v[k]<=.002 for k in ("max_abs_logits_error","max_abs_keys_error","max_abs_values_error"))
                assert len(v["scalar_logits_sha256"])==len(v["planned_logits_sha256"])==64
                assert v["actual_layer_lookups"]==[7]*6
                assert len(v["selection_ns_by_layer"])==len(v["numeric_audit_ns_by_layer"])==6
                assert all(type(x) is int and x>=0 for x in v["selection_ns_by_layer"]+v["numeric_audit_ns_by_layer"])
                assert sum(v["selection_ns_by_layer"])==v["selector_ns"]>0
                assert v["scalar_valid_step_ns"]>0 and v["planned_audited_step_ns"]>0
                assert sum(v["numeric_audit_ns_by_layer"])>0 and v["profile_revalidation_ns"]>0 and v["whole_quality_compare_ns"]>0
                assert v["selector_ppm_of_scalar_step"]==v["selector_ns"]*1000000//v["scalar_valid_step_ns"]
                assert v["selector_ns"]+sum(v["numeric_audit_ns_by_layer"])<=v["planned_audited_step_ns"]
            assert [v["ordering"] for v in r["position_checks"]]==["scalar-first","planned-first","scalar-first"]
            ratios=[v["selector_ppm_of_scalar_step"] for v in r["position_checks"]]
            assert r["selector_median_ppm"]==int(statistics.median(ratios))
            assert r["selector_target_ppm_exclusive"]==10000 and r["selector_within_target"]==(r["selector_median_ppm"]<10000)
            assert r["max_role_lookups_per_layer"]==7
            assert r["selector_candidate"]==("bounded-lookup-qualified-local-audit" if r["selector_within_target"] else "reject-dynamic-selector-retain-fixed-default")
            cases.append(r)
        wrong=list(pins);wrong[1]="0"*64;call(*cmd(wrong,[1]),refuse=True)
        call(*cmd(pins+[pins[0],pins[1]],[1]),refuse=True)
        prefix=root/"prefix.altra-cpu-calibration.json"
        r=call("calibrate-cpu-matrix",model,SHA,roles[0][0],64,1,"decode-matvec","simd",prefix)
        call(*cmd([prefix,hs(r)],[1]),refuse=True)
        stale=root/"stale.altra-cpu-calibration.json"
        bad=json.loads(raw[0]);bad["payload"]["key"]["sampled_at"]="2000-01-01T00:00:00Z"
        bad["payload_sha256"]=hs(canonical(bad["payload"]));data=canonical(bad)+b"\n"
        stale.write_bytes(data);stale.chmod(0o600);call(*cmd([stale,hs(data)],[1]),refuse=True)
        if len(os.sched_getaffinity(0))>1:call(*cmd(pins,[1]),refuse=True,affinity=True)
        else:raise AssertionError("Need actual restricted affinity witness")
        assert digest(model)==SHA
    allsteps=[v for x in cases for v in x["position_checks"]];median=int(statistics.median(v["selector_ppm_of_scalar_step"] for v in allsteps))
    return {"schema":1,"binary_sha256":bd,"model_sha256":SHA,"source_unchanged":True,
            "actual_profile_count":len(roles),"actual_native_samples":10*len(roles),"actual_full_graph_cases":cases,
            "actual_calibrated_simd_calls":sum(x["actual_calibrated_simd_calls"] for x in cases),
            "refusal_count":5,"actual_selector_steps":len(allsteps),"actual_role_lookups":sum(sum(v["actual_layer_lookups"]) for v in allsteps),
            "actual_selector_p50_ns":statistics.median(v["selector_ns"] for v in allsteps),
            "actual_scalar_step_p50_ns":statistics.median(v["scalar_valid_step_ns"] for v in allsteps),
            "actual_planned_audited_step_p50_ns":statistics.median(v["planned_audited_step_ns"] for v in allsteps),
            "actual_revalidation_p50_ns":statistics.median(v["profile_revalidation_ns"] for v in allsteps),
            "actual_numeric_audit_p50_ns":statistics.median(sum(v["numeric_audit_ns_by_layer"]) for v in allsteps),
            "actual_full_quality_compare_p50_ns":statistics.median(v["whole_quality_compare_ns"] for v in allsteps),
            "selector_median_ppm":median,"selector_target_ppm_exclusive":10000,"selector_within_target":median<10000,
            "selector_candidate":"bounded-lookup-qualified-local-audit" if median<10000 else "reject-dynamic-selector-retain-fixed-default",
            "default_changed":False,"physical_gpu_claimed":False,"scope":"Tiny full graph, selected complete Q8 decode roles only, per-op scalar tolerance and actual full scalar graph IDs/logits/KV; scalar prefill/head"}
if __name__=="__main__":print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
