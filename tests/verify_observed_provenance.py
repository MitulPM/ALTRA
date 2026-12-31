#!/usr/bin/env python3
"""Actual already-observed local build -> signed exact candidate, no rebuild."""
import argparse, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path
from verify_candidate_lifecycle import package,unpack,receipt,snapshot,write,sha,ZERO,TINY,EXPECTED
def call(args,ok=True):
    r=subprocess.run([str(x) for x in args],capture_output=True,timeout=120)
    assert r.returncode==(0 if ok else 2),(args[0],r.returncode,r.stderr[-1000:])
    if not ok:assert not r.stdout;return None
    return json.loads(r.stdout)
def canonical(obj):return (json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
def main():
    p=argparse.ArgumentParser()
    for k in ("source","binary","provenance","build-log","tiny"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();source=a.source.resolve();binary=a.binary.resolve();tiny=a.tiny.resolve();prov=a.provenance.resolve();buildlog=a.build_log.resolve()
    actual=json.loads(prov.read_bytes());assert actual["build_invocation_observed"] and actual["exit_status"]==0 and actual["binary"]["sha256"]==sha(binary)
    assert actual["build_log"]["sha256"]==sha(buildlog) and sha(tiny)==TINY and not actual["compiler_rebuild_reproducible"]
    script=source/"scripts/signed-portable.py"
    with tempfile.TemporaryDirectory(prefix="altra-observed-signed-") as d:
        root=Path(d).resolve();os.chmod(root,0o700);key=root/"disposable.pem"
        subprocess.run(["openssl","genpkey","-algorithm","Ed25519","-out",key],check=True,capture_output=True,timeout=15);key.chmod(0o600)
        public=subprocess.check_output(["openssl","pkey","-in",key,"-pubout","-outform","DER"],timeout=15)
        assert public.startswith(bytes.fromhex("302a300506032b6570032100")) and len(public)==44;pub=public[12:].hex()
        archive=package(source,binary,root/"archive")
        qualified=unpack(archive,root/"qualification-install",sha(binary),source,tiny)
        log=write(root/"qualification.log",canonical(qualified));reviewed=receipt(root/"qualification.receipt",archive,log,qualified,ZERO)
        cache=root/"model-cache";call([binary,"catalog-init",cache]);call([binary,"catalog-add-reference",cache,"tiny",tiny,TINY]);before=snapshot(cache)
        envelope=root/"observed-envelope"
        base=[sys.executable,script,"sign","--archive",archive,"--source",source,"--private-key",key,"--receipt",reviewed,"--log",log]
        signed=call([*base,"--envelope",envelope,"--build-provenance",prov,"--build-log",buildlog]);assert signed["observed_build_provenance"] and signed["public_key_hex"]==pub
        manifest=json.loads((envelope/"MANIFEST.json").read_bytes());assert manifest["schema"]==2 and manifest["build_provenance_sha256"]==sha(prov) and manifest["build_log_sha256"]==sha(buildlog)
        assert manifest["observed_source_to_binary_build"] and not manifest["independent_attestation"] and not manifest["source_to_binary_rebuild_verified"]
        subprocess.run(["openssl","pkeyutl","-verify","-rawin","-inkey",key,"-in",envelope/"MANIFEST.json","-sigfile",envelope/"SIGNATURE.ed25519"],check=True,capture_output=True,timeout=15)
        common=["--archive",archive,"--envelope",envelope,"--native",binary,"--public-key",pub]
        def action(cmd,*more,ok=True):return call([sys.executable,script,cmd,*common,*more],ok=ok)
        observed=action("verify");assert observed["observed_build_provenance_sha256"]==sha(prov) and observed["observed_build_log_sha256"]==sha(buildlog)
        for name in ("BUILD-PROVENANCE.json","BUILD-LOG.txt"):
            f=envelope/name;raw=f.read_bytes();f.write_bytes(raw[:-1]+bytes([raw[-1]^1]));action("verify",ok=False);f.write_bytes(raw)
            hidden=root/("missing-"+name);f.rename(hidden);action("verify",ok=False);hidden.rename(f)
        # A preflight-only or mismatched receipt is not evidence of a build.
        fake=dict(actual);fake["build_invocation_observed"]=False;bad=write(root/"preflight-only.json",canonical(fake))
        call([*base,"--envelope",root/"bad-envelope","--build-provenance",bad,"--build-log",buildlog],ok=False)
        fake=dict(actual);fake["binary"]={**actual["binary"],"sha256":"0"*64};bad=write(root/"wrong-binary.json",canonical(fake))
        call([*base,"--envelope",root/"bad-envelope2","--build-provenance",bad,"--build-log",buildlog],ok=False)
        call([*base,"--envelope",root/"missing-pair","--build-provenance",prov],ok=False)
        assert not any((root/x).exists() for x in ("bad-envelope","bad-envelope2","missing-pair"))
        store=root/"candidate-store";head=call([binary,"candidate-init",store])["head_sha256"]
        staged=action("stage","--store",store,"--head",head)["native_candidate_journal"]
        promoted=action("promote","--store",store,"--head",staged["head_sha256"])["native_candidate_journal"]
        assert promoted["archive_sha256"]==sha(archive)
        dest=root/"observed-install";action("install","--destination",dest)
        installed=dest/"bin/altra";assert sha(installed)==sha(binary)
        r=subprocess.run([installed,"run-ids",tiny,"8","1","9038","2501"],capture_output=True,check=True,timeout=90)
        assert [int(x) for x in r.stdout.splitlines()]==EXPECTED
        installed_receipt=json.loads((dest/"SIGNED-INSTALL.json").read_bytes())
        assert installed_receipt["schema"]==2 and installed_receipt["observed_build_provenance_sha256"]==sha(prov)
        action("uninstall","--destination",dest,"--confirm-preserve-model-cache");assert not dest.exists()
        assert snapshot(cache)==before and sha(tiny)==TINY
        result={"schema":1,"status":"passed","native_binary_sha256":sha(binary),"actual_observed_provenance_sha256":sha(prov),
            "actual_build_log_sha256":sha(buildlog),"official_toolchain_archive_sha256":actual["official_blood_archive"]["sha256"],
            "official_installed_toolchain_member_count":actual["official_blood_member_count"],"source_manifest_sha256":actual["source"]["source_manifest_sha256"],
            "dependency_lock_sha256":actual["source"]["dependency_lock_sha256"],"archive_sha256":sha(archive),"signed_manifest_sha256":sha(envelope/"MANIFEST.json"),
            "native_ed25519_verified":True,"independent_openssl_verified":True,"tampered_or_missing_build_evidence_refused":True,
            "preflight_only_and_wrong_binary_refused_before_signing":True,"actual_installed_ids":EXPECTED,"native_candidate_promotion":True,
            "owner_explicit_uninstall":True,"model_cache_preserved":True,"compiler_rebuild_reproducible":False,"independent_attestation":False,
            "official_signing_identity":False,"published":False}
    assert not root.exists()
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
