#!/usr/bin/env python3
"""Create one unsigned local Debian dev package from the exact observed build.

No package-manager installation, root access, networking, model/cache writes or
release authority. Python/readelf/dpkg-deb are build-time tools only.
"""
import argparse, hashlib, importlib.util, json, os, platform, re, stat, subprocess, sys, tempfile
from pathlib import Path

spec=importlib.util.spec_from_file_location("signed_portable",Path(__file__).with_name("signed-portable.py"))
signed=importlib.util.module_from_spec(spec);spec.loader.exec_module(signed)
ARCH={"x86_64":("amd64","linux-x64","Advanced Micro Devices X86-64","/lib64/ld-linux-x86-64.so.2"),"aarch64":("arm64","linux-arm64","AArch64","/lib/ld-linux-aarch64.so.1")}
VERSION="0.0.1~dev.1"
NOTICES=("llama.cpp-MIT.txt","BLOOD-MIT.txt","BLOOD-THIRD-PARTY-NOTICES.md","BLOOD-UNICODE-LICENSE.txt","Arm-Optimized-Routines-LICENSE.txt")
DOC="usr/share/doc/altra-dev"
ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C","SOURCE_DATE_EPOCH":"0"}
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(p,bound=1024*1024):return signed.safe_regular(p,bound)
def canonical(obj):return signed.canonical(obj)
def call(args,timeout=30):
    proc=subprocess.run(list(map(str,args)),capture_output=True,timeout=timeout,env=ENV)
    require(proc.returncode==0,"local package tool refused: "+str(args[0])+" status "+str(proc.returncode))
    require(len(proc.stdout)+len(proc.stderr)<=8*1024*1024,"package-tool observation exceeded bound")
    return proc.stdout
def elf_contract(binary,machine,interpreter):
    report=call(["/usr/bin/readelf","--wide","-h","-l","-d","-V","-n",binary]).decode("ascii",errors="strict")
    require(re.search(r"Class:\s+ELF64\s",report) and re.search(r"Data:\s+2's complement, little endian",report) and re.search(r"Machine:\s+"+re.escape(machine)+r"\s*\n",report),"ELF64 host architecture/endianness required")
    require("[Requesting program interpreter: "+interpreter+"]" in report,"unreviewed ELF program interpreter")
    require("(RPATH)" not in report and "(RUNPATH)" not in report,"unreviewed ELF library search path")
    needed=re.findall(r"\(NEEDED\).*?\[([^\]]+)\]",report)
    # S78 hosted x64 compiler emits one additional glibc math DSO. Both
    # libm.so.6 and libc.so.6 ship in Debian libc6. Accept only the observed
    # x64 pair, never arbitrary libraries or a broader libm ABI.
    has_math=machine==ARCH["x86_64"][2] and len(needed)==2 and set(needed)=={"libc.so.6","libm.so.6"}
    require(needed==["libc.so.6"] or has_math,"unreviewed required ELF shared libraries")
    require("Version needs section" in report,"ELF version needs absent")
    versions=report.split("Version needs section",1)[1].split("Displaying notes",1)[0]
    blocks=re.split(r"(?m)^\s*[0-9a-fx]+:\s+Version: 1\s+File:\s+(\S+)\s+Cnt:\s+(\d+)\s*\n",versions)
    require(len(blocks)==1+3*len(needed),"unreviewed version dependency")
    per_library={}
    for i in range(1,len(blocks),3):
        library,count,body=blocks[i:i+3]
        names=re.findall(r"Name:\s+(\S+)",body)
        require(library not in per_library and names and len(names)==int(count)==len(set(names)),"unreviewed version dependency")
        per_library[library]=names
    require(set(per_library)==set(needed),"unreviewed version dependency")
    if has_math:
        require(per_library["libm.so.6"]==["GLIBC_2.2.5"],"unreviewed libm ABI version")
    # Preserve the legacy libc-only contract exactly; dual-DSO contracts
    # retain library binding while sharing the same glibc package floor.
    names=per_library["libc.so.6"]
    minimum=[]
    for n in names:
        if n=="GLIBC_ABI_DT_RELR":
            # Dynamic RELR support was introduced in glibc 2.36.
            minimum.append((2,36))
        else:
            m=re.fullmatch(r"GLIBC_(\d+(?:\.\d+){1,2})",n)
            require(m is not None,"unreviewed libc ABI version: "+n)
            minimum.append(tuple(map(int,m[1].split("."))))
    require(("(RELR)" in report)==("GLIBC_ABI_DT_RELR" in names),"unreviewed ELF RELR binding")
    floor=".".join(map(str,max(minimum)))
    contract={"elf_machine":machine,"elf_class":"ELF64","elf_interpreter":interpreter,"elf_required_libraries":needed,"libc_version_needs":sorted(names),"required_libc6_minimum":floor,
       "relr":("(RELR)" in report),"readelf_report_sha256":sha(report.encode("ascii")),
       "kernel_floor_qualified":False,"cpu_isa_floor_qualified":False,"driver_floor_qualified":False}
    if has_math:
        # For the admitted x64 libm contract the numeric math ABI 2.2.5
        # cannot raise the libc package floor; assert rather than assume.
        require(max(minimum)>=(2,2,5),"unreviewed libm ABI package floor")
        contract["elf_library_version_needs"]={k:sorted(v) for k,v in sorted(per_library.items())}
    return contract
