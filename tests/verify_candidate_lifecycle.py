#!/usr/bin/env python3
"""Exact prebuilt unsigned portable candidate promotion, installed comparison, rollback."""
import argparse, hashlib, json, os, stat, subprocess, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath

ZERO="0"*64
EXPECTED=[263,931,29892,727,471,263,2217,7826]
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def h(b):return hashlib.sha256(b).hexdigest()
def write(p, b):
    p.write_bytes(b);p.chmod(0o600);return p

def call(exe,*args,ok=True):
    p=subprocess.run([str(exe),*map(str,args)],capture_output=True,timeout=90)
    assert p.returncode==(0 if ok else 2),(args[0],p.returncode,p.stderr[-1000:])
    if not ok:assert not p.stdout
    return p

def command(exe,*args):return json.loads(call(exe,*args).stdout)
def snapshot(d):return {p.relative_to(d).as_posix():sha(p) for p in d.rglob("*") if p.is_file()}

def unpack(archive, dest, expected, source, tiny):
    dest.mkdir(mode=0o700)
    seen=set();total=0
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            p=PurePosixPath(info.filename);mode=info.external_attr>>16
            assert not p.is_absolute() and len(p.parts)>=2 and ".." not in p.parts and "\\" not in info.filename
            assert stat.S_ISREG(mode) and info.filename not in seen and info.file_size<64*1024*1024
            total+=info.file_size;assert total<128*1024*1024
            seen.add(info.filename);target=dest.joinpath(*p.parts);target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(z.read(info));target.chmod(mode&0o777)
    stage,=dest.iterdir()
    meta=json.loads((stage/"BUILD-METADATA.json").read_text())
    declared={}
    for line in (stage/"SHA256SUMS").read_text().splitlines():
        digest,key=line.split("  ",1);assert key not in declared;declared[key]=digest
    assert {k:v for k,v in snapshot(stage).items() if k!="SHA256SUMS"}==declared
    assert meta["binary_sha256"]==expected and not meta["signed"] and not meta["publication"] and not meta["model_weights_bundled"]
    manifest=(stage/"SOURCE-SHA256SUMS").read_bytes()
    actual="".join(f"{sha(p)}  {p.relative_to(source).as_posix()}\n" for p in sorted([*source.joinpath("src").glob("*.blood"),source/"package.blood"])).encode()
    assert manifest==actual and h(manifest)==meta["source_manifest_sha256"]
    native=stage/"bin/altra";assert sha(native)==expected
    env={k:v for k,v in os.environ.items() if k not in ("PYTHONHOME","PYTHONPATH","ALTRA_HTTP_TOKEN")}
    p=subprocess.run([str(native),"run-ids",str(tiny),"8","1","9038","2501"],env=env,capture_output=True,timeout=120,check=True)
    assert list(map(int,p.stdout.splitlines()))==EXPECTED
    # Reproducible, redacted negative test receipt (actual no-output status).
    bad=subprocess.run([str(native),"run-ids",str(tiny),"0","1"],env=env,capture_output=True,timeout=30)
    assert bad.returncode==1 and not bad.stdout
    return {"archive_sha256":sha(archive),"binary_sha256":expected,"source_manifest_sha256":h(manifest),"tokens":EXPECTED,
            "negative_command":"run-ids model 0 1","negative_status":bad.returncode,"negative_stdout_bytes":len(bad.stdout),
            "negative_stderr_sha256":h(bad.stderr),"signed":False,"published":False}

def package(source,exe,out):
    subprocess.run([sys.executable,str(source/"scripts/package-portable.py"),str(exe),str(out)],check=True,capture_output=True,timeout=90)
    z,=out.glob("*.zip");assert (out/(z.name+".sha256")).read_text().split()==[sha(z),z.name]
    return z

def receipt(path,archive,log,record,base,passed=True):
    obj={"schema":1,"archive_sha256":sha(archive),"archive_bytes":archive.stat().st_size,"binary_sha256":record["binary_sha256"],
        "source_manifest_sha256":record["source_manifest_sha256"],"qualification_log_sha256":sha(log),"qualification_log_bytes":log.stat().st_size,
        "baseline_archive_sha256":base,"installed_comparison":"passed-owner-reviewed" if passed else "failed","signed":False,"published":False}
    return write(path,(json.dumps(obj,separators=(",",":"))+"\n").encode())

