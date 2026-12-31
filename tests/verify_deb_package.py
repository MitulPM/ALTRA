#!/usr/bin/env python3
"""Actual rootless dpkg-deb extraction, ELF identity, reproducibility and native Tiny."""
import argparse,hashlib,io,json,os,pathlib,re,stat,subprocess,sys,tarfile,tempfile
from pathlib import Path,PurePosixPath

MODEL_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
IDS=[263,931,29892,727,471,263,2217,7826]
DOC="usr/share/doc/altra-dev"
ENV={"PATH":"/usr/bin:/bin","LC_ALL":"C"}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(args,env=ENV,timeout=60):
    p=subprocess.run(list(map(str,args)),capture_output=True,timeout=timeout,env=env)
    assert p.returncode==0,(args[0],p.returncode,p.stderr.decode(errors="replace"))
    return p.stdout
def exact_tar(raw):
    files={};seen=set()
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as t:
        for x in t:
            p=PurePosixPath(x.name); name=p.as_posix()
            assert not p.is_absolute() and ".." not in p.parts and not "\\" in name and name not in seen
            seen.add(name)
            assert x.uid==x.gid==0 and x.mtime==0 and x.mode in (0o644,0o755)
            if x.isdir():continue
            assert x.isfile() and x.size<=64*1024*1024
            f=t.extractfile(x); assert f; files[name]=f.read(); assert len(files[name])==x.size
    return files
def namespace_transaction(root,package,env,tiny,binsha):
    # Explicit opt-in: namespace root maps solely to current unprivileged
    # caller, no sudo, mount or host package database access.
    assert os.getuid()!=0 and os.getuid()==os.geteuid() and os.getgid()==os.getegid()
    prefix=["/usr/bin/unshare","--user","--map-root-user"]
    for name,real in (("uid",os.getuid()),("gid",os.getgid())):
        observed=call([*prefix,"/bin/cat","/proc/self/"+name+"_map"],env)
        assert [tuple(map(int,row.split())) for row in observed.decode().splitlines()]==[(0,real,1)]
    private=root/"namespace-transaction";admin=private/"var/lib/dpkg"
    admin.mkdir(parents=True);(admin/"info").mkdir();(admin/"updates").mkdir();(admin/"status").touch()
    status=admin/"status";log=root/"namespace-dpkg.log";hoststatus=Path("/var/lib/dpkg/status")
    before=sha(hoststatus) if hoststatus.is_file() else None
    cmd=[*prefix,"/usr/bin/dpkg","--root="+str(private),"--no-triggers","--log="+str(log)]
    helper_env={**env,"PATH":"/usr/sbin:/sbin:/usr/bin:/bin"}
    call([*cmd,"--unpack",package],helper_env)
    assert "Status: install ok unpacked" in status.read_text()
    exe=private/"usr/bin/altra";assert sha(exe)==binsha and exe.stat().st_uid==os.getuid()
    assert call([exe,"version"],env).decode().strip()=="ALTRA 0.0.1 (development build)"
    doctor=json.loads(call([exe,"doctor","--json"],env));assert doctor["build"]["sha256"]==binsha
    ids=list(map(int,call([exe,"run-ids",tiny,"8","1","9038","2501"],env,timeout=120).split()));assert ids==IDS
    # No simulated installed dependency record; empty private root refuses.
    q=subprocess.run([*cmd,"--configure","altra-dev"],capture_output=True,env=helper_env,timeout=60)
    assert q.returncode!=0 and b"Package libc6 is not installed" in q.stderr and "Status: install ok unpacked" in status.read_text(),(q.returncode,q.stderr,status.read_text())
    call([*cmd,"--remove","altra-dev"],helper_env)
    assert not exe.exists() and "Package: altra-dev" not in status.read_text()
    assert (sha(hoststatus) if hoststatus.is_file() else None)==before
    return {"status":"rootless-user-namespace-dpkg-unpack-native-execution-configure-refusal-remove",
            "namespace_uid_mapping":"0:"+str(os.getuid())+":1","namespace_gid_mapping":"0:"+str(os.getgid())+":1",
            "unpack_succeeded":True,"installed_payload_sha256":binsha,"native_ids":ids,"dependency_configuration_qualified":False,
            "configure_exit":q.returncode,"configure_refused_missing_libc6":True,"remove_succeeded":True,"host_dpkg_status_unchanged":True,
            "sudo_used":False,"system_install":False}
