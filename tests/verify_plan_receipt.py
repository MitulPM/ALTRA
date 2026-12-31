#!/usr/bin/env python3
"""Actual native planned TinyStories request and independent identity/refusal tests."""
import argparse, hashlib, json, os, shutil, subprocess, tempfile
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"

def verify(binary,model):
    binary=Path(binary).resolve(strict=True);model=Path(model).resolve(strict=True)
    assert hashlib.sha256(model.read_bytes()).hexdigest()==SHA
    cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>1
    def call(*args,exe=binary,cpu=cpus[0],ok=True):
        proc=subprocess.run(["taskset","-c",str(cpu),str(exe),*map(str,args)],capture_output=True,timeout=90)
        if ok:assert proc.returncode==0,(proc.returncode,proc.stderr[:500])
        else:assert proc.returncode!=0 and not proc.stdout,(proc.returncode,proc.stdout[:500])
        return proc.stdout
    config=["128","1","scalar","3","1"]
    with tempfile.TemporaryDirectory(prefix="altra-plan-receipt-") as d:
        root=Path(d);raw=call("plan-receipt",model,SHA,*config)
        proof=json.loads(raw);plan=proof["plan"];allocation=plan["allocation"]
        # Independent digest of stable canonical embedded object; Python
        # insertion order and compact separators retain native field order.
        payload=json.dumps(plan,ensure_ascii=False,separators=(",",":")).encode()
        assert proof["plan_sha256"]==hashlib.sha256(payload).hexdigest()
        assert allocation["estimated_total_bytes"]==sum(allocation[k] for k in ("weights_bytes","state_bytes","scratch_reserve_bytes","headroom_bytes"))
        assert allocation["weights_bytes"]==model.stat().st_size and allocation["planned_gpu_bytes"]==0
        assert plan["device_vram_observed_bytes"] is None and plan["actual_resident_bytes"] is None
        assert proof["estimated_fit"] and not plan["runtime_validated"] and plan["reasons"]
        assert plan["model_sha256"]==SHA and plan["binary_sha256"]==hashlib.sha256(binary.read_bytes()).hexdigest()
        assert plan["request"]=={"context":128,"workers":1,"mode":"scalar","max_tokens":3,"prompt_tokens":1}
        assert str(model).encode() not in raw and str(binary).encode() not in raw
        # Volatile host memory may vary, immutable plan digest must not.
        second=json.loads(call("plan-receipt",model,SHA,*config))
        assert second["plan_sha256"]==proof["plan_sha256"] and second["plan"]==plan
        receipt=root/"plan.json";receipt.write_bytes(raw)
        receipt_sha=hashlib.sha256(raw).hexdigest()
        checked=json.loads(call("plan-check",receipt,receipt_sha,model,SHA,*config))
        assert checked["plan_sha256"]==proof["plan_sha256"] and checked["estimated_fit"]
        planned=call("plan-run",receipt,receipt_sha,model,SHA,*config,"1")
        normal=call("generate","--model",model,"--sha256",SHA,"--context","128","--threads","1","--mode","scalar","--max-tokens","3","--ids","1")
        assert planned==normal==b"9038\n2501\n263\n"
        # Transfer receipt by exact bytes, not original file path.
        copied=root/"copied.json";shutil.copyfile(receipt,copied)
        assert call("plan-run",copied,receipt_sha,model,SHA,*config,"1")==planned
        call("plan-run",receipt,"0"*64,model,SHA,*config,"1",ok=False)
        for invalid in (["64","1","scalar","3","1"],["128","1","fast","3","1"],["128","1","scalar","2","1"],["128","2","scalar","3","1"],["128","1","scalar","3","2"]):
            call("plan-check",receipt,receipt_sha,model,SHA,*invalid,ok=False)
        call("plan-run",receipt,receipt_sha,model,SHA,*config,"1","2",ok=False)
        call("plan-run",receipt,receipt_sha,model,SHA,*config,"1",cpu=cpus[1],ok=False)
        bad=root/"bad-model";bad.write_text("not a model")
        call("plan-run",receipt,receipt_sha,bad,SHA,*config,"1",ok=False)
        changed=root/"changed-binary";shutil.copyfile(binary,changed);changed.chmod(0o700)
        with changed.open("ab") as f:f.write(b"changed immutable runtime identity")
        call("plan-run",receipt,receipt_sha,model,SHA,*config,"1",exe=changed,ok=False)
        forgery=root/"forged.json";altered=raw.replace(b'"runtime_validated":false',b'"runtime_validated":true');assert altered!=raw;forgery.write_bytes(altered)
        call("plan-check",forgery,hashlib.sha256(altered).hexdigest(),model,SHA,*config,ok=False)
        call("plan-receipt",model,SHA,"128","1","compat","3","1",ok=False)
        return {"schema":1,"model_sha256":SHA,"binary_sha256":plan["binary_sha256"],"plan_sha256":proof["plan_sha256"],"allocation":allocation,
                "immutable_plan_digest_repeated":True,"exact_ordinary_and_planned_output_ids":[9038,2501,263],
                "refusals":12,"copied_plan_receipt_accepted":True,"same_count_cpu_affinity_stale_refused":True,
                "runtime_identity_stale_refused":True,"model_change_refused":True,"config_changes_refused":5,
                "explicit_gpu_unknown_no_acceleration_claim":True,"no_path_or_prompt_recorded":True}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("binary");p.add_argument("model");a=p.parse_args();print(json.dumps(verify(a.binary,a.model),sort_keys=True,indent=2))