def verify(old_source,new_source,old_binary,new_binary,tiny):
    assert sha(tiny)==TINY and sha(old_binary)!=sha(new_binary)
    with tempfile.TemporaryDirectory(prefix="altra-candidate-") as work:
        d=Path(work).resolve()
        old=package(old_source,old_binary,d/"old-package");new=package(new_source,new_binary,d/"new-package")
        old_proof=unpack(old,d/"old-install",sha(old_binary),old_source,tiny)
        new_proof=unpack(new,d/"new-install",sha(new_binary),new_source,tiny)
        # Same prebuilt executable packaged twice with exact source provenance.
        same=package(new_source,new_binary,d/"repro-archive");assert sha(same)==sha(new)
        baseline=old_proof["archive_sha256"];target=new_proof["archive_sha256"]
        old_log=write(d/"old.log",(json.dumps(old_proof,sort_keys=True)+"\n").encode())
        new_log=write(d/"new.log",(json.dumps({"baseline":old_proof,"candidate":new_proof,"observed_equal":True},sort_keys=True)+"\n").encode())
        old_receipt=receipt(d/"old.receipt",old,old_log,old_proof,ZERO)
        new_receipt=receipt(d/"new.receipt",new,new_log,new_proof,baseline)
        old_r,new_r=sha(old_receipt),sha(new_receipt)
        # A real profile cache and model live OUTSIDE the candidate store;
        # do not ask candidate lifecycle to mutate them.
        reg=d/"model-cache";command(old_binary,"catalog-init",reg)
        command(old_binary,"catalog-add-reference",reg,"tiny",tiny,TINY)
        cache_before=snapshot(reg)
        originals={p:sha(p) for p in (old,new,old_receipt,new_receipt,old_log,new_log,tiny)}
        store=d/"store";assert command(new_binary,"candidate-init",store)["head_sha256"]==ZERO
        first=command(new_binary,"candidate-stage",store,ZERO,old,old_receipt,old_log,old_r)["head_sha256"]
        old_head=command(new_binary,"candidate-promote",store,first,old_r)["head_sha256"]
        assert command(new_binary,"candidate-status",store)["active_archive_sha256"]==baseline
        call(new_binary,"candidate-promote",store,first,new_r,ok=False)
        # exact invalid cases never change current head; no candidate log may
        # be inferred as a pass merely from a file existing.
        failed=receipt(d/"failed.receipt",new,new_log,new_proof,baseline,False)
        tampered=write(d/"tampered.zip",new.read_bytes()[:-1]+bytes([new.read_bytes()[-1]^1]))
        badlog=write(d/"bad.log",b"tampered")
        wrong=receipt(d/"wrong.receipt",new,new_log,new_proof,ZERO)
        for args in ((old_head,new,failed,new_log,sha(failed)),(old_head,tampered,new_receipt,new_log,new_r),
                     (old_head,new,new_receipt,badlog,new_r),(old_head,new,wrong,new_log,sha(wrong)),
                     (old_head,new,new_receipt,new_log,"0"*64),(first,new,new_receipt,new_log,new_r)):
            call(new_binary,"candidate-stage",store,*args,ok=False)
            assert command(new_binary,"candidate-status",store)["head_sha256"]==old_head
        # Two independent CLI processes stage, then promote without rebuilding
        # and execute the exact promoted blob in a new install directory.
        staged=command(new_binary,"candidate-stage",store,old_head,new,new_receipt,new_log,new_r)["head_sha256"]
        assert command(new_binary,"candidate-status",store)["active_archive_sha256"]==baseline
        call(new_binary,"candidate-promote",store,old_head,new_r,ok=False)
        # Corrupt a copy of stored bytes, confirm fail closed, restore exact
        # candidate bytes only as explicit disposable test repair.
        candidate_blob=store/"blobs"/target
        raw=candidate_blob.read_bytes();candidate_blob.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        call(new_binary,"candidate-promote",store,staged,new_r,ok=False)
        candidate_blob.write_bytes(raw)
        promoted=command(new_binary,"candidate-promote",store,staged,new_r)["head_sha256"]
        assert sha(candidate_blob)==target
        active=command(new_binary,"candidate-status",store);assert active["active_archive_sha256"]==target and active["head_sha256"]==promoted
        assert unpack(candidate_blob,d/"promoted-install",sha(new_binary),new_source,tiny)==new_proof
        rolled=command(new_binary,"candidate-rollback",store,promoted,old_r)["head_sha256"]
        assert command(new_binary,"candidate-status",store)["active_archive_sha256"]==baseline
        assert unpack(store/"blobs"/baseline,d/"rollback-install",sha(old_binary),old_source,tiny)==old_proof
        call(new_binary,"candidate-rollback",store,promoted,old_r,ok=False)
        assert command(new_binary,"candidate-status",store)["head_sha256"]==rolled
        assert snapshots_equal(cache_before,snapshot(reg)) and all(sha(p)==v for p,v in originals.items())
        return {"schema":1,"passed":True,"old":old_proof,"candidate":new_proof,"identical_archive_rebuild":False,
                "same_prebuilt_repack_identical":True,"promoted_exact_archive":True,"rollback_exact_installed_archive":True,
                "staged_head_did_not_change_active":True,"refusals":10,"model_and_cache_preserved":True,"signature":False,"published":False,
                "qualification_receipt_sha256":new_r,"qualification_log_sha256":sha(new_log),"head_sha256":rolled,
                "scope":"native local metadata/immutable archive lifecycle; separate independent installation and comparison; no public release or signature"}
def snapshots_equal(a,b):return a==b

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("old-source","new-source","old-binary","new-binary","tiny"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();print(json.dumps(verify(a.old_source.resolve(),a.new_source.resolve(),a.old_binary.resolve(),a.new_binary.resolve(),a.tiny.resolve()),indent=2))