def verify(a):
    assert os.geteuid()!=0,"rootless witness required"
    assert sha(a.tiny)==MODEL_SHA; binsha=sha(a.binary);provsha=sha(a.provenance);logsha=sha(a.log)
    before={x:sha(x) for x in (a.tiny,a.binary,a.provenance,a.log)}
    base=[sys.executable,a.packager,"--source",a.source,"--binary",a.binary,"--binary-sha256",binsha,"--build-provenance",a.provenance,"--provenance-sha256",provsha,"--build-log",a.log]
    optimized=json.loads(a.provenance.read_text())["configuration"]["cpu_profile"]=="optimized"
    opt=["--allow-host-optimized"] if optimized else []
    with tempfile.TemporaryDirectory(prefix="altra-deb-proof-") as tmp:
        root=Path(tmp);home=root/"home";home.mkdir();cache=root/"cache";cache.mkdir();sentinel=cache/"owner-kept";sentinel.write_bytes(b"untouched cache")
        env={**ENV,"HOME":str(home),"XDG_CACHE_HOME":str(cache)}
        packages=[]; receipts=[]
        for n in ("one","two"):
            d=root/n; receipt=json.loads(call([*base,"--output-directory",d,*opt],env))
            p=d/receipt["archive"];assert p.is_file() and sha(p)==receipt["archive_sha256"]
            assert (d/(p.name+".sha256")).read_text().split()==[sha(p),p.name]
            assert json.loads((d/"PACKAGE-RECEIPT.json").read_text())==receipt
            packages.append(p);receipts.append(receipt)
        one,two=packages; receipt=receipts[0]
        assert one.read_bytes()==two.read_bytes() and receipts[0]==receipts[1]
        assert receipt["binary_sha256"]==binsha and receipt["build_provenance_sha256"]==provsha and receipt["build_log_sha256"]==logsha
        assert receipt["model_weights_bundled"] is False and receipt["signed"] is False and receipt["published"] is False
        control=exact_tar(call(["/usr/bin/dpkg-deb","--ctrl-tarfile",one]))
        assert set(control)=={"control","md5sums"},"unexpected maintainer scripts/control files"
        fields=dict((k,v) for k,v in re.findall(r"^(\S+): (.+)$",control["control"].decode(),re.M))
        assert fields["Package"]=="altra-dev" and fields["Version"]==receipt["version"] and fields["Architecture"]==receipt["architecture"]
        floor=receipt["runtime_contract"]["required_libc6_minimum"];assert fields["Depends"]==f"libc6 (>= {floor})"
        data=exact_tar(call(["/usr/bin/dpkg-deb","--fsys-tarfile",one],timeout=90))
        sums={}
        for row in data[DOC+"/SHA256SUMS"].decode().splitlines():
            h,k=row.split("  ",1);assert k not in sums;sums[k]=h
        assert set(data)==set(sums)|{DOC+"/SHA256SUMS"}
        assert all(hashlib.sha256(data[k]).hexdigest()==h for k,h in sums.items())
        md5s={}
        for row in control["md5sums"].decode().splitlines():
            h,k=row.split("  ",1); assert k not in md5s;md5s[k]=h
        assert set(md5s)==set(data) and all(hashlib.md5(data[k],usedforsecurity=False).hexdigest()==h for k,h in md5s.items())
        assert data["usr/bin/altra"]==a.binary.read_bytes() and data[DOC+"/BUILD-PROVENANCE.json"]==a.provenance.read_bytes()
        assert all(k=="usr/bin/altra" or k.startswith(DOC+"/") for k in data)
        assert not any(k.endswith((".gguf",".safetensors",".so",".py")) for k in data)
        install=root/"extracted"; install.mkdir()
        call(["/usr/bin/dpkg-deb","--extract",one,install],env)
        assert {p.relative_to(install).as_posix():p.read_bytes() for p in install.rglob("*") if p.is_file()}==data
        exe=install/"usr/bin/altra"; assert sha(exe)==binsha and exe.stat().st_mode&0o777==0o755
        assert call([exe,"version"],env).decode().strip()=="ALTRA 0.0.1 (development build)"
        doctor=json.loads(call([exe,"doctor","--json"],env));assert doctor["build"]["sha256"]==binsha and doctor["model"]["loaded"] is False
        tokens=list(map(int,call([exe,"run-ids",a.tiny,"8","1","9038","2501"],env,timeout=120).split()));assert tokens==IDS
        # Actual dpkg transaction in distinct private root, never use host
        # dpkg database, no package maintainer scripts and no triggers.
        dpkgroot=root/"transaction";admin=dpkgroot/"var/lib/dpkg";admin.mkdir(parents=True);(admin/"info").mkdir();(admin/"updates").mkdir();(admin/"status").touch();log=root/"dpkg.log"
        cmd=["/usr/bin/dpkg","--root="+str(dpkgroot),"--force-not-root","--no-triggers","--log="+str(log),"--unpack",one]
        p=subprocess.run(list(map(str,cmd)),capture_output=True,env={**env,"PATH":"/usr/sbin:/sbin:/usr/bin:/bin"},timeout=60)
        status=(admin/"status").read_text()
        if p.returncode==0:
            assert "Status: install ok unpacked" in status and sha(dpkgroot/"usr/bin/altra")==binsha
            transaction={"status":"unprivileged-private-root-unpacked-not-configured","exit":0,"dependency_configuration_qualified":False}
        else:
            # Root-owned package cannot silently be trusted/marked installed
            # after rootless ownership refusal; keep the actual failure visible.
            err=p.stderr.decode(errors="replace")
            assert "error setting ownership" in err and "Status: install ok not-installed" in status,(p.returncode,err,status)
            transaction={"status":"rootless-dpkg-ownership-refusal","exit":p.returncode,"dependency_configuration_qualified":False,"error":"error setting ownership; isolated status not-installed"}
        namespace=namespace_transaction(root,one,env,a.tiny,binsha) if a.user_namespace else None
        # Every failure must happen before any new output is created, except
        # the already-existing directory case (never overwrite).
        cases=[]
        def reject(name,args_new,out_name,override=None):
            dest=root/out_name
            q=subprocess.run(list(map(str,[*args_new,"--output-directory",dest,*((opt) if override is None else override)])),capture_output=True,env=env,timeout=30)
            assert q.returncode==2 and q.stderr.startswith(b"Debian candidate refused:"),(name,q.returncode,q.stderr)
            assert not dest.exists(),name;cases.append(name)
        bad_sha="0"*64
        def replace(flag,value):
            x=list(base);x[x.index(flag)+1]=value;return x
        reject("wrong-binary-digest",replace("--binary-sha256",bad_sha),"wrong-bin")
        reject("wrong-provenance-digest",replace("--provenance-sha256",bad_sha),"wrong-prov")
        badlog=root/"changed-log";badlog.write_bytes(a.log.read_bytes()+b"tamper")
        reject("changed-build-log",replace("--build-log",badlog),"wrong-log")
        alias=root/"binary-link";alias.symlink_to(a.binary)
        reject("symlink-binary",replace("--binary",alias),"linked")
        if optimized:reject("unacknowledged-host-optimized",base,"no-opt",override=[])
        q=subprocess.run(list(map(str,[*base,"--output-directory",one.parent,*opt])),capture_output=True,env=env,timeout=30)
        assert q.returncode==2 and sha(one)==receipt["archive_sha256"];cases.append("existing-output-no-overwrite")
        assert all(sha(x)==h for x,h in before.items()) and sentinel.read_bytes()==b"untouched cache"
        assert list(cache.iterdir())==[sentinel]
        return {"schema":1,"kind":"actual-rootless-debian-development-package","passed":True,"archive_sha256":sha(one),"archive_bytes":one.stat().st_size,"same_binary_package_byte_identical":True,
          "binary_sha256":binsha,"provenance_sha256":provsha,"source_manifest_sha256":receipt["source_manifest_sha256"],"target":receipt["target"],"package_fields":fields,"runtime_contract":receipt["runtime_contract"],
          "observed_host_glibc":call(["/usr/bin/getconf","GNU_LIBC_VERSION"]).decode().strip(),"actual_dpkg_version":call(["/usr/bin/dpkg","--version"]).decode().splitlines()[0],"actual_dpkg_deb_extraction":True,"isolated_dpkg_transaction":transaction,"user_namespace_dpkg_transaction":namespace,"payload_file_count":len(data),
          "exact_native_quality_ids":tokens,"model_sha256":MODEL_SHA,"doctor":{"build_sha256":doctor["build"]["sha256"],"host":doctor["host"],"opencl":doctor["opencl"]},"negative_cases":cases,"original_model_binary_provenance_and_cache_unchanged":True,
          "sudo_used":False,"system_install":False,"model_weights_bundled":False,"maintainer_scripts":False,"published":False,"signed":False}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("packager","source","binary","provenance","log","tiny","output"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--user-namespace",action="store_true",help="explicit private single-ID namespace package-manager transaction")
    a=p.parse_args()
    for k,v in vars(a).items():
        if isinstance(v,Path):setattr(a,k,v.absolute())
    r=verify(a)
    with a.output.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
