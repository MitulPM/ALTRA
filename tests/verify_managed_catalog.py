#!/usr/bin/env python3
"""Actual pinned TinyStories import, shared aliases, export, rollback and refusal."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
p=argparse.ArgumentParser()
p.add_argument("binary",type=Path);p.add_argument("model",type=Path)
a=p.parse_args()
binary=str(a.binary.resolve())
orig=a.model.resolve()
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(*args,code=0):
    r=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=90)
    assert r.returncode==code,(args,r.returncode,r.stderr)
    return r.stdout
def j(*args):return json.loads(run(*args))
def rec(*args):return j(*args)["record"]["revision_sha256"]
assert sha(orig)==SHA
with tempfile.TemporaryDirectory(prefix="altra-managed-") as td:
    root=Path(td)
    source=root/"source.gguf";shutil.copyfile(orig,source)
    sibling=root/"untouched.gguf";shutil.copyfile(orig,sibling)
    legacy=root/"legacy"
    assert j("catalog-init",legacy)["created_private_catalog"]
    assert j("catalog-add-reference",legacy,"reference",source,SHA)["added"]
    assert j("catalog-list",legacy)["status"]=="stored-references-only"
    assert j("catalog-show",legacy,"reference")["verified_now"]
    assert run("catalog-generate",legacy,"reference","--max-tokens","3","--ids","1","9038","2501")==b"263\n931\n29892\n"
    dir=root/"catalog"
    assert j("catalog-managed-init",dir)["created_private_managed_catalog"]
    assert not run("catalog-managed-init",dir,code=2)
    assert not run("catalog-import",dir,"one","new",source,"0"*64,code=2)
    alice=rec("catalog-import",dir,"one","new",source,SHA)
    assert source.is_file() and sha(source)==SHA
    blob=dir/"blobs"/(SHA+".model")
    assert sha(blob)==SHA and blob.stat().st_ino!=source.stat().st_ino
    assert not run("catalog-import",dir,"one","new",source,SHA,code=2)
    bob=rec("catalog-copy",dir,"one",alice,"two")
    d=j("catalog-list",dir)
    assert d["weights_loaded"] is False and not d["verified_now"]
    assert len(d["models"])==2 and len(d["blobs"])==1
    assert d["blobs"][0]["active_refcount"]==2
    assert d["blobs"][0]["historical_refcount"]==2
    assert len(list((dir/"blobs").iterdir()))==1
    assert j("catalog-show",dir,"one")["verified_now"]
    exported=root/"exported.gguf"
    assert j("catalog-export",dir,"two",bob,exported)["exported"] and sha(exported)==SHA
    assert not run("catalog-export",dir,"two",bob,exported,code=2)
    assert not run("catalog-export",dir,"two",bob,sibling,code=2)
    assert not run("catalog-export",dir,"two",bob,dir/"forbidden",code=2)
    assert sha(sibling)==SHA and sha(exported)==SHA
    # Arbitrary other valid structural format is imported but never presented
    # as native inference compatibility.
    sf=root/"fixture.safetensors"
    h=b'{"x":{"dtype":"U8","shape":[1],"data_offsets":[0,1]}}'
    sf.write_bytes(struct.pack("<Q",len(h))+h+b"\x01")
    sfsha=sha(sf)
    new=rec("catalog-import",dir,"one",alice,sf,sfsha)
    assert not run("catalog-remove",dir,"one",alice,code=2)
    assert not run("catalog-generate",dir,"one","--max-tokens","1","--ids","1",code=2)
    dead=rec("catalog-remove",dir,"two",bob)
    d=j("catalog-list",dir)
    counts={x["sha256"]:x for x in d["blobs"]}
    assert counts[SHA]["active_refcount"]==0 and counts[SHA]["historical_refcount"]==2
    assert blob.exists() and sha(blob)==SHA
    assert not run("catalog-show",dir,"two",code=2)
    # Historical rollback to original Tiny model restores exactly the same
    # managed blob and ordinary generation via alias.
    restored=rec("catalog-rollback",dir,"one",new,alice)
    assert run("catalog-generate",dir,"one","--max-tokens","3","--mode","scalar","--ids","1","9038","2501")==b"263\n931\n29892\n"
    reborn=rec("catalog-rollback",dir,"two",dead,bob)
    d=j("catalog-list",dir)
    counts={x["sha256"]:x for x in d["blobs"]}
    assert counts[SHA]["active_refcount"]==2 and counts[SHA]["historical_refcount"]==4
    assert len(j("catalog-history",dir,"one")["models"])==3
    assert len(j("catalog-history",dir,"two")["models"])==3
    assert not run("catalog-rollback",dir,"one",restored,bob,code=2)
    assert not run("catalog-copy",dir,"two",reborn,"../bad",code=2)
    symlink=root/"link.gguf";symlink.symlink_to(source)
    assert not run("catalog-import",dir,"link","new",symlink,SHA,code=2)
    # Race two writers for one alias. Exactly one durable successor may publish.
    command=[binary,"catalog-copy",str(dir),"two",reborn,"race"]
    children=[subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE) for _ in range(2)]
    results=[(child.communicate(timeout=90),child.returncode) for child in children]
    assert sorted(c for _,c in results)==[0,2],results
    winner=json.loads(next(out for (out,err),code in results if code==0))["record"]["revision_sha256"]
    assert len([x for x in j("catalog-list",dir)["models"] if x["alias"]=="race"])==1
    rec("catalog-remove",dir,"race",winner)
    # Tamper only the disposable managed blob; listing is receipt-only,
    # but export, generation and verified show subsequently refuse.
    with blob.open("r+b") as f:
        f.seek(-1,2);x=f.read(1);f.seek(-1,2);f.write(bytes([x[0]^1]))
    assert j("catalog-list",dir)["weights_loaded"] is False
    assert not run("catalog-show",dir,"one",code=2)
    assert not run("catalog-export",dir,"one",restored,root/"bad.gguf",code=2)
    assert not run("catalog-generate",dir,"one","--max-tokens","1","--ids","1",code=2)
    assert not (root/"bad.gguf").exists()
    assert sha(source)==sha(sibling)==sha(exported)==sha(orig)==SHA
print(json.dumps({"status":"passed","legacy_reference_route_preserved":True,"official_sha256":SHA,"blob_copy_not_hardlink_to_source":True,
                  "active_shared_refcounts_and_history":True,"rollback_native_exact_ids":[263,931,29892],
                  "zero_active_refs_retains_history":True,"atomic_no_replace":True,"concurrent_same_alias_one_winner":True,
                  "stale_revision_and_tamper_refused":True,"external_files_unchanged":True}))
