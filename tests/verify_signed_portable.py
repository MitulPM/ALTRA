#!/usr/bin/env python3
"""Independently generated disposable Ed25519 key, native exact verification,
two real installed candidates, native CAS rollback, exact owner-only uninstall."""
import argparse, hashlib, importlib.util, json, os, pathlib, subprocess, sys, tempfile
from pathlib import Path
from verify_candidate_lifecycle import package,unpack,receipt,snapshot,write,sha,ZERO,TINY,EXPECTED

def call(args,ok=True,timeout=120):
    r=subprocess.run([str(x) for x in args],capture_output=True,timeout=timeout)
    assert r.returncode==(0 if ok else 2),(args[0],args[1],r.returncode,r.stderr[-1000:])
    if not ok:assert not r.stdout
    return json.loads(r.stdout) if ok else None
def digest(raw):return hashlib.sha256(raw).hexdigest()
def run_native(binary,*args):return call([binary,*args])
def installed(path,tiny,expected_sha):
    exe=path/"bin/altra";assert sha(exe)==expected_sha
    r=subprocess.run([exe,"run-ids",tiny,"8","1","9038","2501"],capture_output=True,check=True,timeout=90)
    assert [int(x) for x in r.stdout.splitlines()]==EXPECTED
    return EXPECTED
