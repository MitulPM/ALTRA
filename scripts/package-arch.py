#!/usr/bin/env python3
"""Deterministic unsigned local Arch development package; never installs it."""
import argparse,gzip,hashlib,importlib.util,io,json,os,platform,stat,subprocess,sys,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
NAME="altra-local-dev-proof";VER="0.0.1.dev-1";ARCH="x86_64";DOC=f"usr/share/doc/{NAME}"
def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def load_deb(source):
    # Share the already reviewed ELF ABI floor and source/license manifest.
    spec=importlib.util.spec_from_file_location("arch_elf_contract",source/"scripts/package-deb.py")
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def gz(data):
    out=io.BytesIO()
    with gzip.GzipFile(filename="",mode="wb",fileobj=out,mtime=0,compresslevel=9) as f:f.write(data)
    return out.getvalue()
def write_tar(path,files):
    dirs=set()
    for name in files:
        for p in Path(name).parents:
            if p!=Path("."):dirs.add(p.as_posix())
    def info(name,mode,typ,size=0):
        t=tarfile.TarInfo(name);t.mode=mode;t.uid=t.gid=t.mtime=0;t.uname=t.gname="root";t.type=typ;t.size=size;return t
    # Standard Arch metadata; mtree lists exactly package entries before
    # .MTREE itself. Independent SHA256SUMS and pacman -Qk qualify payload.
    mt=["#mtree"]
    for name in sorted(dirs):mt.append(f"./{name} type=dir uid=0 gid=0 mode=755")
    for name,(data,mode) in sorted(files.items()):
        mt.append(f"./{name} type=file uid=0 gid=0 mode={mode:o} time=0.0 size={len(data)} md5digest={hashlib.md5(data,usedforsecurity=False).hexdigest()} sha256digest={sha(data)}")
    files={**files,".MTREE":(gz(("\n".join(mt)+"\n").encode()),0o644)}
    with path.open("xb") as f:
        with gzip.GzipFile(filename="",mode="wb",fileobj=f,mtime=0,compresslevel=9) as z:
            with tarfile.open(fileobj=z,mode="w|",format=tarfile.USTAR_FORMAT) as tar:
                for name in (".PKGINFO",".MTREE"):
                    data,mode=files[name];tar.addfile(info(name,mode,tarfile.REGTYPE,len(data)),io.BytesIO(data))
                for name in sorted(dirs):tar.addfile(info(name,0o755,tarfile.DIRTYPE))
                for name,(data,mode) in sorted(files.items()):
                    if name in (".PKGINFO",".MTREE"):continue
                    tar.addfile(info(name,mode,tarfile.REGTYPE,len(data)),io.BytesIO(data))
def build(source,binary,binary_sha,out):
    require(platform.system()=="Linux" and platform.machine()==ARCH,"Linux x86-64 build required")
    source=source.resolve();binary=binary.absolute();deb=load_deb(source)
    require(deb.signed.valid_sha(binary_sha),"trusted exact binary SHA required")
    raw=deb.read(binary,64*1024*1024);require(sha(raw)==binary_sha,"exact binary SHA mismatch")
    floor=deb.elf_contract(binary,deb.ARCH[ARCH][2],deb.ARCH[ARCH][3])
    p=subprocess.run([str(binary),"version"],env=deb.ENV,capture_output=True,timeout=15)
    require(p.returncode==0 and p.stdout.strip()==b"ALTRA 0.0.1 (development build)","exact development executable required")
    source_files,lock,count=deb.source_files(source)
    payload={"usr/bin/altra":(raw,0o755),**{f"{DOC}/{name}":(data,0o644) for name,data in source_files.items()}}
    meta={"schema":1,"package":NAME,"version":VER,"arch":ARCH,"binary_sha256":binary_sha,
          "source_manifest_sha256":sha(source_files["SOURCE-SHA256SUMS"]),"dependency_inventory_sha256":sha(lock),"source_file_count":count,
          "elf":floor,"signed":False,"weights_bundled":False,"release":False,"compiler_rebuild_reproducible":None}
    payload[f"{DOC}/BUILD-METADATA.json"]=((json.dumps(meta,sort_keys=True,indent=2)+"\n").encode(),0o644)
    # License under conventional Arch package license path, with matching
    # documentation/license notices in existing reviewed source manifest.
    payload[f"usr/share/licenses/{NAME}/LICENSE"]=(source_files["LICENSE"],0o644)
    sums="".join(f"{sha(v[0])}  {k}\n" for k,v in sorted(payload.items())).encode()
    payload[f"{DOC}/SHA256SUMS"]=(sums,0o644)
    info=(f"pkgname = {NAME}\npkgbase = {NAME}\npkgver = {VER}\npkgdesc = ALTRA unsigned local native development candidate\n"
          f"url = https://github.com/MitulPM/ALTRA\nbuilddate = 0\npackager = ALTRA local development proof\nsize = {sum(len(v[0]) for v in payload.values())}\n"
          f"arch = {ARCH}\nlicense = Apache-2.0\ndepend = glibc>={floor['required_libc6_minimum']}\n").encode()
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir(),"new package output directory required")
    out.mkdir(mode=0o700);artifact=out/f"{NAME}-{VER}-{ARCH}.pkg.tar.gz"
    write_tar(artifact,{**payload,".PKGINFO":(info,0o644)})
    archive_sha=sha(artifact.read_bytes());(out/(artifact.name+".sha256")).write_text(f"{archive_sha}  {artifact.name}\n",encoding="ascii")
    require(deb.read(binary,64*1024*1024)==raw and deb.source_files(source)==(source_files,lock,count),"source or binary changed during packaging")
    return {**meta,"archive":artifact.name,"archive_sha256":archive_sha,"payload_hashes":{k:sha(v[0]) for k,v in sorted(payload.items())},
            "portable_archive_reproducible_input_only":True,"maintainer_scripts":False,"package_manager_install":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=ROOT);p.add_argument("--binary",type=Path,required=True);p.add_argument("--binary-sha256",required=True);p.add_argument("--output-directory",type=Path,required=True);a=p.parse_args()
    try:print(json.dumps(build(a.source,a.binary,a.binary_sha256,a.output_directory),sort_keys=True,indent=2));return 0
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:print("Arch package refused: "+str(e),file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
