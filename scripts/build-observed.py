#!/usr/bin/env python3
"""One actual local native build with bounded input/output provenance.
No release authority, signing key, auto installation or compiler reproducibility claim."""
import argparse, datetime, hashlib, json, os, pathlib, platform, re, stat, subprocess, sys, tarfile, time
from pathlib import Path
TOOLCHAINS={"x86_64":"6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b","aarch64":"657610f36a2c0b04148a651f2f1308f58ef304e11f2991a4b7e0ad2207db1bce"}
TARGETS={"x86_64":"linux-x64","aarch64":"linux-arm64"}
SHA=re.compile(r"[0-9a-f]{64}\Z")
MAX_FILE=512*1024*1024
MAX_TOTAL=1024*1024*1024
def require(condition,msg):
    if not condition:raise ValueError(msg)
def canonical(obj):return (json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
def digest(raw):return hashlib.sha256(raw).hexdigest()
def hash_stream(f,limit):
    h=hashlib.sha256();n=0
    while True:
        chunk=f.read(1024*1024)
        if not chunk:break
        n+=len(chunk);require(n<=limit,"bounded input exceeded");h.update(chunk)
    return h.hexdigest(),n
def plain(p):
    p=Path(os.path.abspath(p))
    for x in (p,*p.parents):
        s=x.lstat();require(not stat.S_ISLNK(s.st_mode),"symlink path refused")
    return p
def fingerprint(p,limit=MAX_FILE):
    p=plain(p);st=p.lstat()
    require(stat.S_ISREG(st.st_mode) and 0<st.st_size<=limit,"expected bounded regular file")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        require(os.path.samestat(st,os.fstat(f.fileno())),"input object changed")
        sha,n=hash_stream(f,limit);after=os.fstat(f.fileno())
    end=p.lstat()
    require(n==st.st_size and os.path.samestat(st,after) and os.path.samestat(st,end) and st.st_mtime_ns==after.st_mtime_ns==end.st_mtime_ns and st.st_ctime_ns==after.st_ctime_ns==end.st_ctime_ns,"input changed while hashing")
    return {"sha256":sha,"bytes":n}
def write_new(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
def manifest(paths,root):
    rows=[(p.relative_to(root).as_posix(),fingerprint(p,32*1024*1024)) for p in sorted(paths)]
    return {"file_count":len(rows),"sha256":digest("".join(f"{v['sha256']}  {k}\n" for k,v in rows).encode())}
def source_observation(src):
    src=plain(src);require(src.is_dir(),"source root expected")
    package=src/"package.blood";require(re.search(r'toolchain:\s*"0\.0\.28"',package.read_text()),"unreviewed compiler declaration")
    files=sorted(src.joinpath("src").glob("*.blood"));require(files and len(files)<4096,"source scope")
    all_files=[]
    for p in sorted(src.joinpath("src").rglob("*")):
        require(not p.is_symlink(),"source link refused")
        if p.is_file():all_files.append(p)
    require(all_files==files,"source tree differs from portable native CLI manifest scope")
    return {"source_manifest_sha256":manifest([*files,package],src)["sha256"],"source_file_count":len(files)+1,
            "dependency_lock_sha256":fingerprint(src/"docs/dependencies.lock.json",1024*1024)["sha256"],"git_commit_not_asserted":True}
def archive_members(archive,expected):
    fp=fingerprint(archive);require(fp["sha256"]==expected,"official BLOOD archive digest mismatch")
    files={};total=0;names=set()
    with tarfile.open(archive,"r:gz") as t:
        for member in t:
            p=pathlib.PurePosixPath(member.name)
            require(not p.is_absolute() and ".." not in p.parts and member.name not in names and len(names)<8192,"unsafe archive member")
            names.add(member.name)
            if member.isdir():continue
            require(member.isfile() and 0<member.size<=MAX_FILE and total+member.size<=MAX_TOTAL,"unexpected archive type or size")
            stream=t.extractfile(member);require(stream is not None,"missing archive stream")
            with stream:sha,n=hash_stream(stream,MAX_FILE)
            require(n==member.size,"archive length mismatch");total+=n
            files[member.name]={"sha256":sha,"bytes":n}
    require("blood" in files and "blood-dev" in files and any(k.startswith("std-store/") for k in files),"compiler archive scope incomplete")
    require(fingerprint(archive)==fp,"compiler archive changed")
    return fp,files
def verify_installed(root,archive,files):
    root=plain(root);seen=set()
    for p in root.rglob("*"):
        require(not p.is_symlink(),"compiler tree symlink refused")
        if p.is_file():
            if p==archive:continue
            seen.add(p.relative_to(root).as_posix())
    require(seen==set(files),"compiler installed file set differs from official archive")
    for name,expected in files.items():
        require(fingerprint(root/name)==expected,"compiler installed member differs: "+name)
    return digest(canonical(files))
def run_version(command,env):
    p=subprocess.run(command,capture_output=True,timeout=15,env=env)
    require(p.returncode==0 and len(p.stdout)+len(p.stderr)<=65536,"version observation refused")
    # Compiler output paths are not retained; only first version line and
    # digest of full observation (not process environment) are recorded.
    raw=p.stdout+p.stderr;lines=raw.decode("utf-8",errors="replace").splitlines()
    require(lines and len(lines[0])<512,"version observation missing")
    return {"first_line":lines[0],"output_sha256":digest(raw)}
def dynamic_libraries(exe,env):
    p=subprocess.run(["/usr/bin/ldd",exe],capture_output=True,timeout=15,env=env)
    raw=p.stdout+p.stderr
    if p.returncode!=0:
        require(b"not a dynamic executable" in raw or b"statically linked" in raw,"linker dependency observation failed")
        return {"scope":"ldd reports no dynamic executable","files":{}}
    result={}
    for line in raw.decode("utf-8",errors="replace").splitlines():
        line=line.strip()
        if line.startswith("linux-vdso"):continue
        require("not found" not in line,"unresolved linked library")
        left,sep,right=line.partition("=>")
        rawpath=(right.strip() if sep else left.strip()).split(" (",1)[0]
        if not rawpath.startswith("/"):continue
        name=left.strip() if sep else Path(rawpath).name
        # OS loader/library symlinks are canonicalized, then the actual
        # regular file bytes are recorded; no host path is exported.
        fp=fingerprint(Path(rawpath).resolve())
        require(name not in result or result[name]==fp,"ambiguous linked library")
        result[name]=fp
    return {"scope":"direct ldd-reported resolved shared objects; not full runtime/build dependency closure","files":result}
def tools_observation(blood,cc,linker,env):
    return {name:{"invocation_name":path.name,"executable":fingerprint(path.resolve()),"version":run_version([path,"--version"],env),"linked_libraries":dynamic_libraries(path,env)} for name,path in (("blood",blood),("clang",cc),("linker",linker))}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",required=True,type=Path);p.add_argument("--blood",required=True,type=Path);p.add_argument("--toolchain-archive",required=True,type=Path);p.add_argument("--cc",required=True,type=Path);p.add_argument("--linker",required=True,type=Path);p.add_argument("--compiler-library-directory",type=Path);p.add_argument("--cache",required=True,type=Path);p.add_argument("--output-directory",type=Path);p.add_argument("--cpu-profile",choices=["generic","optimized"],default="optimized");p.add_argument("--jobs",type=int,default=2);p.add_argument("--verify-only",action="store_true");a=p.parse_args()
    require(platform.system()=="Linux" and platform.machine() in TOOLCHAINS and 1<=a.jobs<=32,"unqualified host/jobs")
    require(a.verify_only or a.output_directory is not None,"new output directory required")
    src=plain(a.source);blood=plain(a.blood);cc=plain(a.cc);linker=Path(os.path.abspath(a.linker));plain(linker.parent);plain(linker.resolve());archive=plain(a.toolchain_archive)
    require(blood.name=="blood" and linker.name in ("ld.lld","lld") and archive.parent==blood.parent,"exact installed BLOOD archive and compiler/linker expected")
    cache=plain(a.cache);require(cache.is_dir(),"explicit cache directory required")
    require(linker.parent==cc.parent and linker.resolve().parent==cc.parent,"same compiler suite linker directory required")
    env={"PATH":f"{blood.parent}:{cc.parent}:/usr/bin:/bin","LC_ALL":"C","BLOOD_OFFLINE":"1","BLOOD_CC":str(cc),"XDG_CACHE_HOME":str(cache),"BLOOD_JOBS":str(a.jobs)}
    if a.compiler_library_directory:
        lib=plain(a.compiler_library_directory);require(lib.is_dir(),"compiler library directory")
        env["LD_LIBRARY_PATH"]=str(lib)
    if a.cpu_profile=="generic":env["BLOOD_CPU"]="generic"
    expected=TOOLCHAINS[platform.machine()]
    lock=json.loads((src/"docs/dependencies.lock.json").read_bytes())
    require(any(v.get("scope")=="compiler" and v.get("sha256")==expected for v in lock.get("artifacts",[])),"official compiler digest absent from reviewed inventory")
    archived,files=archive_members(archive,expected)
    tree=verify_installed(blood.parent,archive,files)
    source=source_observation(src);tools=tools_observation(blood,cc,linker,env)
    require(re.search(r"\b0\.0\.28\b",tools["blood"]["version"]["first_line"]),"actual BLOOD version mismatch")
    result={"schema":1,"kind":"altra-local-observed-build-provenance","target":TARGETS[platform.machine()],
       "source":source,"official_blood_archive":archived,"official_blood_installed_tree_sha256":tree,
       "official_blood_member_count":len(files),"tools":tools,"configuration":{"offline":True,"cpu_profile":a.cpu_profile,"jobs":a.jobs,
       "ambient_environment_inherited":False,"compiler_library_directory_explicit":bool(a.compiler_library_directory),
       "cache_used_or_available":True,"fresh_cache_not_asserted":True},
       "build_invocation_observed":False,"compiler_rebuild_reproducible":False,"complete_os_transitive_sbom":False,
       "release_authority":False,"published":False}
    if a.verify_only:print(canonical(result).decode(),end="");return 0
    dest=Path(os.path.abspath(a.output_directory));parent=plain(dest.parent)
    require(parent.is_dir() and not os.path.lexists(dest),"new output directory required")
    dest.mkdir(mode=0o700);env["HOME"]=str(dest)
    output=dest/"altra";log=dest/"build.log"
    start=datetime.datetime.now(datetime.timezone.utc).isoformat();t=time.monotonic_ns()
    fd=os.open(log,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:
        proc=subprocess.run([blood,"build","-o",output],cwd=src,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=900)
        f.flush();os.fsync(f.fileno())
    elapsed=time.monotonic_ns()-t
    require(proc.returncode==0,"native build failed; inspect private build.log, no receipt created")
    require(source_observation(src)==source,"source changed during actual build")
    require(fingerprint(archive)==archived and verify_installed(blood.parent,archive,files)==tree,"compiler archive/tree changed")
    require(tools_observation(blood,cc,linker,env)==tools,"compiler/linker/library identities changed")
    built=fingerprint(output,64*1024*1024);logfp=fingerprint(log,16*1024*1024)
    result.update({"build_invocation_observed":True,"command":["blood","build","-o","<new-private-output>/altra"],
      "exit_status":0,"started_utc":start,"elapsed_ns":elapsed,"binary":built,"build_log":logfp,
      "source_unchanged":True,"toolchain_unchanged":True,"binary_linked_libraries":dynamic_libraries(output,env)})
    write_new(dest/"BUILD-PROVENANCE.json",canonical(result))
    print(canonical({"status":"observed-local-build","binary_sha256":built["sha256"],"provenance_sha256":digest(canonical(result)),"compiler_rebuild_reproducible":False}).decode(),end="")
    return 0
if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError,tarfile.TarError,subprocess.SubprocessError) as e:
        print("Observed build refused: "+str(e),file=sys.stderr);sys.exit(2)
