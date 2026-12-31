#!/usr/bin/env python3
"""Official Fedora disposable signed-local RPM build/install qualification."""
import argparse,gzip,hashlib,importlib.util,io,json,os,platform,re,stat,subprocess,sys,tarfile,tempfile
from pathlib import Path
FEDORA_IMAGE="docker.io/library/fedora@sha256:b189269dfee735c54ebcd3b4e43ff2dc0d4a4b07855468970217c9df57968eb0"
FEDORA_IMAGE_ID="sha256:6e30e4af8c68a6f52124e211a25334562455e368db32f53ac4cdf361a75b3b26"
DIRECT_TOOLS=["rpm-build-6.0.2-1.fc44.x86_64","rpm-sign-6.0.2-1.fc44.x86_64","gnupg2-2.4.9-16.fc44.x86_64","gnupg2-gpg-agent-2.4.9-16.fc44.x86_64","gnupg2-gpgconf-2.4.9-16.fc44.x86_64","gnupg2-keyboxd-2.4.9-16.fc44.x86_64"]
NAME="altra-local-rpm-proof";VERSION="0.0.1-1.dev";DOC=f"usr/share/doc/{NAME}"
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
IDS=[263,931,29892,727,471,263,2217,7826]
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def call(args,env=None,timeout=120,ok=True):
    r=subprocess.run(list(map(str,args)),env=env,capture_output=True,timeout=timeout)
    if ok:assert r.returncode==0,(args[0],r.returncode,(r.stdout+r.stderr).decode(errors="replace")[-3000:])
    return r
def txt(r):return r.stdout.decode(errors="strict").strip()
def prepare(source,binary,proof):
    proof.mkdir(mode=0o755)
    spec=importlib.util.spec_from_file_location("rpm_elf_contract",source/"scripts/package-deb.py")
    deb=importlib.util.module_from_spec(spec);spec.loader.exec_module(deb)
    bin_raw=deb.read(binary,64*1024*1024);binsha=h(bin_raw)
    assert txt(call([binary,"version"],env=deb.ENV))=="ALTRA 0.0.1 (development build)"
    floor=deb.elf_contract(binary,deb.ARCH["x86_64"][2],deb.ARCH["x86_64"][3]);minimum=floor["required_libc6_minimum"]
    bound,lock,n=deb.source_files(source)
    data={"usr/bin/altra":(bin_raw,0o755),**{f"{DOC}/{k}":(v,0o644) for k,v in bound.items()}}
    data[f"usr/share/licenses/{NAME}/LICENSE"]=(bound["LICENSE"],0o644)
    meta={"schema":1,"binary_sha256":binsha,"source_manifest_sha256":h(bound["SOURCE-SHA256SUMS"]),"dependency_inventory_sha256":h(lock),
          "source_file_count":n,"elf":floor,"release":False,"weights_bundled":False,"compiler_rebuild_reproducible":None}
    data[f"{DOC}/BUILD-METADATA.json"]=((json.dumps(meta,sort_keys=True,indent=2)+"\n").encode(),0o644)
    sums="".join(f"{h(raw)}  {k}\n" for k,(raw,_) in sorted(data.items())).encode();data[f"{DOC}/SHA256SUMS"]=(sums,0o644)
    dirs=sorted({p.as_posix() for k in data for p in Path(k).parents if p!=Path(".")})
    with (proof/"payload.tar.gz").open("xb") as f:
        with gzip.GzipFile(fileobj=f,filename="",mode="wb",mtime=0,compresslevel=9) as z:
            with tarfile.open(fileobj=z,mode="w|",format=tarfile.USTAR_FORMAT) as t:
                for path in dirs:
                    m=tarfile.TarInfo(path);m.type=tarfile.DIRTYPE;m.mode=0o755;m.mtime=1704067200;m.uid=m.gid=0;t.addfile(m)
                for path,(raw,mode) in sorted(data.items()):
                    m=tarfile.TarInfo(path);m.size=len(raw);m.mode=mode;m.mtime=1704067200;m.uid=m.gid=0;t.addfile(m,io.BytesIO(raw))
    # Exact already-linked payload. Disable only transformations such as
    # distro stripping/debug generation, since byte identity is the test.
    # Explicit reviewed ELF dependency is retained; signature/digest
    # verification is never disabled.
    content=f"""Name: {NAME}
Version: 0.0.1
Release: 1.dev
Summary: ALTRA local development native qualification
License: Apache-2.0
URL: https://github.com/MitulPM/ALTRA
Source0: payload.tar.gz
BuildArch: x86_64
Requires: glibc >= {minimum}
AutoReqProv: no
%global debug_package %{{nil}}
%global __os_install_post %{{nil}}
%global _build_id_links none

%description
Exact local ALTRA native CPU development executable, no bundled model or release.

%prep
%build
%install
mkdir -p %{{buildroot}}
tar -xzf %{{SOURCE0}} -C %{{buildroot}}

%files
%defattr(-,root,root,-)
/usr/bin/altra
/{DOC}
%dir /usr/share/licenses/{NAME}
%license /usr/share/licenses/{NAME}/LICENSE
"""
    (proof/"altra.spec").write_text(content,encoding="ascii")
    for name in ["rpm_build_local.sh","rpm_consumer_local.sh"]:
        (proof/name).write_bytes((source/"tests"/name).read_bytes())
    inputs=[proof/n for n in ["payload.tar.gz","altra.spec","rpm_build_local.sh","rpm_consumer_local.sh"]]
    (proof/"INPUT-SHA256SUMS").write_text("".join(f"{sha(p)}  {p.name}\n" for p in inputs),encoding="ascii")
    for p in proof.iterdir():p.chmod(0o644)
    assert deb.read(binary,64*1024*1024)==bin_raw and deb.source_files(source)==(bound,lock,n)
    return {**meta,"payload_archive_sha256":sha(proof/"payload.tar.gz"),"spec_sha256":sha(proof/"altra.spec"),"payload_hashes":{k:h(v) for k,(v,_) in sorted(data.items())},"sums_sha256":h(sums)}