def source_files(source):
    source=signed.portable.plain_path(source); require(source.is_dir(),"source directory required")
    tree=source/"src"; files=sorted(tree.glob("*.blood")); require(files and len(files)<4096,"bounded native source required")
    visible=[]
    for p in sorted(tree.rglob("*")):
        require(not p.is_symlink(),"source link refused")
        if p.is_file():visible.append(p)
    require(visible==files,"unexpected native source file")
    files=sorted([*files,source/"package.blood"])
    manifest="".join(f"{sha(read(p,32*1024*1024))}  {p.relative_to(source).as_posix()}\n" for p in files).encode()
    bound={"SOURCE-SHA256SUMS":manifest,"LICENSE":read(source/"LICENSE"),"NOTICE":read(source/"NOTICE"),
       "IMPLEMENTATION.md":read(source/"docs/IMPLEMENTATION.md")}
    for n in NOTICES:bound["licenses/"+n]=read(source/"docs/licenses"/n)
    lock=read(source/"docs/dependencies.lock.json"); inventory=signed.obj(lock)
    require(inventory.get("schema")==1 and isinstance(inventory.get("licenses"),dict),"dependency inventory schema")
    for name,digest in signed.license_hashes(bound).items():
        key="docs/"+name if name.startswith("licenses/") else name
        require(inventory["licenses"].get(key)==digest,"license digest differs from dependency inventory")
    return bound,lock,len(files)
def put(root,name,raw,mode=0o644):
    dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True,mode=0o755)
    signed.write_new(dest,raw);dest.chmod(mode)
