#!/usr/bin/env python3
"""Independent installed typed feature inventory and actual runtime receipts."""
import argparse,json,pathlib,subprocess
p=argparse.ArgumentParser()
p.add_argument("--binary",required=True,type=pathlib.Path)
p.add_argument("--tiny",required=True,type=pathlib.Path)
p.add_argument("--qwen",type=pathlib.Path)
a=p.parse_args()
bin=str(a.binary.resolve())
def call(*args,ok=True):
    r=subprocess.run([bin,*map(str,args)],capture_output=True,timeout=90)
    assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[:700])
    return r
schema=json.loads(call("feature-flags").stdout)
assert schema["typed_inventory_revision"]==2 and schema["runtime_active"] is None
flags={(x["command"],x["flag"]):x for x in schema["flags"]}
assert len(flags)==len(schema["flags"])
for row in flags.values():
    assert row["requested"] is row["effective"] is row["active"] is None
    assert all(row[k] for k in ("units","value_type","scope","available_values","constraints","effect","evidence_tier","active_report"))
    if row["scope"]!="legacy-specialized-diagnostic":assert row["value_type"]!="route-specific"
assert flags["generate","--threads"]["typed_default"]==1
assert flags["generate","--mode"]["enum_values"]==["scalar","fast","fused","q8a","compat","q8zen4"]
assert flags["generate","--output"]["typed_default"] is None
assert flags["sample-ids","--deadline-ms"]["units"]=="milliseconds"
assert flags["sample-ids","--temperature"]["typed_default"]==0
assert flags["llama-kv-run-ids","k-precision"]["enum_values"]==["f32","f16","bf16"]
assert 12 in flags["quantize","target-type"]["enum_values"]
assert flags["http:qwen/chat/completions","temperature"]["typed_default"]==0
for unsupported in ("--gpu-layers","--kv-type-k","--backend","--numa","--threads-batch"):
    r=call("generate","--model","/nonexistent","--max-tokens",1,unsupported,1,"--ids",1,ok=False)
    assert not r.stdout
def generation(path,sha,mode,expected,capacity,active_capacity):
    r=call("generate","--model",path.resolve(),"--sha256",sha,"--context",capacity,"--max-tokens",1,"--threads",1,"--mode",mode,"--ids",1)
    assert list(map(int,r.stdout.splitlines()))==[expected]
    lines=[x for x in r.stderr.decode().splitlines() if x.startswith("ALTRA feature-state ")]
    assert len(lines)==1
    receipt=json.loads(lines[0].split("ALTRA feature-state ",1)[1])
    assert receipt["requested"]["context"]==capacity and receipt["requested"]["mode"]==mode
    active=receipt["active"]
    assert active["context_capacity"]==active_capacity and active["worker_cap"]==1
    assert active["backend"]=="cpu" and active["arithmetic"]==mode
    assert active["speculative"] is False and active["gpu_fallback"] is False
    assert active["kv_key_precision"]==active["kv_value_precision"]=="f32"
    return receipt
tiny=generation(a.tiny,"2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6","scalar",9038,8,128)
qwen=None
if a.qwen:qwen=generation(a.qwen,"ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e","q8zen4",14582,16,16)
r=call("sample-ids","tiny",a.tiny.resolve(),1,"--seed",19,"--temperature",0,"--context",8,"--top-k",4,"--","1")
samples=[json.loads(x) for x in r.stdout.splitlines()]
sc=samples[0]
assert sc["type"]=="config" and sc["profile"]["requested"]["top_k"]==4
assert sc["profile"]["effective"]["top_k"] is None and sc["profile"]["effective"]["seed"] is None
call("sample-ids","tiny","/nonexistent",1,"--dry-base",2,"--","1",ok=False)
call("serve-local-queue","/nonexistent","alias","0"*64,0,4,9,1000,ok=False)
print(json.dumps({"schema":1,"passed":True,"controls":len(flags),"ordinary_typed_controls":sum(x["scope"]!="legacy-specialized-diagnostic" for x in flags.values()),"tiny_runtime":tiny,"qwen_runtime":qwen,"greedy_inactive_filter_observed":True,"unknown_flags_refused":True},indent=2))
