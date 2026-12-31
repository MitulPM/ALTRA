#!/usr/bin/env python3
"""Separate pinned comparator ISA ablation; never relax frozen hosted failure."""
import argparse,hashlib,json,pathlib,subprocess
SHA="9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
N=112
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
p=argparse.ArgumentParser()
for k in ("consumer","model","comparator-dir","hosted-negative","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
a=p.parse_args();assert sha(a.model)==SHA and not a.output.exists()
d=json.loads(a.hosted_negative.read_text());assert d["frozen_model_sha256"]==SHA and d["first_divergent_index_zero_based"]==35 and not d["exact_generation_parity"]
native=d["actual_ids"][:N];hosted=d["reference_ids"][:N];assert len(native)==99 and len(hosted)==N
report={"consumer_sha256":sha(a.consumer),"protocol_sha256":sha(__file__),"model_sha256":SHA,"hosted_negative_sha256":sha(a.hosted_negative),
"scope":"Direct pinned b13368 CPU backend factor only. Same model/prompt/context512/b32/ub32/KV F32; exactly one explicitly registered CPU plugin, single worker. Full separate 112-token cap replay against immutable hosted failed native/reference IDs. Not a rerun on hosted CPU, not proof of selected hosted plugin, not a replacement acceptance gate.",
"hosted_native_prefix":native,"hosted_reference_prefix":hosted,"rows":[]}
def persist():a.output.write_text(json.dumps(report,indent=2)+"\n")
persist()
for plugin in ("haswell","zen4"):
    lib=a.comparator_dir/("libggml-cpu-"+plugin+".so")
    r=subprocess.run([str(a.consumer.resolve()),str(a.model.resolve()),str(lib.resolve())],capture_output=True,timeout=300,cwd=a.comparator_dir)
    ids=list(map(int,r.stdout.splitlines()));log=r.stderr.decode(errors="replace")
    assert r.returncode==0 and len(ids) in (99,N) and ("loaded CPU backend from "+str(lib.resolve())) in log and "devices=1" in log,(plugin,r.returncode,log[-2000:])
    row={"plugin":plugin,"plugin_sha256":sha(lib),"ids":ids,"matches_hosted_native_prefix":ids==native,"matches_hosted_reference_prefix":ids==hosted,
         "common_native_prefix":next((i for i,(x,y) in enumerate(zip(ids,native))if x!=y),min(len(ids),len(native))),"common_hosted_reference_prefix":next((i for i,(x,y) in enumerate(zip(ids,hosted))if x!=y),min(len(ids),len(hosted))),
         "actual_plugin_registration":[line for line in log.splitlines() if "loaded CPU backend" in line or "explicit comparator CPU" in line]}
    report["rows"].append(row);persist();print(row,flush=True)
assert sha(a.model)==SHA
report["model_unchanged"]=True;persist()