def verify(a):
    assert platform.system()=="Linux" and platform.machine()=="x86_64"
    if not a.static_only:
        assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="Linux"
        runner=Path(os.environ["RUNNER_TEMP"]).resolve()
        assert all(p.resolve().is_relative_to(runner) for p in [a.binary,a.tiny,a.output])
        assert sha(a.tiny)==SHA and stat.S_ISREG(a.tiny.lstat().st_mode) and a.tiny.stat().st_mode & stat.S_IROTH
    else:runner=None
    with tempfile.TemporaryDirectory(prefix="altra-rpm-proof-",dir=runner) as td:
        root=Path(td);proof=root/"proof";meta=prepare(a.source,a.binary,proof)
        second=prepare(a.source,a.binary,root/"again");assert meta==second
        assert (proof/"payload.tar.gz").read_bytes()==(root/"again"/"payload.tar.gz").read_bytes()
        result={"schema":1,"exact_payload_preparation":meta,"deterministic_payload_archive":True,"actual_rpmbuild":False,"actual_rpm_install":False}
        if a.static_only:return result
        cfg=root/"docker-config";cfg.mkdir(mode=0o700)
        env={k:v for k,v in os.environ.items() if k in ("PATH","LANG","LC_ALL","SYSTEMD_LOG_LEVEL")};env["DOCKER_CONFIG"]=str(cfg)
        def dock(*args,ok=True,timeout=120):return call(["docker",*args],env,ok=ok,timeout=timeout)
        dock("pull","--platform","linux/amd64",FEDORA_IMAGE,timeout=300)
        image=json.loads(dock("image","inspect",FEDORA_IMAGE).stdout)[0]
        assert image["Id"]==FEDORA_IMAGE_ID and image["Os"]=="linux" and image["Architecture"]=="amd64" and any(x.endswith("@"+FEDORA_IMAGE.split("@")[1]) for x in image["RepoDigests"])
        assert "DISTTAG=f44container" in image["Config"]["Env"]
        common=["run","-d","--platform","linux/amd64","--pull","never","--security-opt","no-new-privileges","--memory","2g","--cpus","2",
                "--mount",f"type=bind,source={proof},target=/proof,readonly"]
        builder=txt(dock(*common,"--network","bridge",FEDORA_IMAGE,"/bin/bash","-c","sleep infinity"))
        try:
            # Strict official Fedora signed package provisioning on a private
            # disposable builder; no host package installation, no secrets.
            provision=dock("exec",builder,"dnf","-y","--setopt=gpgcheck=1","--setopt=install_weak_deps=False","--disablerepo=*","--enablerepo=fedora","--enablerepo=updates","install",*DIRECT_TOOLS,timeout=360)
            dock("network","disconnect","bridge",builder)
            network=json.loads(dock("inspect",builder).stdout)[0]["NetworkSettings"]["Networks"];assert not network
            dock("exec",builder,"mkdir","-p","/tmp/altra-rpm-home")
            dock("exec",builder,"chown","65534:65534","/tmp/altra-rpm-home")
            built=dock("exec","--user","65534:65534",builder,"/bin/bash","/proof/rpm_build_local.sh",timeout=240)
            for name in ["unsigned.rpm","signed.rpm","local-proof.pub","fingerprint.txt","builder-inventory.txt","direct-tools.txt"]:
                dock("cp",f"{builder}:/tmp/altra-out/{name}",proof/name)
                assert (proof/name).is_file()
                (proof/name).chmod(0o644)
            output=txt(built);unsigned_sha=sha(proof/"unsigned.rpm");signed_sha=sha(proof/"signed.rpm");pub_sha=sha(proof/"local-proof.pub")
            assert "ALTRA_UNSIGNED_REPRODUCIBLE_SHA="+unsigned_sha in output and unsigned_sha!=signed_sha
            assert re.fullmatch(r"[A-F0-9]{40}",(proof/"fingerprint.txt").read_text().strip())
            direct=(proof/"direct-tools.txt").read_text().splitlines()
            assert direct==DIRECT_TOOLS,(direct,DIRECT_TOOLS)
            observed_inventory=(proof/"builder-inventory.txt").read_text().splitlines();assert len(observed_inventory)>len(DIRECT_TOOLS)
        finally:dock("rm","-f",builder)
        # Fresh original pinned image, not the provisioned builder. Only
        # read-only input mounts, no keyring or payload outside its rootfs.
        consumer=txt(dock(*common,"--network","none","--mount",f"type=bind,source={a.tiny.resolve()},target=/model.gguf,readonly",
                          "--env",f"ALTRA_SIGNED_SHA={signed_sha}","--env",f"ALTRA_UNSIGNED_SHA={unsigned_sha}",
                          "--env",f"ALTRA_PUB_SHA={pub_sha}","--env",f"ALTRA_MODEL_SHA={SHA}",
                          "--env",f"ALTRA_BINARY_SHA={meta['binary_sha256']}","--env",f"ALTRA_SUMS_SHA={meta['sums_sha256']}",
                          "--env","LC_ALL=C","--env","HOME=/tmp",FEDORA_IMAGE,"/bin/bash","-c","sleep infinity"))
        try:
            admitted=txt(dock("exec",consumer,"/bin/bash","/proof/rpm_consumer_local.sh","install",timeout=180))
            obs={k:v for k,v in (line.split("=",1) for line in admitted.splitlines() if line.startswith("ALTRA_"))}
            assert obs["ALTRA_RPM_IMAGE_SIGNATURE_POLICY"] in ("digest","signature","all") and obs["ALTRA_RPM_SIGNATURE_POLICY"]=="all" and obs["ALTRA_UNSIGNED_AND_UNKNOWN_KEY_REFUSED"]=="true" and obs["ALTRA_RPM_DUPLICATE_REFUSED"]=="true"
            assert obs["ALTRA_RPM_PACKAGE"]==f"{NAME}-{VERSION}.x86_64"
            libc=obs["ALTRA_RPM_GLIBC_RUNTIME"].split();assert libc[0]=="glibc" and tuple(map(int,libc[1].split(".")))>=tuple(map(int,meta["elf"]["required_libc6_minimum"].split(".")))
            def native(*args):return txt(dock("exec","--user","65534:65534",consumer,"/usr/bin/altra",*args))
            assert txt(dock("exec","--user","65534:65534",consumer,"id","-u"))=="65534"
            assert native("version")=="ALTRA 0.0.1 (development build)"
            doctor=json.loads(native("doctor","--json","--model","/model.gguf"));assert doctor["build"]["sha256"]==meta["binary_sha256"] and doctor["model"]["artifact"]["sha256"]==SHA and not doctor["model"]["loaded"]
            ids=list(map(int,native("run-ids","/model.gguf","8","1","9038","2501").split()));assert ids==IDS
            removed=txt(dock("exec",consumer,"/bin/bash","/proof/rpm_consumer_local.sh","remove"))
            assert "ALTRA_RPM_BASELINE_RESTORED=true" in removed
        finally:dock("rm","-f",consumer)
        assert sha(a.binary)==meta["binary_sha256"] and sha(a.tiny)==SHA and sha(proof/"signed.rpm")==signed_sha
        result.update(actual_rpmbuild=True,actual_rpm_install=True,actual_rpm_erase=True,unsigned_rpm_reproducible=True,
                      unsigned_rpm_sha256=unsigned_sha,signed_rpm_sha256=signed_sha,public_key_sha256=pub_sha,
                      pinned_image=FEDORA_IMAGE,image_id=FEDORA_IMAGE_ID,direct_provisioned_tools=direct,
                      observed_builder_package_inventory=observed_inventory,builder_transitives_pre_pinned=False,
                      builder_network_off_before_build=True,private_test_signing_only=True,private_key_exported=False,
                      actual_signature_enforcement=True,explicit_strict_signature_policy=True,image_default_signature_policy=obs["ALTRA_RPM_IMAGE_SIGNATURE_POLICY"],unsigned_and_unknown_key_refused=True,duplicate_install_refused=True,
                      installed_package_inventory_and_keyring_restored=True,actual_native_unprivileged_ids=ids,
                      consumer_observations=obs,model_and_binary_unchanged=True,consumer_network="none",no_host_package_changes=True,
                      publication=False,release=False,oldest_rhel_or_isa_qualified=False)
        return result
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",type=Path,required=True);p.add_argument("--binary",type=Path,required=True);p.add_argument("--tiny",type=Path);p.add_argument("--output",type=Path,required=True);p.add_argument("--static-only",action="store_true");a=p.parse_args()
    for k in ("source","binary","output"):setattr(a,k,getattr(a,k).resolve())
    assert a.static_only or a.tiny is not None
    r=verify(a)
    with a.output.open("x") as f:json.dump(r,f,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
