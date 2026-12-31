#!/usr/bin/env python3
"""Local unsigned portable CLI archive, deterministic from one native binary."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import stat
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parent.parent
TARGETS={("Linux","x86_64"):"linux-x64",("Linux","aarch64"):"linux-arm64",
         ("Darwin","arm64"):"macos-arm64",("Windows","AMD64"):"windows-x64"}
NOTICES=("llama.cpp-MIT.txt","BLOOD-MIT.txt","BLOOD-THIRD-PARTY-NOTICES.md",
         "BLOOD-UNICODE-LICENSE.txt","Arm-Optimized-Routines-LICENSE.txt")
def digest(b): return hashlib.sha256(b).hexdigest()

def package(binary,out):
    target=TARGETS.get((platform.system(),platform.machine()))
    if target is None: raise ValueError("Unqualified native packaging target")
    binary=binary.absolute()
    st=binary.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_size>64*1024*1024: raise ValueError("Expected bounded regular built binary")
    raw=binary.read_bytes()
    if not raw: raise ValueError("Empty binary")
    # Only package the already built native executable; no download or rebuild.
    ver=subprocess.run([str(binary),"version"],capture_output=True,check=True,timeout=15).stdout.decode("utf-8").strip()
    if ver!="ALTRA 0.0.1 (development build)": raise ValueError("Unexpected development version")
    if binary.read_bytes()!=raw: raise ValueError("Native binary changed during packaging")
    name="altra-0.0.1-dev-"+target
    exe="altra.exe" if target.startswith("windows") else "altra"
    files={f"bin/{exe}":(raw,0o755),"LICENSE":((ROOT/"LICENSE").read_bytes(),0o644),
           "NOTICE":((ROOT/"NOTICE").read_bytes(),0o644),
           "IMPLEMENTATION.md":((ROOT/"docs/IMPLEMENTATION.md").read_bytes(),0o644)}
    for notice in NOTICES: files["licenses/"+notice]=((ROOT/"docs/licenses"/notice).read_bytes(),0o644)
    source_paths=sorted([*ROOT.joinpath("src").glob("*.blood"),ROOT/"package.blood"])
    source_manifest="".join(f"{digest(p.read_bytes())}  {p.relative_to(ROOT).as_posix()}\n" for p in source_paths).encode()
    files["SOURCE-SHA256SUMS"]=(source_manifest,0o644)
    metadata={"schema":1,"format":"altra-portable-dev","target":target,"version":ver,
              "declared_blood_toolchain":"0.0.28","binary_sha256":digest(raw),
              "source_manifest_sha256":digest(source_manifest),
              "model_weights_bundled":False,"interpreter_required_for_inference":False,
              "signed":False,"publication":False,"compiler_rebuild_reproducible":None}
    files["BUILD-METADATA.json"]=((json.dumps(metadata,sort_keys=True,indent=2)+"\n").encode(),0o644)
    files["SHA256SUMS"]=(("".join(f"{digest(data)}  {path}\n" for path,(data,_) in sorted(files.items()))).encode(),0o644)
    # refuse all existing output directories and never overwrite an archive
    out.mkdir()
    archive=out/(name+".zip")
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9,strict_timestamps=True) as z:
        for path,(data,mode) in sorted(files.items()):
            info=zipfile.ZipInfo(f"{name}/{path}",date_time=(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=(stat.S_IFREG|mode)<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    (out/(archive.name+".sha256")).write_text(f"{digest(archive.read_bytes())}  {archive.name}\n",encoding="ascii")
    print(f"Created local unsigned archive {archive}")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();package(a.binary,a.output)
