#!/usr/bin/env python3
"""Independent critical-path reconstruction of actual Tiny CPU graph trace."""
import argparse,hashlib,json,math,subprocess
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
p=argparse.ArgumentParser()
for n in ("binary","model","output"):p.add_argument("--"+n,type=Path,required=True)
a=p.parse_args();assert sha(a.model)==SHA
_,tensors,_,_,_,_=parse(a.model.read_bytes())
def size(name):
    shape,code,_=tensors[name];n=math.prod(shape)
    assert code in (0,8)
    return n*4 if code==0 else n//32*34
def invoke(*args,ok=True):
    r=subprocess.run([str(a.binary),*map(str,args)],capture_output=True,timeout=120)
    assert (r.returncode==0)==ok,(args[:8],r.returncode,r.stderr[-1000:])
    if not ok:assert not r.stdout
    return r
def expected(prefill,steps,emitted):
    rows=[]
    def add(step,layer,stage,w,kr=0,kw=0,out=0):
        rows.append((step,layer,stage,w,kr,kw,out,"decode" if stage=="greedy-select" or step>=prefill else "prefill"))
    for step in range(steps):
        add(step,None,"embedding",size("token_embd.weight")//32000,out=288*4)
        for layer in range(6):
            prefix=f"blk.{layer}."
            add(step,layer,"attention-norm-qkv-rope-kv-write",sum(size(prefix+n+".weight") for n in ["attn_norm","attn_q","attn_k","attn_v"]),kw=288*8,out=288*4)
            add(step,layer,"attention-output-residual",size(prefix+"attn_output.weight"),kr=(step+1)*288*8,out=288*4)
            add(step,layer,"feedforward-norm-projections-activation-residual",sum(size(prefix+n+".weight") for n in ["ffn_norm","ffn_gate","ffn_up","ffn_down"]),out=288*4)
        add(step,None,"final-norm",size("output_norm.weight"),out=288*4)
        add(step,None,"output-projection",size("output.weight"),out=32000*4)
        add(step,None,"state-commit",0)
        if step>=prefill-1:add(step,None,"greedy-select",0,out=8)
    assert len(rows)==steps*22+emitted
    return rows
def verify_mode(mode,cap,prompt):
    args=["tiny-graph-profile",a.model,SHA,3,cap,mode,*prompt];r=invoke(*args);x=json.loads(r.stdout)
    assert x["binary_sha256"]==sha(a.binary) and x["model_sha256"]==SHA and x["mode"]==mode
    assert x["schema"]==1 and x["plan_id"]=="tiny-reference-serial-v1"
    assert x["placement"]=="cpu" and x["workers"]==1 and not x["physical_gpu_qualified"] and x["device_transfer_bytes"]==0
    assert x["actual_state_logits_and_output_equal_all_passes"] and not x["private_values_logged"] and not x["prompt_or_output_fingerprint_logged"]
    assert x["paired_pass_order"]=="ABBA" and x["measured_overhead_not_ceiling_guarantee"]
    assert str(a.model).encode() not in r.stdout and str(a.binary).encode() not in r.stdout
    assert not any(k in r.stdout for k in (b'"prompt_ids"',b'"output_ids"',b'"input_sha256"',b'"output_sha256"',b'"logits"',b'"raw_state"'))
    shape=expected(x["prefill_count"],x["executed_model_steps"],x["committed_output_count"])
    mem=x["memory"]
    assert mem["mapped_bytes"]==a.model.stat().st_size and mem["actual_allocated_kv_payload_bytes"]==6*128*288*8
    assert mem["observer_reserved_bytes"]==131072 and mem["record_wire_fields_payload_upper_bound_bytes"]==cap*11*8*2<=mem["observer_reserved_bytes"]
    assert mem["workspace_reserved_bytes"]>=mem["actual_allocated_kv_payload_bytes"]+mem["observer_reserved_bytes"] and mem["node_peak_scratch_bytes"] is None
    base=x["baseline_compute_ns"];traced=x["traced_compute_ns"];assert len(base)==len(traced)==2 and min(base+traced)>0
    assert x["observed_extra_compute_ns"]==max(0,sum(traced)-sum(base))
    summary=[]
    for t,elapsed in zip(x["traces"],traced):
        assert t["observed_events"]==len(shape) and t["dropped_events"]==max(0,len(shape)-cap)
        assert t["event_cap"]==cap and len(t["records"])==min(len(shape),cap) and t["complete_path"]==(len(shape)<=cap)
        last=compute=gaps=0;weights=reads=writes=0
        for i,(row,exp) in enumerate(zip(t["records"],shape)):
            assert (row["step"],row["layer"],row["stage"],row["logical_packed_weight_bytes"],row["logical_kv_read_bytes"],row["logical_kv_write_bytes"],row["output_payload_bytes"],row["phase"])==exp
            assert row["seq"]==i and row["depends_on"]==(i-1 if i else None)
            assert row["placement"]=="cpu" and row["queue_wait_ns"] is None and row["device_transfer_bytes"]==0 and row["node_peak_scratch_bytes"] is None
            assert row["start_ns"]>=last and row["end_ns"]>=row["start_ns"] and row["preceding_gap_ns"]==row["start_ns"]-last
            compute+=row["end_ns"]-row["start_ns"];gaps+=row["preceding_gap_ns"];last=row["end_ns"]
            weights+=row["logical_packed_weight_bytes"];reads+=row["logical_kv_read_bytes"];writes+=row["logical_kv_write_bytes"]
        assert compute+gaps==last<=t["observed_span_ns"]<=elapsed
        if t["complete_path"]:
            assert compute==t["observed_compute_ns"] and gaps==t["observed_preceding_gaps_ns"] and last==t["observed_span_ns"]
            assert writes==x["executed_model_steps"]*6*288*8 and reads==sum((i+1)*6*288*8 for i in range(x["executed_model_steps"]))
        summary.append(dict(events=t["observed_events"],dropped=t["dropped_events"],bounded_prefix_reconstructed=True,full_critical_path_reconstructed=t["complete_path"],recorded_compute_ns=compute,recorded_gaps_ns=gaps,logical_weight_bytes=weights,logical_kv_reads=reads,logical_kv_writes=writes))
    return dict(mode=mode,cap=cap,baseline_compute_ns=base,traced_compute_ns=traced,paired_overhead_fraction=(sum(traced)-sum(base))/sum(base),memory=mem,trace_reconstruction=summary)
reports=[verify_mode("scalar",512,[1,9038,2501]),verify_mode("fast",512,[1,9038,2501]),verify_mode("scalar",4,[1,9038,2501])]
for steps,cap,mode,ids in [(0,512,"scalar",[1]),(5,512,"scalar",[1]),(3,0,"scalar",[1]),(3,513,"scalar",[1]),(3,512,"gpu",[1]),(3,512,"scalar",[1]*9),(3,512,"scalar",[32000])]:
    invoke("tiny-graph-profile",a.model,SHA,steps,cap,mode,*ids,ok=False)
invoke("tiny-graph-profile",a.model,"0"*64,3,512,"scalar",1,ok=False)
assert sha(a.model)==SHA
result=dict(schema=1,binary_sha256=sha(a.binary),model_sha256=SHA,actual_reports=reports,actual_full_critical_paths=4,actual_bounded_overflow_paths=2,refusals=8,source_unchanged=True,physical_gpu_or_speed_claimed=False)
a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,sort_keys=True))
