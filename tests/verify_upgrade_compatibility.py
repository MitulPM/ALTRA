#!/usr/bin/env python3
"""Offline installed-candidate upgrade/rollback witness for local v1 formats."""
import argparse,hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile,zipfile
from pathlib import Path,PurePosixPath

TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
DENSE="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
EXPECTED=b"263\n931\n29892\n727\n471\n263\n2217\n7826\n"

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def h(data):return hashlib.sha256(data).hexdigest()
def call(binary,*args,good=True):
    p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=240)
    assert (p.returncode==0)==good,(args[0],p.returncode,p.stderr[-800:])
    return p
def obj(binary,*args):return json.loads(call(binary,*args).stdout)
def snapshots(path):
    return {p.relative_to(path).as_posix():sha(p) for p in path.rglob("*") if p.is_file()}
def mkdir(path):
    path.mkdir(mode=0o700);return path

def install(source,binary,expected,work):
    assert sha(binary)==expected and re.fullmatch("[0-9a-f]{64}",expected)
    out=work/"archive"
    subprocess.run([sys.executable,str(source/"scripts/package-portable.py"),str(binary),str(out)],capture_output=True,check=True,timeout=60)
    archive,=out.glob("*.zip")
    archive_sha=sha(archive)
    assert (out/(archive.name+".sha256")).read_text().split()==[archive_sha,archive.name]
    unpack=mkdir(work/"install")
    with zipfile.ZipFile(archive) as z:
        seen=set(); total=0
        for info in z.infolist():
            q=PurePosixPath(info.filename);mode=info.external_attr>>16
            assert not q.is_absolute() and len(q.parts)>=2 and ".." not in q.parts and "\\" not in info.filename
            assert info.filename not in seen and stat.S_ISREG(mode) and info.file_size<64*1024*1024
            total+=info.file_size
            assert total<128*1024*1024
            seen.add(info.filename);dest=unpack.joinpath(*q.parts)
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(z.read(info));dest.chmod(mode&0o777)
    stage,=unpack.iterdir()
    actual=snapshots(stage)
    declared={}
    for line in (stage/"SHA256SUMS").read_text().splitlines():
        digest,rel=line.split("  ",1)
        assert rel not in declared and re.fullmatch("[0-9a-f]{64}",digest)
        declared[rel]=digest
    assert {k:v for k,v in actual.items() if k!="SHA256SUMS"}==declared
    meta=json.loads((stage/"BUILD-METADATA.json").read_text())
    assert meta["binary_sha256"]==expected and not meta["signed"] and not meta["publication"]
    assert not meta["model_weights_bundled"]
    manifest=(stage/"SOURCE-SHA256SUMS").read_bytes()
    assert h(manifest)==meta["source_manifest_sha256"]
    want="".join(f"{sha(p)}  {p.relative_to(source).as_posix()}\n" for p in sorted([*source.joinpath("src").glob("*.blood"),source/"package.blood"])).encode()
    assert manifest==want
    exe,=(stage/"bin").iterdir();assert sha(exe)==expected
    return exe,{"archive_sha256":archive_sha,"binary_sha256":expected,"source_manifest_sha256":h(manifest),"published":False,"signed":False}
