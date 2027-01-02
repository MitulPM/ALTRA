#!/usr/bin/env python3
"""Verify local development packaging is reproducible and installs actual CPU generation."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tarfile
import tempfile
from verify_offline_first_run import verify as offline_first_run

EXPECTED=[263,931,29892,727,471,263,2217,7826]

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def call(args,timeout=60,cwd=None):
    p=subprocess.run(list(map(str,args)),capture_output=True,stdin=subprocess.DEVNULL,cwd=cwd,timeout=timeout)
    return {"argv":list(map(str,args)),"exit":p.returncode,
            "stdout":p.stdout.decode(errors="replace"),"stderr":p.stderr.decode(errors="replace")}

def verify(package,binary,model,offline_first=False):
    with tempfile.TemporaryDirectory(prefix="altra-package-proof-") as temp:
        d=Path(temp)
        builds=[call(["/bin/bash",package,binary,d/"first"]),call(["/bin/bash",package,binary,d/"second"])]
        if any(b["exit"] for b in builds):
            return {"schema":1,"passed":False,"status":"packaging_failure","builds":builds}
        files=[list((d/name).glob("*.tar.gz")) for name in ("first","second")]
        if any(len(f)!=1 for f in files):return {"schema":1,"passed":False,"status":"archive_missing"}
        a,b=(f[0] for f in files)
        archive_sha=digest(a)
        reproducible=archive_sha==digest(b)
        # Reject links, special files and traversals before extraction, even
        # though the archive is locally generated and never published.
        extract=d/"installed";extract.mkdir()
        with tarfile.open(a,"r:gz") as tf:
            entries=tf.getmembers()
            if any(not (m.isfile() or m.isdir()) or Path(m.name).is_absolute() or ".." in Path(m.name).parts for m in entries):
                return {"schema":1,"passed":False,"status":"unexpected_archive_member"}
            manifest=[{"path":m.name,"size":m.size,"mode":m.mode} for m in entries]
            tf.extractall(extract,filter="data")
        candidates=list(extract.glob("*/bin/altra"))
        if len(candidates)!=1:return {"schema":1,"passed":False,"status":"installed_binary_missing"}
        installed=candidates[0]
        sha_check=call(["/usr/bin/sha256sum","--check","SHA256SUMS"],cwd=installed.parent.parent)
        version=call([installed,"version"])
        generation=call([installed,"run-ids-fast",model,"8","1","9038","2501"])
        tokens=[int(t) for t in generation["stdout"].splitlines() if t.isdigit()]
        offline=offline_first_run(installed,model) if offline_first else None
        dependencies=call(["/usr/bin/readelf","-d",installed])
        binary_match=digest(installed)==digest(binary)
        quality=not generation["exit"] and tokens==EXPECTED
        no_model_bundled=not any(m["path"].lower().endswith((".gguf",".safetensors",".bin")) for m in manifest)
        return {"schema":1,"passed":reproducible and binary_match and quality and no_model_bundled and not sha_check["exit"] and not version["exit"],
                "host":{"linux":platform.system(),"architecture":platform.machine(),"kernel":platform.release()},
                "archive_sha256":archive_sha,"archive_bytes":a.stat().st_size,"binary_sha256":digest(binary),
                "reproducible_packaging_same_binary":reproducible,"reproducible_compiler_build":None,
                "binary_matches_input":binary_match,"model_sha256":digest(model),"no_model_bundled":no_model_bundled,
                "manifest":manifest,"sha_check":sha_check,"version":version,
                "installed_generation":generation,"offline_first_run":offline,"quality_tokens":tokens,"elf_dynamic_metadata":dependencies,
                "qualification":"disposable local archive, not a public release or laptop qualification"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--package-script",type=Path,required=True)
    p.add_argument("--binary",type=Path,required=True)
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--offline-first-run",action="store_true",help="Also qualify the independent Linux child network-denial test (requires system libseccomp)")
    args=p.parse_args()
    report=verify(args.package_script.resolve(strict=True),args.binary.resolve(strict=True),args.model.resolve(strict=True),args.offline_first_run)
    with args.output.open("x") as out:json.dump(report,out,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k in {"passed","archive_sha256","archive_bytes","binary_sha256","reproducible_packaging_same_binary","reproducible_compiler_build","quality_tokens","no_model_bundled","status"}},indent=2))
    return 0 if report["passed"] else 1

if __name__=="__main__":raise SystemExit(main())
