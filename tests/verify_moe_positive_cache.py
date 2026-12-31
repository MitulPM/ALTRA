#!/usr/bin/env python3
"""Genuine full official MoE predictive-cache and separate known-demand experiment.
Both positive gates require physical bytes and hits; no timing/threshold override."""
import argparse, hashlib, json, pathlib, re, subprocess
SHA="3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20"
SIZE=8868428480
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    ap=argparse.ArgumentParser()
    for k in ("altra","model","output"):ap.add_argument("--"+k,required=True,type=pathlib.Path)
    a=ap.parse_args();b=a.altra.resolve(strict=True);m=a.model.resolve(strict=True)
    assert m.stat().st_size==SIZE and digest(m)==SHA
    start=m.stat();receipt={"binary_sha256":digest(b),"model_sha256":SHA,"actual_full_model_cases":[],"known_routed_warm_probe":None,"positive_predictive_cache":False,"positive_known_demand_cache":False,"status":"held","speed_claimed":False}
    def run(*args):return subprocess.run([str(b),*map(str,args)],capture_output=True,text=True,timeout=600)
    def extract(line,prefix):
        x=re.search(prefix+r" (.*)",line);assert x,line[-2000:]
        return dict(v.split("=",1) for v in x.group(1).split("; "))
    try:
        ids=None; exact_trace=None
        # Same bounded repeated pattern both paths; 8 prefill positions permit
        # six post-minimum observations rather than the one in the earlier test.
        for cap,prefetch in [(0,0),(256*1024*1024,1)]:
            r=run("moe-run-mode",m,8,"cache","--expert-cache",cap,"--prefetch",prefetch,
                  "--expert-cpu-share",100,"--ram-limit",1024**3,"--vram-limit",0,"--fit","true","--load-mode","read",
                  "--placement","fixed","--overlap","false","--fallback","refuse","--audit-equivalence",1,"--ids",1,10,1,10,1,10,1,10)
            assert r.returncode==0,(r.returncode,r.stderr[-3000:])
            result=[int(t) for t in r.stdout.splitlines()];assert result and len(result)<=8
            req=extract(r.stderr,"ALTRA expert-controls");obs=extract(r.stderr,"ALTRA expert-observed")
            proof_lines=[line.removeprefix("ALTRA expert-step-proof ") for line in r.stderr.splitlines() if line.startswith("ALTRA expert-step-proof ")]
            trace=[json.loads(line) for line in proof_lines]
            prompt=[1,10,1,10,1,10,1,10]
            assert len(trace)==len(prompt)+len(result)
            for j,row in enumerate(trace):
                assert set(row)=={"position","token","route_ids","hidden_f32le_sha256","logits_f32le_sha256"}
                assert type(row["position"]) is int and row["position"]==j and row["token"]==(prompt+result)[j]
                route=row["route_ids"];assert len(route)==22*4
                assert all(type(x) is int and 0<=x<32 for x in route)
                assert all(len(set(route[k:k+4]))==4 for k in range(0,len(route),4))
                assert re.fullmatch(r"[0-9a-f]{64}",row["hidden_f32le_sha256"])
                needs_logits=j==len(prompt)-1 or (len(prompt)<=j<len(trace)-1 and row["token"]!=7)
                assert (row["logits_f32le_sha256"] is not None)==needs_logits
                if needs_logits:assert re.fullmatch(r"[0-9a-f]{64}",row["logits_f32le_sha256"])
            assert sum(line.startswith("ALTRA expert-consumer-proof ") for line in r.stderr.splitlines())==1
            consumer=extract(r.stderr,"ALTRA expert-consumer-proof")
            assert set(consumer)=={"verified_reads","verified_bytes"}
            assert int(consumer["verified_reads"])==int(obs["cache_reads"])
            assert (int(consumer["verified_bytes"])>0)==bool(int(obs["cache_reads"]))
            if not prefetch:exact_trace=trace
            else:assert trace==exact_trace
            assert int(req["effective_cache_limit_bytes"])==cap and int(obs["resident_cache_bytes"])<=cap
            assert int(obs["gpu_pairs"])==0 and obs["cpu_share_percent"]=="100" and int(obs["direct_reads"])>0
            assert int(obs["forecast_eligible_parts"])==sum(int(obs[k]) for k in ("forecast_unprofiled","forecast_nonpositive_read_savings","forecast_policy_denied","forecast_already_ready","prefetch_queued"))
            assert int(obs["prefetch_refused"])==sum(int(obs[k]) for k in ("forecast_unprofiled","forecast_nonpositive_read_savings","forecast_policy_denied"))
            if not prefetch:
                assert all(int(obs[k])==0 for k in ("cache_reads","prefetch_bytes","prefetch_queued","forecast_windows","forecast_experts","forecast_eligible_parts"))
                ids=result
            else:
                assert result==ids
                assert int(obs["forecast_windows"])>0 and int(obs["forecast_experts"])>0 and int(obs["forecast_eligible_parts"])>0
                receipt["positive_predictive_cache"]=all(int(obs[k])>0 for k in ("prefetch_queued","prefetch_bytes","cache_reads","queue_completed","queue_moved_bytes"))
            receipt["actual_full_model_cases"].append({"prompt_ids":[1,10,1,10,1,10,1,10],"output_ids":result,"requested":req,"observed":obs,"step_proof":trace,"consumer_proof":consumer})
        # Separately: warm a real range chosen by the actual native router for
        # a deterministic repeated layer input. Every planned repeat is executed.
        p=run("moe-cache-probe",m,2,16,256*1024*1024,1024**3)
        probe=json.loads(p.stdout)
        assert p.returncode in (0,2) and probe["model_sha256"]==SHA and probe["actual_routed_layer"]==2
        assert len(probe["actual_router_experts"])==len(set(probe["actual_router_experts"]))==4 and all(0<=x<32 for x in probe["actual_router_experts"])
        assert probe["actual_repeated_demands"]==16 and probe["exact_repeated_output_values"]==15*2048
        assert probe["full_generation"] is False and probe["predictive_prefetch"] is False and probe["speed_claimed"] is False
        assert 1<=probe["candidate_parts_examined"]<=12 and 0<=probe["resident_bytes"]<=probe["cache_limit_bytes"]==256*1024*1024
        positive=probe["verified_warm_bytes"]>0 and probe["actual_cache_reads"]>=15 and probe["resident_bytes"]>=probe["verified_warm_bytes"] and probe["queue_moved_bytes"]>=probe["verified_warm_bytes"]
        assert probe["selected_expert"] in probe["actual_router_experts"] if positive else probe["selected_expert"] is None
        assert probe["positive_cache_witness"]==positive and (p.returncode==0)==positive
        receipt["known_routed_warm_probe"]=probe;receipt["positive_known_demand_cache"]=positive
        # Controlled queue pressure over actual official model range bytes,
        # using the same production executor/limits and actual native route.
        # Logical request hints are stress inputs, not measured performance.
        q=run("moe-priority-probe",m)
        assert q.returncode==0,(q.returncode,q.stderr[-3000:])
        priority=json.loads(q.stdout)
        assert priority["model_sha256"]==SHA and priority["actual_routed_layer"]==2
        assert priority["actual_router_experts"]==probe["actual_router_experts"]
        assert (priority["queue_slots"],priority["queue_bytes"],priority["reserved_mandatory_slots"],priority["reserved_mandatory_bytes"])==(8,24*1024**2,2,4*1024**2)
        assert priority["speculative_saturation_pending"]==5 and 0<priority["speculative_saturation_bytes"]<=20*1024**2
        assert priority["extra_speculation_refused"]==1 and priority["mandatory_jobs_before_backlog"]==6
        assert priority["mandatory_exact_bytes"]>0 and priority["actual_moved_bytes"]>priority["mandatory_exact_bytes"]
        assert priority["already_pending_upgrade_dispatched_first"] is True
        assert priority["pending_cancelled_unpublished"]==priority["dispatch_cancelled_zero_bytes"]==priority["speculation_resumed_after_mandatory"]==priority["expired_unpublished"]==1
        assert priority["queue_completed"]==9 and priority["remaining_queue"]==priority["wasted_bytes"]==0
        assert priority["actual_moved_bytes"]==priority["resident_bytes"]<=256*1024**2
        assert priority["exact_consumer_digest_and_stale_checkout_refusals"]==8
        assert priority["controlled_logical_costs_and_deadlines"] is True and priority["physical_gpu_executed"] is priority["speed_claimed"] is False
        receipt["actual_official_priority_backlog"]=priority
        assert m.stat().st_ino==start.st_ino and m.stat().st_size==start.st_size and m.stat().st_mtime_ns==start.st_mtime_ns and digest(m)==SHA
        receipt["source_unchanged"]=True
        receipt["route_and_raw_f32_prediction_parity"]=True
        receipt["cache_consumption_verified_before_return"]=True
        receipt["status"]="pass" if receipt["positive_predictive_cache"] and positive else "held"
        return 0 if receipt["status"]=="pass" else 2
    finally:
        a.output.write_text(json.dumps(receipt,indent=2)+"\n");print(json.dumps(receipt,indent=2))
if __name__=="__main__":raise SystemExit(main())