def verify(old_source,new_source,old_binary,new_binary,old_sha,new_sha,tiny,dense):
    assert old_sha!=new_sha and sha(tiny)==TINY and sha(dense)==DENSE
    with tempfile.TemporaryDirectory(prefix="altra-upgrade-proof-") as tmp:
        root=Path(tmp).resolve()
        old,old_receipt=install(old_source,old_binary,old_sha,mkdir(root/"old"))
        new,new_receipt=install(new_source,new_binary,new_sha,mkdir(root/"new"))
        for exe in (old,new):
            assert call(exe,"run-ids",tiny,8,1,9038,2501).stdout==EXPECTED
        # Old reference catalog is preserved, read by both generations, then
        # candidate verifies and generates via alias without editing receipt.
        catalog=root/"legacy-catalog"
        obj(old,"catalog-init",catalog)
        obj(old,"catalog-add-reference",catalog,"tiny",tiny,TINY)
        c_before=snapshots(catalog)
        assert obj(new,"catalog-show",catalog,"tiny")==obj(old,"catalog-show",catalog,"tiny")
        args=("catalog-generate",catalog,"tiny","--max-tokens","2","--ids","1")
        assert call(new,*args).stdout==call(old,*args).stdout==b"9038\n2501\n"
        assert snapshots(catalog)==c_before
        # Explicit reference -> managed migration uses the old receipt's
        # independently checked digest; never reinterpret or rewrite old store.
        ref=obj(old,"catalog-show",catalog,"tiny")
        assert ref["receipt"]["sha256"]==TINY
        managed=root/"managed"
        obj(new,"catalog-managed-init",managed)
        migrated=obj(new,"catalog-import",managed,"tiny","new",tiny,TINY)
        managed_revision=migrated["record"]["revision_sha256"]
        exported=root/"managed-export.gguf"
        obj(new,"catalog-export",managed,"tiny",managed_revision,exported)
        assert sha(exported)==TINY and sha(tiny)==TINY
        assert call(old,"run-ids",exported,8,1,9038,2501).stdout==EXPECTED
        assert snapshots(catalog)==c_before
        # Old GGUF split export -> new independently verified split merge ->
        # old executable + candidate both accept the exact retained model.
        split=root/"split"
        obj(old,"split-gguf",tiny,split,15)
        shards=sorted(split.glob("*.gguf"));assert len(shards)>1
        split_before=snapshots(split)
        v=obj(new,"verify-split",shards[0]);assert isinstance(v,dict)
        merged=root/"merged.gguf";obj(new,"merge-gguf",shards[0],merged)
        for exe in (old,new):
            assert call(exe,"run-ids",merged,8,1,9038,2501).stdout==EXPECTED
        assert snapshots(split)==split_before
        # Old plaintext profile, named registry history and sealed export.
        reg=root/"old-registry";obj(old,"profiles-init",reg)
        r=obj(old,"profiles-create",reg,"exact","exact")
        profile=root/"old.altra-profile"
        obj(old,"profiles-export",reg,"exact",r["revision_sha256"],profile)
        before=snapshots(reg);profile_sha=sha(profile)
        assert obj(new,"profiles-show",reg,"exact")==obj(old,"profiles-show",reg,"exact")
        assert call(new,"config-show",profile).stdout==call(old,"config-show",profile).stdout
        assert call(new,"generate","--config",profile,"--model",tiny,"--max-tokens","2","--ids","1").stdout==b"9038\n2501\n"
        backup=root/"sealed";obj(old,"profiles-backup",reg,backup)
        backup_before=snapshots(backup)
        upgraded=root/"upgraded";rollback=root/"rollback"
        obj(new,"profiles-restore",backup,upgraded)
        obj(old,"profiles-restore",backup,rollback)
        for exe,d in ((new,upgraded),(old,rollback)):
            assert call(exe,"generate","--named-profile",d,"exact",r["revision_sha256"],"--model",tiny,"--max-tokens","2","--ids","1").stdout==b"9038\n2501\n"
        # Mutate only candidate copy; preserve sealed backup and old rollback.
        obj(new,"profiles-create",upgraded,"candidate-only","exact")
        imported=obj(new,"profiles-import",upgraded,"old-export",profile)
        assert call(new,"generate","--named-profile",upgraded,"old-export",imported["revision_sha256"],"--model",tiny,"--max-tokens","2","--ids","1").stdout==b"9038\n2501\n"
        assert len(obj(old,"profiles-list",rollback))==1
        assert snapshots(reg)==before and snapshots(backup)==backup_before and sha(profile)==profile_sha
        # Explicit refusal for unknown future format, no silent conversion.
        bad=root/"future.altra-profile";bad.write_bytes(profile.read_bytes().replace(b"ALTRA_PROFILE_V1",b"ALTRA_PROFILE_V2"));bad.chmod(0o600)
        bad_digest=sha(bad)
        assert not call(new,"config-show",bad,good=False).stdout
        assert sha(bad)==bad_digest
        # Real dense native checkpoint written by old code, restored by new
        # and independently by the old rollback executable using copies.
        checkpoint=mkdir(root/"old-checkpoint")
        save=call(old,"lfm-checkpoint-save",dense,checkpoint,8,124894,35808)
        assert b"revision=1" in save.stderr
        checkpoint_before=snapshots(checkpoint)
        candidate_cp=root/"candidate-checkpoint";rollback_cp=root/"rollback-checkpoint"
        shutil.copytree(checkpoint,candidate_cp);shutil.copytree(checkpoint,rollback_cp)
        candidate=call(new,"lfm-checkpoint-resume",dense,candidate_cp,1,2,124894,35808)
        rollback_result=call(old,"lfm-checkpoint-resume",dense,rollback_cp,1,2,124894,35808)
        assert candidate.stdout==rollback_result.stdout and len(candidate.stdout.splitlines())==2
        assert b"reused=2; computed=0" in candidate.stderr and b"reused=2; computed=0" in rollback_result.stderr
        assert snapshots(checkpoint)==checkpoint_before
        future=root/"future-checkpoint";shutil.copytree(checkpoint,future)
        file=future/"context-1.altra";raw=bytearray(file.read_bytes());raw[7]=ord("2")
        raw[-32:]=hashlib.sha256(raw[:-32]).digest();file.write_bytes(raw)
        future_before=snapshots(future)
        assert not call(new,"lfm-checkpoint-resume",dense,future,1,1,124894,35808,good=False).stdout
        assert snapshots(future)==future_before
        assert sha(tiny)==TINY and sha(dense)==DENSE
        return {"schema":1,"old":old_receipt,"candidate":new_receipt,"old_cli_and_reference_models_pass":True,
            "old_split_export_new_merge_old_new_execution_pass":True,"reference_catalog_explicit_managed_migration":True,"old_profile_explicit_import":True,"old_profile_export_and_old_registry_read":True,
            "sealed_backup_candidate_restore_and_old_rollback":True,"future_profile_and_checkpoint_refused":True,
            "old_dense_checkpoint_both_resume_tokens":list(map(int,candidate.stdout.splitlines())),
            "old_checkpoint_original_untouched":True,"model_digests":[TINY,DENSE],
            "scope":"Linux x64 unsigned local installed development binaries, old exports and state; no release or incompatible-state conversion"}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("old-source","new-source","old-binary","new-binary","tiny","dense"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--old-sha",required=True);p.add_argument("--new-sha",required=True)
    a=p.parse_args();print(json.dumps(verify(a.old_source.resolve(),a.new_source.resolve(),a.old_binary.resolve(),a.new_binary.resolve(),a.old_sha,a.new_sha,a.tiny.resolve(),a.dense.resolve()),indent=2))
