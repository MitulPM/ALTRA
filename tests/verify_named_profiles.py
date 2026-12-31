#!/usr/bin/env python3
"""Independent installed-process profile lifecycle and CAS evidence.

Disposable explicit local registry only. No real user profiles/credentials,
network access, model modification or automatic fallback.
"""
import argparse
import concurrent.futures
import hashlib
import json
import pathlib
import subprocess
import tempfile

ZERO="0"*64


def verify(binary, model):
    with tempfile.TemporaryDirectory(prefix="altra-profile-proof.") as tmp:
        base=pathlib.Path(tmp).resolve()
        reg=base/"registry"
        backup=base/"backup"
        restored=base/"restored"
        source=base/"input.altra-profile"
        source.write_text("ALTRA_PROFILE_V1\n# disposable comment marker, never persist\nmode=scalar\nthreads=1\nmax-tokens=2\ncontext=8\n")
        source.chmod(0o600)

        def raw(*args,ok=True):
            p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=60)
            assert (p.returncode==0)==ok,(args[0],p.returncode,p.stdout[:500],p.stderr[:500])
            return p.stdout
        def run(*args):
            return json.loads(raw(*args))
        def files(d):
            return {p.name:p.read_bytes() for p in d.glob("record-*.altra-revision")}
        def chain(d):
            expected=ZERO
            prev={}
            for i,p in enumerate(sorted(d.glob("record-*.altra-revision"),key=lambda q:int(q.name.split("-")[1].split(".")[0])),1):
                b=p.read_bytes(); obj=json.loads(b)
                assert obj["sequence"]==i
                assert obj["global_parent_sha256"]==expected
                rev,ph=prev.get(obj["name"],(0,ZERO))
                assert obj["revision"]==rev+1 and obj["previous_revision_sha256"]==ph
                expected=hashlib.sha256(b).hexdigest()
                prev[obj["name"]]=obj["revision"],expected
                assert p.stat().st_mode&0o077==0
                assert b"disposable comment marker" not in b
            return expected, prev

        run("profiles-init",reg)
        assert reg.stat().st_mode&0o077==0
        raw("profiles-init",reg,ok=False)
        assert run("profiles-list",reg)==[]
        a=run("profiles-create",reg,"tiny_exact","exact")
        assert a["revision"]==1 and a["durable"] and a["temporary_clean"]
        rev=a["revision_sha256"]
        raw("profiles-create",reg,"tiny_exact","fast",ok=False)
        raw("profiles-create",reg,"../bad","exact",ok=False)
        assert run("profiles-show",reg,"tiny_exact")["revision_sha256"]==rev
        if model is not None:
            defaults=run("profiles-effective",reg,"tiny_exact",rev,
                         "--model",model,"--max-tokens","2","--ids","1")
            assert defaults["context"]==3 and defaults["source"]["context"]=="ordinary-default"
        unsafe=base/"invalid.altra-profile"
        unsafe.write_text("ALTRA_PROFILE_V1\ncredential=synthetic-test-not-a-secret\n")
        unsafe.chmod(0o600)
        raw("profiles-import",reg,"invalid",unsafe,ok=False)
        raw("profiles-edit",reg,"tiny_exact",rev,unsafe,ok=False)
        b=run("profiles-edit",reg,"tiny_exact",rev,source)
        latest=b["revision_sha256"]
        assert b["revision"]==2
        raw("profiles-edit",reg,"tiny_exact",rev,source,ok=False)
        assert len(run("profiles-history",reg,"tiny_exact"))==2
        assert run("profiles-show",reg,"tiny_exact","1")["revision_sha256"]==rev
        if model is not None:
            with model.open("rb") as f:
                assert hashlib.file_digest(f,"sha256").hexdigest()=="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
            opt=["--model",model,"--max-tokens","1","--ids","1"]
            cfg=run("profiles-effective",reg,"tiny_exact",latest,*opt)
            assert cfg["max_tokens"]==1 and cfg["context"]==8 and cfg["threads_requested"]==1
            assert cfg["source"]=={"context":"named-profile","threads":"named-profile","max_tokens":"explicit-cli","mode":"named-profile","k_precision":"ordinary-default","v_precision":"ordinary-default","rope":"ordinary-default"}
            assert str(model) not in json.dumps(cfg) and "prompt" not in cfg
            assert raw("generate","--named-profile",reg,"tiny_exact",latest,*opt)==b"9038\n"
            raw("generate","--named-profile",reg,"tiny_exact",rev,*opt,ok=False)
        clone=run("profiles-clone",reg,"tiny_exact",latest,"clone")
        assert clone["revision"]==1
        raw("profiles-clone",reg,"tiny_exact",latest,"clone",ok=False)
        imported=run("profiles-import",reg,"imported",source)
        exported=base/"export.altra-profile"
        run("profiles-export",reg,"clone",clone["revision_sha256"],exported)
        config=exported.read_bytes()
        assert b"disposable comment marker" not in config and b"max-tokens=2\n" in config
        raw("profiles-export",reg,"clone",clone["revision_sha256"],exported,ok=False)
        raw("profiles-export",reg,"clone",clone["revision_sha256"],reg/"bad.altra-profile",ok=False)
        assert exported.read_bytes()==config
        removed=run("profiles-remove",reg,"tiny_exact",latest)
        assert removed["revision"]==3 and removed["status"]=="removed"
        raw("profiles-export",reg,"tiny_exact",removed["revision_sha256"],base/"removed.altra-profile",ok=False)
        raw("profiles-create",reg,"tiny_exact","exact",ok=False)
        raw("profiles-rollback",reg,"tiny_exact",latest,"1",ok=False)
        rolled=run("profiles-rollback",reg,"tiny_exact",removed["revision_sha256"],"1")
        assert rolled["revision"]==4 and rolled["status"]=="active"
        old=run("profiles-history",reg,"tiny_exact")
        assert [r["record"]["revision"] for r in old]==[1,2,3,4]
        assert old[0]["record"]["profile"]==old[3]["record"]["profile"]
        raw("profiles-rollback",reg,"tiny_exact",rolled["revision_sha256"],"3",ok=False)

        # Two distinct writers race the same expected revision. Exactly one
        # can publish the next global sequence, regardless of scheduling.
        prev=rolled["revision_sha256"]
        def contender(_):
            return subprocess.run([str(binary),"profiles-edit",str(reg),"tiny_exact",prev,str(source)],capture_output=True,timeout=60)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            raced=list(pool.map(contender,range(2)))
        assert sorted(p.returncode for p in raced)==[0,2]
        assert len(run("profiles-history",reg,"tiny_exact"))==5
        before=files(reg); h,heads=chain(reg)
        assert len(before)==7 and len(heads)==3
        assert {r["record"]["name"] for r in run("profiles-list",reg)}=={"tiny_exact","clone","imported"}

        raw("profiles-backup",reg,reg/"bad",ok=False)
        run("profiles-backup",reg,backup)
        assert files(backup)==before and chain(backup)[0]==h
        raw("profiles-backup",reg,backup,ok=False)
        # A registry that was never sealed as a backup cannot be restored.
        raw("profiles-restore",reg,base/"not-backup",ok=False)
        raw("profiles-edit",backup,"tiny_exact",heads["tiny_exact"][1],source,ok=False)
        run("profiles-restore",backup,restored)
        assert files(restored)==before and chain(restored)[0]==h
        # Complete restoration is writable without modifying backup/original.
        post_restore=run("profiles-edit",restored,"tiny_exact",heads["tiny_exact"][1],source)
        assert post_restore["revision"]==6 and len(files(restored))==8
        # A disposable damaged completion seal cannot authorize restoration.
        damaged=base/"damaged-backup"
        run("profiles-backup",reg,damaged)
        seal=damaged/"staging"/"BACKUP-COMPLETE"
        seal.write_bytes(seal.read_bytes()+b"x")
        raw("profiles-restore",damaged,base/"bad-restore",ok=False)
        raw("profiles-restore",backup,restored,ok=False)
        assert files(reg)==before
        # Old legacy single-file commands still work and remain no-overwrite.
        legacy=base/"legacy.altra-profile"
        legacy_clone=base/"legacy-clone.altra-profile"
        run("config-save","exact",legacy)
        assert raw("config-show",legacy)==b"ALTRA_PROFILE_V1\nmode=scalar\nthreads=1\n"
        run("config-clone",legacy,legacy_clone)
        assert legacy.read_bytes()==legacy_clone.read_bytes()
        raw("config-save","fast",legacy,ok=False)
        # Tampering a copied record must not silently fall back to earlier
        # revisions. Original/backup are not changed.
        corrupt=restored/"record-2.altra-revision"
        corrupt.write_bytes(corrupt.read_bytes()+b" ")
        raw("profiles-list",restored,ok=False)
        assert files(reg)==before and files(backup)==before
        # Symlink alias cannot masquerade as a private registry.
        alias=base/"alias"
        alias.symlink_to(reg,target_is_directory=True)
        raw("profiles-list",alias,ok=False)
        return {"schema":1,"passed":True,"profiles":3,"immutable_records":len(before),
                "global_head_sha256":h,"actual_generation":model is not None,
                "stale_writes_refused":True,"concurrent_writers_successes":1,
                "tombstone_rollback_history_preserved":True,"sealed_backup_restore":True,
                "legacy_config_compatibility":True,"tamper_and_symlink_refused":True}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--binary",required=True,type=pathlib.Path)
    p.add_argument("--tiny",type=pathlib.Path)
    a=p.parse_args()
    print(json.dumps(verify(a.binary.resolve(),a.tiny.resolve() if a.tiny else None),indent=2))
