#!/usr/bin/env python3
"""Actual native CLI, disposable private registry and exact pinned model."""
import argparse, hashlib, json, os, shutil, subprocess, tempfile
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"

def verify(binary,model):
    binary=str(Path(binary).resolve(strict=True));model=str(Path(model).resolve(strict=True))
    assert hashlib.sha256(Path(model).read_bytes()).hexdigest()==SHA
    cpus=sorted(os.sched_getaffinity(0))
    assert len(cpus)>1,"Need two logical CPUs for stale affinity proof"
    def call(*args, exe=binary, cpu=cpus[0], ok=True):
        p=subprocess.run(["taskset","-c",str(cpu),exe,*map(str,args)],capture_output=True,timeout=90)
        if ok: assert p.returncode==0,(p.returncode,p.stderr[:1000])
        else: assert p.returncode!=0 and not p.stdout,(p.returncode,p.stdout[:1000])
        return p.stdout
    with tempfile.TemporaryDirectory(prefix="altra-approved-preset-") as d:
        root=Path(d);reg=root/"profile-reg";name="private_alias_not_in_export"
        cfg=root/"input.altra-profile";cfg.write_text("ALTRA_PROFILE_V1\nmode=scalar\ncontext=128\nthreads=1\nmax-tokens=3\n");cfg.chmod(0o600)
        call("profiles-init",reg)
        revision=json.loads(call("profiles-import",reg,name,cfg))["revision_sha256"]
        approved=call("profile-preset-approve",reg,name,revision,model,SHA)
        preset=root/"shareable.json";preset.write_bytes(approved);preset.chmod(0o600)
        digest=hashlib.sha256(approved).hexdigest();j=json.loads(approved)
        assert set(j)=={"schema","kind","toolchain","profile_revision_sha256","model_sha256","binary_sha256","observed_hardware_sha256","context","workers_requested","max_tokens","mode","auto_apply","quality_certified","backend"}
        assert j["model_sha256"]==SHA and j["profile_revision_sha256"]==revision and not j["auto_apply"] and not j["quality_certified"]
        assert j["binary_sha256"]==hashlib.sha256(Path(binary).read_bytes()).hexdigest()
        for private in (str(root),name,model,binary):assert private.encode() not in approved
        assert call("profile-preset-check",preset,digest,model)==approved
        normal=call("generate","--named-profile",reg,name,revision,"--model",model,"--sha256",SHA,"--ids","1")
        actual=call("profile-preset-run",preset,digest,model,"1")
        assert actual==normal==b"9038\n2501\n263\n"
        # Transfer exact artifact bytes to another filename, retain explicit digest.
        transferred=root/"copied.json";shutil.copyfile(preset,transferred)
        assert call("profile-preset-run",transferred,digest,model,"1")==actual
        # Changed settings cannot bypass approval by supplying a fresh hash.
        invalid=root/"malformed.json";invalid.write_bytes(approved.replace(b'"quality_certified":false',b'"quality_certified":true'))
        call("profile-preset-check",invalid,hashlib.sha256(invalid.read_bytes()).hexdigest(),model,ok=False)
        call("profile-preset-check",preset,"0"*64,model,ok=False)
        call("profile-preset-run",preset,digest,model,"--mode","fast","1",ok=False)
        call("profile-preset-run",preset,digest,model,"1",cpu=cpus[1],ok=False)
        wrong=root/"wrong-model";wrong.write_text("not a model")
        call("profile-preset-run",preset,digest,wrong,"1",ok=False)
        changed=root/"changed-binary";shutil.copyfile(binary,changed);changed.chmod(0o700)
        with changed.open("ab") as f:f.write(b"identity changed")
        call("profile-preset-run",preset,digest,model,"1",exe=str(changed),ok=False)
        # Stale CAS revision cannot authorize a new snapshot.
        call("profiles-edit",reg,name,revision,cfg)
        call("profile-preset-approve",reg,name,revision,model,SHA,ok=False)
        # Already-approved immutable transfer is not a live registry revocation service.
        assert call("profile-preset-check",preset,digest,model)==approved
        return {"schema":1,"model_sha256":SHA,"exact_output_ids":[9038,2501,263],
                "actual_transferred_snapshot":True,"approved_matches_named_profile":True,"refusals":7,
                "same_count_cpu_affinity_stale_refused":True,"different_executable_digest_refused":True,
                "changed_model_refused":True,"prior_revision_refused_on_new_approval":True,
                "private_profile_alias_and_paths_absent":True,"no_prompt_or_secret_fields":True,
                "integrity_not_signature":True,"quality_certified":False}
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("binary");ap.add_argument("model");args=ap.parse_args()
    print(json.dumps(verify(args.binary,args.model),indent=2,sort_keys=True))
