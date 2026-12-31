#!/usr/bin/env python3
"""Exact package bytes + hosted offline disposable Arch pacman transaction."""
import argparse, hashlib, json, os, platform, stat, subprocess, sys, tarfile, tempfile
from pathlib import Path, PurePosixPath
# Official docker-library/repo-info repos/archlinux/remote/base.md, linux/amd64
IMAGE="docker.io/library/archlinux@sha256:9ccca94ec58f71476b79d64470ced56034830c287dc83008586feb05140bc2ba"
IMAGE_ID="sha256:d8db7b866b804eeb8f9ea00497403aee74b0492a35faa6ec8c873d03586716f5"
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
IDS=[263,931,29892,727,471,263,2217,7826]
NAME="altra-local-dev-proof";VERSION="0.0.1.dev-1"
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(args,env=None,timeout=120,ok=True):
    p=subprocess.run(list(map(str,args)),env=env,capture_output=True,timeout=timeout)
    if ok:assert p.returncode==0,(args[0],p.returncode,(p.stdout+p.stderr).decode(errors="replace")[-3000:])
    return p
def package_static(packager,source,binary,root):
    binsha=sha(binary);receipts=[];packages=[]
    for label,mask in [("first",0o022),("second",0o077)]:
        target=root/label;old=os.umask(mask)
        try:
            r=call([sys.executable,packager,"--source",source,"--binary",binary,"--binary-sha256",binsha,"--output-directory",target])
        finally:os.umask(old)
        data=json.loads(r.stdout);archive=target/data["archive"]
        assert sha(archive)==data["archive_sha256"] and (target/(archive.name+".sha256")).read_text().split()==[data["archive_sha256"],archive.name]
        assert data["binary_sha256"]==binsha and not data["weights_bundled"] and not data["signed"] and not data["release"] and not data["package_manager_install"]
        packages.append(archive);receipts.append(data)
    assert receipts[0]==receipts[1] and packages[0].read_bytes()==packages[1].read_bytes()
    receipt=receipts[0];archive=packages[0];files={};seen=set()
    with tarfile.open(archive,"r:gz") as tar:
        for m in tar.getmembers():
            p=PurePosixPath(m.name);assert not p.is_absolute() and ".." not in p.parts and str(p) not in seen
            seen.add(str(p));assert m.uid==m.gid==m.mtime==0
            if m.isdir():assert m.mode==0o755;continue
            assert m.isfile() and m.mode==(0o755 if p.as_posix()=="usr/bin/altra" else 0o644)
            files[p.as_posix()]=tar.extractfile(m).read()
    assert set(files)==set(receipt["payload_hashes"])|{".PKGINFO",".MTREE"} and hashlib.sha256(files["usr/bin/altra"]).hexdigest()==binsha
    assert all(hashlib.sha256(files[k]).hexdigest()==d for k,d in receipt["payload_hashes"].items())
    info=files[".PKGINFO"].decode();assert f"pkgname = {NAME}\n" in info and f"pkgver = {VERSION}\n" in info and f"depend = glibc>={receipt['elf']['required_libc6_minimum']}\n" in info
    import gzip
    mtree=gzip.decompress(files[".MTREE"]).decode()
    assert all("./"+k+" type=file" in mtree for k in files if k!=".MTREE")
    assert sha(binary)==binsha
    return archive,receipt