def main():
    p=argparse.ArgumentParser()
    for k in ("old-source","new-source","old-binary","new-binary","tiny"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();old=a.old_binary.resolve();new=a.new_binary.resolve();tiny=a.tiny.resolve()
    osrc=a.old_source.resolve();nsrc=a.new_source.resolve()
    assert sha(tiny)==TINY and sha(old)!=sha(new)
    script=nsrc/"scripts/signed-portable.py"
    with tempfile.TemporaryDirectory(prefix="altra-local-signing-") as td:
        root=Path(td).resolve();os.chmod(root,0o700)
        key=root/"disposable.pem";wrong=root/"wrong-disposable.pem"
        # Independent cryptographic provider, generated only inside the
        # disposable owner-private directory, never an official identity.
        for path in (key,wrong):
            subprocess.run(["openssl","genpkey","-algorithm","Ed25519","-out",path],capture_output=True,check=True,timeout=15);path.chmod(0o600)
        def public(path):
            raw=subprocess.check_output(["openssl","pkey","-in",path,"-pubout","-outform","DER"],timeout=15)
            assert raw.startswith(bytes.fromhex("302a300506032b6570032100")) and len(raw)==44
            return raw[12:].hex()
        pub=public(key);wrongpub=public(wrong);assert pub!=wrongpub
        cache=root/"model-cache";run_native(new,"catalog-init",cache);run_native(new,"catalog-add-reference",cache,"tiny",tiny,TINY)
        cached=snapshot(cache);original=sha(tiny)
        store=root/"store";head=run_native(new,"candidate-init",store)["head_sha256"]
        assert head==ZERO
        lanes=[]
        for label,src,binary,base in (("old",osrc,old,ZERO),("new",nsrc,new,None)):
            if base is None:base=lanes[0]["archive_sha256"]
            archive=package(src,binary,root/(label+"-archive"))
            proof=unpack(archive,root/(label+"-unsigned-qualification"),sha(binary),src,tiny)
            log=write(root/(label+"-qualification.log"),(json.dumps(proof,sort_keys=True)+"\n").encode())
            reviewed=receipt(root/(label+"-reviewed.json"),archive,log,proof,base)
            env=root/(label+"-envelope")
            sign=[sys.executable,script,"sign","--archive",archive,"--envelope",env,"--source",src,"--private-key",key,"--receipt",reviewed,"--log",log]
            signed=call(sign);assert signed["public_key_hex"]==pub and not signed["release_authority"] and not signed["published"]
            call(sign,ok=False)
            common=["--archive",archive,"--envelope",env,"--native",new,"--public-key",pub]
            def action(cmd,*extra,ok=True,opts=common):return call([sys.executable,script,cmd,*opts,*extra],ok=ok)
            verified=action("verify");assert verified["detached_signature_verified"] and verified["archive_sha256"]==sha(archive)
            # Independently verify same detached raw signature via OpenSSL.
            subprocess.run(["openssl","pkeyutl","-verify","-rawin","-inkey",key,"-in",env/"MANIFEST.json","-sigfile",env/"SIGNATURE.ed25519"],check=True,capture_output=True,timeout=15)
            wrongopts=common[:];wrongopts[-1]=wrongpub
            action("verify",ok=False,opts=wrongopts)
            for name in ("SIGNATURE.ed25519","MANIFEST.json","SBOM.cdx.json","DEPENDENCIES.json","QUALIFICATION-LOG.json","QUALIFICATION-RECEIPT.json"):
                file=env/name;raw=file.read_bytes();file.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
                action("verify",ok=False);file.write_bytes(raw)
            tampered=root/(label+"-tampered.zip");raw=archive.read_bytes();tampered.write_bytes(raw[:-1]+bytes([raw[-1]^1]));badopts=common[:];badopts[1]=tampered
            action("verify",ok=False,opts=badopts);tampered.unlink()
            staged=action("stage","--store",store,"--head",head)["native_candidate_journal"]
            head=staged["head_sha256"]
            promoted=action("promote","--store",store,"--head",head)["native_candidate_journal"];head=promoted["head_sha256"]
            assert run_native(new,"candidate-status",store)["active_archive_sha256"]==sha(archive)
            dest=root/(label+"-signed-install")
            action("install","--destination",dest);assert installed(dest,tiny,sha(binary))==EXPECTED
            action("install","--destination",dest,ok=False)
            # Uninstall is owner-explicit and refuses any extra installed
            # data before removing even one byte. No implicit cache delete.
            original_install=snapshot(dest)
            action("uninstall","--destination",dest,ok=False)
            extra=dest/"user-model-cache";extra.write_bytes(b"retain");extra.chmod(0o600)
            before=snapshot(dest)
            action("uninstall","--destination",dest,"--confirm-preserve-model-cache",ok=False);assert snapshot(dest)==before
            extra.unlink();assert snapshot(dest)==original_install
            result=action("uninstall","--destination",dest,"--confirm-preserve-model-cache");assert result["model_cache_preserved"] and not dest.exists()
            lanes.append({"archive_sha256":sha(archive),"binary_sha256":sha(binary),"manifest_sha256":verified["manifest_sha256"],"source_manifest_sha256":proof["source_manifest_sha256"],"envelope":env,"archive":archive,"signature_verify":True,"installed_exact_ids":EXPECTED})
        # Downgrade via actual native compare-and-swap rollback using the old
        # independently verified signature and exact retained archive blob.
        oldlane=lanes[0];opts=["--archive",oldlane["archive"],"--envelope",oldlane["envelope"],"--native",new,"--public-key",pub]
        rolled=call([sys.executable,script,"rollback",*opts,"--store",store,"--head",head])["native_candidate_journal"]
        assert run_native(new,"candidate-status",store)["active_archive_sha256"]==oldlane["archive_sha256"]
        out=root/"rollback-signed-install"
        call([sys.executable,script,"install",*opts,"--destination",out]);assert installed(out,tiny,sha(old))==EXPECTED
        call([sys.executable,script,"uninstall",*opts,"--destination",out,"--confirm-preserve-model-cache"]);assert not out.exists()
        assert snapshot(cache)==cached and sha(tiny)==original
        for lane in lanes:del lane["envelope"];del lane["archive"]
        result={"schema":1,"status":"passed","native_verifier_binary_sha256":sha(new),"model_sha256":original,"lanes":lanes,
          "disposable_public_key_sha256":digest(bytes.fromhex(pub)),"independent_openssl_signature_verified":True,
          "native_ed25519_signature_verified":True,"wrong_key_and_changed_archive_manifest_signature_sbom_dependencies_receipt_log_refused":True,
          "owner_explicit_exact_uninstall":True,"extra_install_data_refused_before_deletion":True,"no_overwrite":True,"exact_native_rollback":True,
          "rollback_head_sha256":rolled["head_sha256"],"model_cache_preserved":True,"complete_os_transitive_sbom":False,
          "compiler_rebuild_reproducible":False,"official_signing_identity":False,"published":False}
    assert not root.exists()
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
