#!/usr/bin/env python3
"""Real exact-model scoped profiles, affinity selection, explicit defaults and restore."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("model",type=Path)
a=p.parse_args();binary=str(a.binary.resolve());model=str(a.model.resolve())
with open(model,"rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>1,"two available affinity classes required"
def call(*args,cpu=cpus[0],ok=True):
    x=subprocess.run(["taskset","-c",str(cpu),binary,*map(str,args)],capture_output=True,timeout=90)
    assert (x.returncode==0)==ok,(args,x.returncode,x.stderr[:500])
    if not ok:assert not x.stdout,(args,x.stdout[:500])
    return x
def j(*args,**kw):return json.loads(call(*args,**kw).stdout)
def revision(*args,**kw):return j(*args,**kw)["revision_sha256"]
def records(p):return {x.name:x.read_bytes() for x in p.glob("record-*.altra-revision")}

with tempfile.TemporaryDirectory(prefix="altra-scope-profile-") as td:
    root=Path(td);reg=root/"registry";cfg=root/"input.altra-profile"
    cfg.write_text("ALTRA_PROFILE_V1\nmode=scalar\nthreads=1\ncontext=8\nmax-tokens=3\n");cfg.chmod(0o600)
    j("profiles-init",reg)
    a0=revision("profiles-import",reg,"first",cfg)
    a1=revision("profiles-bind",reg,"first",a0,model,SHA,"interactive")
    b0=revision("profiles-import",reg,"second",cfg,cpu=cpus[1])
    b1=revision("profiles-bind",reg,"second",b0,model,SHA,"interactive",cpu=cpus[1])
    first=j("profiles-select",reg,"interactive",model,SHA,"refuse")
    second=j("profiles-select",reg,"interactive",model,SHA,"refuse",cpu=cpus[1])
    assert first["name"]=="first" and first["revision_sha256"]==a1
    assert second["name"]=="second" and second["revision_sha256"]==b1
    assert first["hardware_sha256"]!=second["hardware_sha256"]
    assert first["status"]==second["status"]=="exact-scope-match"
    assert first["quality_certified"] is False and first["model_loaded"] is False
    assert model not in json.dumps(first) and str(root) not in json.dumps(first)
    assert j("profiles-show",reg,"first")["record"]["profile"].endswith(
        f"model-sha256={SHA}\nhardware-sha256={first['hardware_sha256']}\nusage=interactive\n")
    # Wrong hardware or SHA cannot be overridden by explicit numeric flags.
    call("generate","--named-profile",reg,"first",a1,"--model",model,"--ids","1",cpu=cpus[1],ok=False)
    call("generate","--named-profile",reg,"first",a1,"--model",model,"--sha256","0"*64,"--ids","1",ok=False)
    call("profiles-bind",reg,"first",a0,model,SHA,"interactive",ok=False)
    call("profiles-select",reg,"interactive",model,"0"*64,"defaults",ok=False)
    call("profiles-select",reg,"../unsafe",model,SHA,"defaults",ok=False)
    nonmodel=root/"nonmodel.bin";nonmodel.write_bytes(b"not a GGUF model")
    nonmodel_sha=hashlib.sha256(nonmodel.read_bytes()).hexdigest()
    call("profiles-select",reg,"interactive",nonmodel,nonmodel_sha,"defaults",ok=False)
    before=records(reg)
    eff=j("profiles-effective",reg,"first",a1,"--model",model,"--max-tokens","1","--ids","1")
    assert eff["source"]["max_tokens"]=="explicit-cli" and eff["max_tokens"]==1
    assert eff["scope"]["model_sha256"]==SHA and eff["scope"]["identity_verified"]
    actual=call("profiles-run",reg,"interactive",model,SHA,"refuse","--ids","1")
    assert actual.stdout==b"9038\n2501\n263\n"
    assert b'exact-scope-match' in actual.stderr
    assert call("profiles-run",reg,"interactive",model,SHA,"refuse","--max-tokens","1","--ids","1").stdout==b"9038\n"
    assert call("profiles-run",reg,"interactive",model,SHA,"refuse","--prompt","Once","--output","ids").stdout==call("generate","--named-profile",reg,"first",a1,"--model",model,"--prompt","Once","--output","ids").stdout
    assert records(reg)==before
    # Incompatible execution after successful identity match must not silently
    # use ordinary defaults even with explicit no-match-defaults policy.
    call("profiles-run",reg,"interactive",model,SHA,"defaults","--threads","2","--ids","1",ok=False)
    # Missing compatible scope is strict by default; only explicit policy may
    # select ordinary defaults and must still honor exact model SHA/flags.
    call("profiles-select",reg,"batch",model,SHA,"refuse",ok=False)
    miss=j("profiles-select",reg,"batch",model,SHA,"defaults")
    assert miss["status"]=="ordinary-defaults-explicit" and miss["name"] is None
    fallback=call("profiles-run",reg,"batch",model,SHA,"defaults","--max-tokens","2","--ids","1")
    assert fallback.stdout==b"9038\n2501\n" and b"ordinary-defaults-explicit" in fallback.stderr
    call("profiles-run",reg,"batch",model,SHA,"refuse","--max-tokens","2","--ids","1",ok=False)
    # Export retains binding; direct config use refuses mismatched hardware.
    exported=root/"bound.altra-profile";j("profiles-export",reg,"first",a1,exported)
    call("generate","--config",exported,"--model",model,"--ids","1",cpu=cpus[1],ok=False)
    assert call("generate","--config",exported,"--model",model,"--ids","1").stdout==actual.stdout
    call("profiles-edit",reg,"first",a1,cfg,ok=False) # cannot strip scope silently
    clone=revision("profiles-clone",reg,"first",a1,"duplicate")
    for policy in ("refuse","defaults"):
        call("profiles-select",reg,"interactive",model,SHA,policy,ok=False)
        call("profiles-run",reg,"interactive",model,SHA,policy,"--ids","1",ok=False)
    removed=revision("profiles-remove",reg,"duplicate",clone)
    assert j("profiles-select",reg,"interactive",model,SHA,"refuse")["name"]=="first"
    # Persist binding through backup/restore; edit only defaults then rollback.
    changed=root/"changed.altra-profile";changed.write_bytes(exported.read_bytes().replace(b"max-tokens=3",b"max-tokens=2"));changed.chmod(0o600)
    a2=revision("profiles-edit",reg,"first",a1,changed)
    assert call("profiles-run",reg,"interactive",model,SHA,"refuse","--ids","1").stdout==b"9038\n2501\n"
    backup=root/"backup";restored=root/"restored";original_records=records(reg)
    j("profiles-backup",reg,backup);j("profiles-restore",backup,restored)
    assert records(restored)==records(backup)==original_records
    assert j("profiles-select",restored,"interactive",model,SHA,"refuse")["revision_sha256"]==a2
    rolled=revision("profiles-rollback",restored,"first",a2,"2")
    assert call("profiles-run",restored,"interactive",model,SHA,"refuse","--ids","1").stdout==actual.stdout
    assert j("profiles-show",restored,"first")["revision_sha256"]==rolled
    assert records(reg)==records(backup)==original_records
    # Remove local compatible scope, leaving a valid different hardware scope.
    revision("profiles-remove",restored,"first",rolled)
    assert j("profiles-select",restored,"interactive",model,SHA,"defaults")["status"]=="ordinary-defaults-explicit"
    assert j("profiles-select",restored,"interactive",model,SHA,"refuse",cpu=cpus[1])["name"]=="second"
    # A damaged backup seal also cannot authorize scoped execution or default fallback.
    damaged=root/"damaged-backup";j("profiles-backup",reg,damaged)
    seal=damaged/"staging"/"BACKUP-COMPLETE";seal.write_bytes(seal.read_bytes()+b"x")
    call("profiles-select",damaged,"batch",model,SHA,"defaults",ok=False)
    call("generate","--named-profile",damaged,"first",a2,"--model",model,"--ids","1",ok=False)
    # Corruption is not absence and cannot trigger default fallback.
    record=restored/"record-1.altra-revision";record.write_bytes(record.read_bytes()+b"x")
    call("profiles-select",restored,"interactive",model,SHA,"defaults",ok=False)
    call("profiles-run",restored,"interactive",model,SHA,"defaults","--max-tokens","1","--ids","1",ok=False)
    assert records(reg)==records(backup)==original_records
print(json.dumps({"status":"passed","exact_model_sha":SHA,"actual_two_affinity_scopes":True,
                  "auto_select_unique_match":True,"identity_mismatch_and_ambiguity_refused":True,
                  "explicit_missing_defaults":True,"no_fallback_after_admission_refusal":True,
                  "bound_export_and_config_checked":True,"runtime_overrides_unsaved":True,
                  "actual_native_exact_generation":[9038,2501,263],"text_route_uses_same_binding":True,
                  "backup_restore_rollback_exact":True,"corrupt_registry_no_default":True}))
