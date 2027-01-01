#!/usr/bin/env python3
"""Actual native schema and effective-state witness, no hardware qualification implied."""
import argparse,json,re,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("model",type=Path);a=p.parse_args()
bin=a.binary.resolve();model=a.model.resolve()
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def call(*args):
    return subprocess.run([bin,*map(str,args)],capture_output=True,timeout=60)
def ok(*args):
    x=call(*args);assert x.returncode==0,x.stderr;return x
doc=json.loads(ok("feature-flags").stdout)
assert doc["schema"]==1 and doc["feature_flags_version"]=="1.0"
assert doc["experimental_default"] is False and doc["runtime_active"] is None
assert doc["legacy_developer_receipts_complete"] is False
keys={(r["command"],r["flag"]) for r in doc["flags"]}
assert len(keys)==len(doc["flags"])
for r in doc["flags"]:
    assert set(r)=={"command","flag","available_values","default","constraints","effect","evidence_tier","active_report","active","value_type","units","scope","typed_default","enum_values","requested","effective","state"}
    assert r["active"] is None and r["requested"] is None and r["effective"] is None
    assert r["value_type"] and r["units"] and r["scope"] and r["state"]
    assert all(r[k] for k in ("available_values","default","constraints","effect","evidence_tier","active_report"))
help_text=ok("generate","--help").stdout.decode()
generate_flags={"--env","--model","--sha256","--max-tokens","--context","--threads","--mode","--k-precision","--v-precision","--rope","--ids","--config","--named-profile","--prompt","--prompt-file","--stdin","--ids-file","--ids-stdin","--interactive","--output","--log"}
generate_flags.update({"--load-mode","--fit","--ram-limit","--vram-limit","--expert-cache","--expert-cpu-share","--prefetch","--placement","--overlap","--fallback"})
generate_flags.update({'--draft-model', '--profile', '--ctx-size', '--flash-attn', '--strict', '--kv-offload', '--kv-type-k', '--draft-kv', '--rope-scaling', '--power-profile', '--thermal-limit', '--context-shift', '--context-keep', '--context-shift-drop', '--draft-device', '--batch-size', '--draft-depth', '--draft-context', '--draft-threads', '--draft-quant', '--draft-confidence-bp', '--trace', '--kv-type-v', '--seed', '--draft-sha256', '--deadline', '--ubatch-size', '--no-cache', '--spec-type', '--activation-type'})
generate_flags.update({'--tensor-split', '--numa', '--gpu-layers', '--tensor-override', '--main-gpu', '--cpu-affinity', '--cpu-only', '--split-mode', '--threads-batch', '--device', '--backend'})
generate_flags.update({"--hybrid-percent","--hybrid-placement","--host-staging-limit"})
assert {k for c,k in keys if c=="generate"}==generate_flags
rows={r["flag"]:r for r in doc["flags"] if r["command"]=="generate"}
assert rows["--backend"]["enum_values"]==["cpu","opencl"] and rows["--device"]["enum_values"]==["cpu","gpu"]
assert rows["--hybrid-placement"]["enum_values"]==["stream","resident"]
assert rows["--host-staging-limit"]["units"]=="bytes" and rows["--hybrid-percent"]["units"]=="percent"
assert all(k in help_text for k in generate_flags)
sample_help=ok("sample-ids-help").stdout.decode()
assert {k for c,k in keys if c=="sample-ids"}==set(re.findall(r"--[a-z][a-z0-9-]+",sample_help))
assert {c for c,_ in keys}>={"lfm-speculate","lfm-batched","moe-run-mode","lfm-graph","lfm-graph-trace","lfm-graph-auto","lfm-resident","lfm-thermal-run"}
assert ok("verify-model",model,SHA).returncode==0
PREFIX=b"ALTRA feature-state "
def receipt(x):
    lines=[line[len(PREFIX):] for line in x.stderr.splitlines() if line.startswith(PREFIX)]
    assert len(lines)==1
    assert str(model).encode() not in lines[0]
    return json.loads(lines[0])
base=["generate","--model",model,"--sha256",SHA,"--max-tokens","2"]
r=ok(*base,"--ids","1")
assert r.stdout.splitlines()==[b"9038",b"2501"]
d=receipt(r)
assert d["requested"]=={"mode":"scalar","threads":1,"context":3,"max_tokens":2,"prompt_count":1,"explicit_digest":True,"k_precision":"f32","v_precision":"f32","rope":"original"}
assert d["active"]["context_capacity"]==128 and d["active"]["worker_cap"]==1
assert d["active"]["arithmetic"]=="scalar" and d["active"]["backend"]=="cpu"
assert not any(d["active"][k] for k in ("speculative","network_fallback","gpu_fallback"))
explicit=ok(*base,"--context","32","--mode","q8a","--ids","1")
q=receipt(explicit)
assert q["requested"]["mode"]=="q8a" and q["active"]["arithmetic"]=="q8a"
assert q["requested"]["context"]==32 and q["active"]["context_capacity"]==128
for more in [["--mode","fused"],["--threads","2"],["--mode","gpu"],["--context","1"],["--context","129"]]:
    x=call(*base,*more,"--ids","1")
    assert x.returncode and not x.stdout and PREFIX not in x.stderr
new=ok(*base,"--output","json","--prompt","Hello")
assert json.loads(new.stdout)["schema"]==1 and receipt(new)["requested"]["prompt_count"]>0
io=[json.loads(x[len(b"ALTRA input-output "):]) for x in new.stderr.splitlines() if x.startswith(b"ALTRA input-output ")]
assert io==[{"schema":1,"source":"argv-text","output":"json","input_values_logged":False}]
assert b"Hello" not in new.stderr
s=ok("sample-ids","tiny",model,"2","--top-k","3","--top-logprobs","2","--","1")
cfg=json.loads(s.stdout.splitlines()[0])
assert cfg["generation_mode"]=="greedy" and cfg["top_k"]==3 and cfg["stochastic_filters_active"] is False
assert cfg["top_logprobs"]==2
print(json.dumps({"schema":1,"inventory_controls":len(keys),"native_default_and_explicit_receipts":[d,q],"refusals":5,
                  "sample_requested_top_k":3,"sample_stochastic_filters_active":False,"sample_top_logprobs":2,
                  "boundary":"actual Linux Tiny native runtime; legacy experimental active-state reporting incomplete; no GPU or full model claim"}))