def build(args):
    require(platform.system()=="Linux" and platform.machine() in ARCH,"unqualified package host")
    arch,target,machine,interp=ARCH[platform.machine()]
    require(signed.valid_sha(args.binary_sha256) and signed.valid_sha(args.provenance_sha256),"trusted binary and observed receipt SHA-256 required")
    binary=read(args.binary,64*1024*1024); require(sha(binary)==args.binary_sha256,"trusted binary SHA-256 mismatch")
    prov=read(args.build_provenance); require(sha(prov)==args.provenance_sha256,"trusted provenance SHA-256 mismatch")
    blog=read(args.build_log,16*1024*1024)
    files,lock,count=source_files(args.source); files["bin/altra"]=binary
    signed.build_provenance_check(prov,blog,files,"bin/altra",target,lock)
    p=signed.obj(prov); require(p["source"]["source_file_count"]==count,"source count mismatch")
    profile=p["configuration"]["cpu_profile"]
    require(profile=="generic" or args.allow_host_optimized,"host-optimized candidate requires explicit acknowledgment; not a portable CPU floor qualification")
    out=signed.portable.plain_path(args.output_directory,final_missing=True)
    require(out.parent.is_dir() and not os.path.lexists(out),"new output directory required")
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix=".deb-stage-",dir=out) as tmp:
        stage=Path(tmp)/"tree"; stage.mkdir(mode=0o755)
        put(stage,"usr/bin/altra",binary,0o755)
        contract=elf_contract(stage/"usr/bin/altra",machine,interp)
        for name,raw in sorted(files.items()):
            if name!="bin/altra":put(stage,DOC+"/"+name,raw)
        put(stage,DOC+"/DEPENDENCIES.json",lock)
        put(stage,DOC+"/BUILD-PROVENANCE.json",prov)
        put(stage,DOC+"/BUILD-LOG.txt",blog)
        meta={"schema":1,"format":"altra-debian-development-package","architecture":arch,"target":target,"version":VERSION,"binary_sha256":sha(binary),"source_manifest_sha256":sha(files["SOURCE-SHA256SUMS"]),
          "build_provenance_sha256":sha(prov),"build_log_sha256":sha(blog),"dependency_lock_sha256":sha(lock),"observed_cpu_profile":profile,"host_optimized_only":profile=="optimized",
          "cpu_runtime_only":True,"external_gpu_drivers_included":False,"model_weights_bundled":False,"interpreter_required_for_inference":False,"requires_admin_to_extract":False,"signed":False,"published":False,"release_authority":False,"runtime_contract":contract}
        put(stage,DOC+"/BUILD-METADATA.json",canonical(meta))
        copyright=("ALTRA\nCopyright 2026 MitulPM and the ALTRA authors.\n"
           "License: Apache-2.0; full text in LICENSE.\n"
           "Bundled derived tables, compiled language runtime and associated\n"
           "third-party notices: see NOTICE and licenses/ in this directory.\n"
           "No model weights, optional GPU drivers or SDKs bundled.\n").encode()
        put(stage,DOC+"/copyright",copyright)
        contents=sorted(p for p in stage.rglob("*") if p.is_file())
        sums="".join(f"{sha(p.read_bytes())}  {p.relative_to(stage).as_posix()}\n" for p in contents).encode()
        put(stage,DOC+"/SHA256SUMS",sums)
        installed_size=(sum(x.stat().st_size for x in stage.rglob("*") if x.is_file())+1023)//1024
        control=(f"Package: altra-dev\nVersion: {VERSION}\nSection: utils\nPriority: optional\nArchitecture: {arch}\n"
                  f"Maintainer: ALTRA local development candidate <local-build@invalid.example>\nInstalled-Size: {installed_size}\n"
                  f"Depends: libc6 (>= {contract['required_libc6_minimum']})\n"
                  "Description: Local ALTRA development inference executable\n"
                  " An unsigned, unpublished CPU development candidate for explicit local\n"
                  " qualification. No model, optional driver, or maintainer script is included.\n"
                  f" Observed build CPU profile: {profile}; older ISA/kernel support unqualified.\n").encode()
        put(stage,"DEBIAN/control",control)
        payload=sorted(p for p in stage.rglob("*") if p.is_file() and "DEBIAN" not in p.relative_to(stage).parts)
        md5s="".join(f"{hashlib.md5(p.read_bytes(),usedforsecurity=False).hexdigest()}  {p.relative_to(stage).as_posix()}\n" for p in payload).encode()
        put(stage,"DEBIAN/md5sums",md5s)
        for p in stage.rglob("*"):
            if p.is_dir():p.chmod(0o755)
            os.utime(p,(0,0))
        stage.chmod(0o755);os.utime(stage,(0,0))
        artifact=out/f"altra-dev_{VERSION}_{arch}.deb"
        call(["/usr/bin/dpkg-deb","--root-owner-group","--threads-max=1","-Zgzip","-z9","--build",stage,artifact],timeout=120)
        raw=read(artifact,64*1024*1024)
        require(read(args.binary,64*1024*1024)==binary and read(args.build_provenance)==prov and read(args.build_log,16*1024*1024)==blog,"inputs changed during packaging")
        files2,lock2,count2=source_files(args.source); require(files2=={k:v for k,v in files.items() if k!="bin/altra"} and lock2==lock and count2==count,"source changed during packaging")
    signed.write_new(out/(artifact.name+".sha256"),f"{sha(raw)}  {artifact.name}\n".encode())
    result={**meta,"archive":artifact.name,"archive_sha256":sha(raw),"archive_bytes":len(raw),"package_tool_version":call(["/usr/bin/dpkg-deb","--version"]).decode().splitlines()[0],"maintainer_scripts":False,"system_install_performed":False}
    signed.write_new(out/"PACKAGE-RECEIPT.json",canonical(result))
    return result
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--source",type=Path,required=True);ap.add_argument("--binary",type=Path,required=True);ap.add_argument("--binary-sha256",required=True);ap.add_argument("--build-provenance",type=Path,required=True);ap.add_argument("--provenance-sha256",required=True);ap.add_argument("--build-log",type=Path,required=True);ap.add_argument("--output-directory",type=Path,required=True);ap.add_argument("--allow-host-optimized",action="store_true")
    a=ap.parse_args()
    try: print(canonical(build(a)).decode(),end="");return 0
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:print("Debian candidate refused: "+str(e),file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