def verify(a):
    assert platform.system()=="Linux" and platform.machine()=="x86_64"
    if not a.static_only:
        assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="Linux"
        runner=Path(os.environ["RUNNER_TEMP"]).resolve()
        assert a.binary.resolve().is_relative_to(runner) and a.tiny.resolve().is_relative_to(runner) and a.output.resolve().is_relative_to(runner)
        assert sha(a.tiny)==SHA and stat.S_ISREG(a.tiny.lstat().st_mode) and a.tiny.stat().st_mode & stat.S_IROTH
    else:runner=None
    with tempfile.TemporaryDirectory(prefix="altra-arch-proof-",dir=runner) as td:
        root=Path(td);archive,receipt=package_static(a.packager,a.source,a.binary,root)
        result={"schema":1,"package":receipt,"two_archives_byte_identical":True,"different_umask_reproducible":True,"native_archive_metadata_checked":True,"actual_pacman_install":False}
        if a.static_only:return result
        # Docker is only used on an explicitly disposable hosted Linux runner.
        # No socket/host root mounted into container, no credentials, no sudo,
        # and every input bind mount read-only.
        proof=root/"proof";proof.mkdir(mode=0o755);package=proof/"package.pkg.tar.gz";os.link(archive,package)
        script=a.source/"tests/arch_pacman_container.sh";target=proof/"verify.sh";target.write_bytes(script.read_bytes());target.chmod(0o644)
        cfg=root/"docker-config";cfg.mkdir(mode=0o700)
        env={k:v for k,v in os.environ.items() if k in ("PATH","LANG","LC_ALL","SYSTEMD_LOG_LEVEL")}
        env["DOCKER_CONFIG"]=str(cfg)
        call(["docker","pull","--platform","linux/amd64",IMAGE],env,timeout=300)
        inspect=json.loads(call(["docker","image","inspect",IMAGE],env).stdout)[0]
        assert inspect["Id"]==IMAGE_ID and inspect["Os"]=="linux" and inspect["Architecture"]=="amd64"
        assert any(x.endswith("@"+IMAGE.split("@")[1]) for x in inspect["RepoDigests"])
        labels=inspect["Config"]["Labels"]
        assert labels["org.opencontainers.image.source"]=="https://gitlab.archlinux.org/archlinux/archlinux-docker"
        assert labels["org.opencontainers.image.version"]=="20261227.0.654923"
        assert "," not in str(proof) and "," not in str(a.tiny)
        command=["docker","run","--rm","--pull","never","--platform","linux/amd64","--network","none","--security-opt","no-new-privileges",
                 "--memory","1g","--cpus","2","--cap-drop","ALL"]
        for cap in ["CHOWN","DAC_OVERRIDE","FOWNER","SETUID","SETGID"]:command += ["--cap-add",cap]
        command += ["--mount",f"type=bind,source={proof},target=/proof,readonly","--mount",f"type=bind,source={a.tiny.resolve()},target=/model.gguf,readonly",
                    "--env","LC_ALL=C","--env","HOME=/tmp","--env",f"ALTRA_PACKAGE_SHA={receipt['archive_sha256']}",
                    "--env",f"ALTRA_BINARY_SHA={receipt['binary_sha256']}","--env",f"ALTRA_MODEL_SHA={SHA}",IMAGE,"/usr/bin/bash","/proof/verify.sh"]
        r=call(command,env,timeout=300);lines=r.stdout.decode(errors="strict").splitlines()
        vals={}
        for line in lines:
            if line.startswith("ALTRA_"):
                key,val=line.split("=",1);assert key not in vals;vals[key]=val
        for k in ("ALTRA_WRONG_PACKAGE_SHA_REFUSED","ALTRA_FILE_CONFLICT_REFUSED","ALTRA_PACMAN_REMOVE_BASELINE_RESTORED"):assert vals[k]=="true"
        assert vals["ALTRA_INSTALLED_PACKAGE"]==f"{NAME} {VERSION}"
        ids=list(map(int,vals["ALTRA_IDS"].split(",")));assert ids==IDS
        doctor=json.loads(vals["ALTRA_DOCTOR"]);assert doctor["build"]["sha256"]==receipt["binary_sha256"] and doctor["model"]["artifact"]["sha256"]==SHA and not doctor["model"]["loaded"]
        floor=tuple(map(int,receipt["elf"]["required_libc6_minimum"].split(".")))
        libc=vals["ALTRA_GLIBC_RUNTIME"].split();assert libc[0]=="glibc" and tuple(map(int,libc[1].split(".")))>=floor
        assert sha(a.binary)==receipt["binary_sha256"] and sha(a.tiny)==SHA and sha(package)==receipt["archive_sha256"]
        result.update(actual_pacman_install=True,actual_pacman_uninstall=True,pacman_database_baseline_restored=True,actual_file_conflict_refused=True,
                      wrong_independent_archive_sha_refused=True,official_image=IMAGE,image_id=IMAGE_ID,image_version=labels["org.opencontainers.image.version"],
                      pacman_version=vals["ALTRA_PACMAN_VERSION"],local_siglevel_observed=vals["ALTRA_LOCAL_SIGLEVEL"],noextract_observed=vals["ALTRA_PACMAN_NOEXTRACT"],
                      glibc_package=vals["ALTRA_GLIBC_PACKAGE"],glibc_runtime=vals["ALTRA_GLIBC_RUNTIME"],actual_native_unprivileged_ids=ids,
                      model_sha256=SHA,model_and_binary_unchanged=True,container_network="none",host_mounts_read_only=True,no_signature_policy_override=True,
                      no_public_aur=True,no_sudo=True,owner_environment_modified=False,cachyos_actual_host_qualified=False,older_kernel_or_isa_qualified=False)
        return result
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--packager",type=Path,required=True);p.add_argument("--source",type=Path,required=True);p.add_argument("--binary",type=Path,required=True);p.add_argument("--tiny",type=Path);p.add_argument("--output",type=Path,required=True);p.add_argument("--static-only",action="store_true");a=p.parse_args()
    for k in ("packager","source","binary","output"):setattr(a,k,getattr(a,k).resolve())
    assert a.static_only or a.tiny is not None
    r=verify(a)
    with a.output.open("x") as f:json.dump(r,f,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
