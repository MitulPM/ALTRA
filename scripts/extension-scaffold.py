#!/usr/bin/env python3
"""Offline maintainer scaffold/validation utility; never registers an engine capability."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

TEMPLATES=Path(__file__).resolve().parents[1]/"templates/extensions"
KINDS=("family","codec","backend","client")
TOOLCHAIN="0.0.28"
PACKAGE='Package { name: "altra_extension", version: "0.0.1", entry: "altra_extension.main", src: "src", toolchain: "0.0.28" }\n'

def json_bytes(data):
    return (json.dumps(data,sort_keys=True,indent=2)+"\n").encode()
def digest(data): return hashlib.sha256(data).hexdigest()
def unique_object(items):
    result={}
    for key,value in items:
        if key in result: raise ValueError("duplicate manifest key")
        result[key]=value
    return result
def name_valid(name): return isinstance(name,str) and re.fullmatch(r"[a-z][a-z0-9-]{0,47}",name) is not None
def contracts(kind):
    return json.loads((TEMPLATES/"criteria.json").read_text())[kind]
def files_for(kind):
    fixture=json.loads((TEMPLATES/"fixtures.json").read_text())[kind]
    common={"reference.json":json_bytes(fixture)}
    if kind=="client":
        common["client.py"]=(TEMPLATES/"client.py.txt").read_bytes()
    else:
        common["package.blood"]=PACKAGE.encode()
        common["src/main.blood"]=(TEMPLATES/(kind+".blood")).read_bytes()
    return common
def manifest_for(kind,name,files):
    return {"schema":1,"kind":kind,"name":name,"status":"synthetic-scaffold-only",
            "engine_registration":False,"qualified":False,
            "toolchain":TOOLCHAIN if kind!="client" else "Python>=3.10 stdlib external consumer",
            "reference_fixture":"reference.json",
            "files":{p:digest(b) for p,b in sorted(files.items())},
            "acceptance_contract":[{"criterion":c,"status":"unqualified","evidence":None} for c in contracts(kind)],
            "test_commands":["python3 client.py"] if kind=="client" else ["blood check","blood test --engine native","blood build -o <temporary-output>","<temporary-output>"]}
def create(kind,name,dest):
    if kind not in KINDS or not name_valid(name): raise ValueError("invalid extension kind/name")
    dest.mkdir(mode=0o700,parents=False,exist_ok=False)
    files=files_for(kind)
    for rel,b in files.items():
        p=dest/rel;p.parent.mkdir(exist_ok=True);p.write_bytes(b)
    (dest/"manifest.json").write_bytes(json_bytes(manifest_for(kind,name,files)))
def validate(dest):
    if not dest.is_dir() or dest.is_symlink(): raise ValueError("expected ordinary scaffold directory")
    mp=dest/"manifest.json"
    if mp.is_symlink() or not mp.is_file() or mp.stat().st_size>65536: raise ValueError("invalid manifest")
    m=json.loads(mp.read_bytes(),object_pairs_hook=unique_object)
    kind=m.get("kind");name=m.get("name")
    if kind not in KINDS or not name_valid(name): raise ValueError("invalid extension kind/name")
    # Exact pristine generated baseline only; modified candidate must carry
    # independent qualification evidence and never be admitted by this validator.
    files=files_for(kind)
    if m!=manifest_for(kind,name,files): raise ValueError("manifest/qualification boundary mismatch")
    for rel,expected in files.items():
        p=dest/rel
        if p.is_symlink() or any((dest/Path(*Path(rel).parts[:i])).is_symlink() for i in range(1,len(Path(rel).parts))): raise ValueError("symlink not allowed")
        if not p.is_file() or p.stat().st_size!=len(expected) or p.read_bytes()!=expected:
            raise ValueError("scaffold/reference bytes changed")
    return m
def main():
    ap=argparse.ArgumentParser(description=__doc__);sp=ap.add_subparsers(dest="action",required=True)
    c=sp.add_parser("create");c.add_argument("kind",choices=KINDS);c.add_argument("name");c.add_argument("directory",type=Path)
    v=sp.add_parser("validate");v.add_argument("directory",type=Path)
    a=ap.parse_args()
    try:
        if a.action=="create":create(a.kind,a.name,a.directory)
        m=validate(a.directory)
    except (OSError,ValueError,AttributeError,TypeError) as e:
        print("Extension scaffold refused: "+type(e).__name__,file=sys.stderr);return 2
    print(json.dumps({"schema":1,"kind":m["kind"],"status":m["status"],"qualified":False,"manifest_verified":True}))
    return 0
if __name__=="__main__": raise SystemExit(main())
