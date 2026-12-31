#!/usr/bin/env python3
"""Hosted-only disposable Scoop install, without public bucket or PATH changes."""
import argparse, shutil, hashlib, json, os, platform, re, stat, struct, subprocess, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath
SCOOP_COMMIT="b588a06e41d920d2123ec70aee682bae14935939"
SCOOP_REPO="https://github.com/ScoopInstaller/Scoop.git"
SCOOP_SUBJECT="chore(release): Bump to version 0.5.3 (resync) (#6436)"
SCOOP_RELEASE_BANNER="v0.5.3 - Released at 2025-08-11"
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
NAME="altra-local-dev-proof";BAD="altra-local-bad-proof";VERSION="0.0.1"
IDS=[263,931,29892,727,471,263,2217,7826]
TOP="altra-0.0.1-dev-windows-x64"
FILES={"bin/altra.exe","LICENSE","NOTICE","IMPLEMENTATION.md","SOURCE-SHA256SUMS","BUILD-METADATA.json","SHA256SUMS",
       "licenses/llama.cpp-MIT.txt","licenses/BLOOD-MIT.txt","licenses/BLOOD-THIRD-PARTY-NOTICES.md",
       "licenses/BLOOD-UNICODE-LICENSE.txt","licenses/Arm-Optimized-Routines-LICENSE.txt"}
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(args,env,timeout=180,success=True,cwd=None):
    r=subprocess.run(list(map(str,args)),env=env,capture_output=True,timeout=timeout,cwd=cwd)
    if success:assert r.returncode==0,(str(args[0]),r.returncode,(r.stdout+r.stderr).decode(errors="replace")[-2400:])
    return r
def txt(r):return r.stdout.decode("utf-8",errors="strict").strip()
def pe_metadata(raw):
    """Read declared PE32+ x64 metadata/imports, not oldest-host qualification."""
    def u16(i):return struct.unpack_from("<H",raw,i)[0]
    def u32(i):return struct.unpack_from("<I",raw,i)[0]
    assert len(raw)>=0x40 and raw[:2]==b"MZ"
    pe=u32(0x3c);assert 0x40<=pe<=len(raw)-24 and raw[pe:pe+4]==b"PE\0\0"
    assert u16(pe+4)==0x8664
    n=u16(pe+6);opt=pe+24;size=u16(pe+20);assert 0<n<=96 and size>=240 and opt+size+n*40<=len(raw)
    assert u16(opt)==0x20b and u16(opt+68)==3 # PE32+, Windows console
    osver=(u16(opt+40),u16(opt+42));subver=(u16(opt+48),u16(opt+50))
    dirs=u32(opt+108);assert 2<=dirs<=16
    sections=[]
    for i in range(n):
        p=opt+size+i*40;vsize,va,rawsize,rawptr=struct.unpack_from("<IIII",raw,p+8)
        if rawsize:
            assert rawptr+rawsize<=len(raw);sections.append((va,rawsize,rawptr))
    def offset(rva,count=1):
        hit=[p+rva-va for va,sz,p in sections if va<=rva and rva-va+count<=sz]
        assert len(hit)==1,"import RVA outside unique file-backed section"
        return hit[0]
    rva,sz=struct.unpack_from("<II",raw,opt+112+8);assert rva and 20<=sz<=1024*1024
    dlls=[];terminated=False
    for i in range(min(sz//20,4096)):
        desc=struct.unpack_from("<IIIII",raw,offset(rva+20*i,20))
        if not any(desc):terminated=True;break
        name=offset(desc[3]);end=raw.find(b"\0",name,min(name+256,len(raw)))
        assert end>name and offset(desc[3],end-name+1)==name
        dll=raw[name:end].decode("ascii");assert dll.lower().endswith(".dll") and all(c.isalnum() or c in "._-" for c in dll)
        dlls.append(dll)
    assert terminated and dlls and len({d.lower() for d in dlls})==len(dlls)
    delay=dirs>13 and any(struct.unpack_from("<II",raw,opt+112+13*8))
    return dict(machine="AMD64",pe_format="PE32+",subsystem="Windows console",
        declared_os_version=list(osver),declared_subsystem_version=list(subver),
        static_import_dlls=dlls,delay_import_directory_present=delay,
        oldest_os_or_driver_execution_qualified=False)
def verified_version_banner(banner,head,subject):
    # The official v0.5.3 CLI deliberately emits a commit banner for some
    # Git checkouts, and a changelog release banner for others. Neither
    # string alone authenticates Scoop: fully pinned HEAD remains mandatory.
    assert head==SCOOP_COMMIT and subject==SCOOP_SUBJECT
    m=re.fullmatch(r"Current Scoop version:\s+(.+)",banner.strip())
    assert m,m
    value=m.group(1)
    if value==SCOOP_RELEASE_BANNER:return "pinned-release-banner"
    commit=re.fullmatch(r"([0-9a-f]{7,40}) (.+)",value)
    assert commit and head.startswith(commit.group(1)) and commit.group(2)==subject,(banner,head)
    return "pinned-commit-banner"
def self_test():
    raw=bytearray(0x600);raw[:2]=b"MZ";struct.pack_into("<I",raw,0x3c,0x80)
    raw[0x80:0x84]=b"PE\0\0";struct.pack_into("<HH",raw,0x84,0x8664,1);struct.pack_into("<H",raw,0x94,240)
    opt=0x98;struct.pack_into("<H",raw,opt,0x20b);struct.pack_into("<HH",raw,opt+40,6,0);struct.pack_into("<HH",raw,opt+48,6,0)
    struct.pack_into("<H",raw,opt+68,3);struct.pack_into("<I",raw,opt+108,16);struct.pack_into("<II",raw,opt+120,0x1000,40)
    struct.pack_into("<IIII",raw,opt+240+8,0x200,0x1000,0x200,0x400)
    struct.pack_into("<IIIII",raw,0x400,0x1060,0,0,0x1040,0x1070);raw[0x440:0x44d]=b"kernel32.dll\0"
    r=pe_metadata(bytes(raw));assert r["static_import_dlls"]==["kernel32.dll"] and r["declared_os_version"]==[6,0]
    denials=0
    for pos,value in [(0x84,b"\x4c\x01"),(opt,b"\x0b\x01"),(0x40c,struct.pack("<I",0x999999)),(opt+120,bytes(8))]:
        x=raw.copy();x[pos:pos+len(value)]=value
        try:pe_metadata(bytes(x))
        except (AssertionError,struct.error,UnicodeError):denials+=1
        else:raise AssertionError("invalid PE accepted")
    observed="Current Scoop version:\nb588a06 "+SCOOP_SUBJECT
    assert verified_version_banner(observed,SCOOP_COMMIT,SCOOP_SUBJECT)=="pinned-commit-banner"
    assert verified_version_banner("Current Scoop version:\n"+SCOOP_RELEASE_BANNER,SCOOP_COMMIT,SCOOP_SUBJECT)=="pinned-release-banner"
    bad_banners=[
        (observed.replace("b588a06","0000000"),SCOOP_COMMIT,SCOOP_SUBJECT),
        (observed,"0"*40,SCOOP_SUBJECT),
        (observed,SCOOP_COMMIT,"unreviewed"),
        (observed+"\nextra output",SCOOP_COMMIT,SCOOP_SUBJECT),
        ("Current Scoop version: v0.5.3 - Released at 2025-08-12",SCOOP_COMMIT,SCOOP_SUBJECT),
        ("v0.5.3",SCOOP_COMMIT,SCOOP_SUBJECT),
    ]
    for banner,head,subject in bad_banners:
        try:verified_version_banner(banner,head,subject)
        except AssertionError:pass
        else:raise AssertionError("invalid Scoop identity banner accepted")
    return {"schema":1,"static_pe_parser_cases":1,"invalid_pe_refusals":denials,"synthetic_only":True,"scoop_installed":False,"pinned_banner_variants":2,"invalid_banner_refusals":len(bad_banners)}
def registry_environment():
    # Compare in memory only; never record private registry values in receipt.
    import winreg
    results=[]
    for hive,path in [(winreg.HKEY_CURRENT_USER,r"Environment"),(winreg.HKEY_LOCAL_MACHINE,r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")]:
        with winreg.OpenKey(hive,path,0,winreg.KEY_READ) as key:
            values={}
            for i in range(winreg.QueryInfoKey(key)[1]):
                k,v,t=winreg.EnumValue(key,i);values[k]=(v,t)
            results.append(values)
    return results
def manifest(path,archive,checksum):
    assert archive.is_file() and len(checksum)==64 and all(c in "0123456789abcdef" for c in checksum)
    uri=archive.resolve().as_uri();assert uri.startswith("file:///") and "#" not in uri
    # Omit bin/env_add_path/env_set/installer/hooks deliberately: Scoop's
    # shim integration writes persistent PATH. Test exact direct package.
    data={"version":VERSION,"description":"ALTRA private local native development qualification",
          "homepage":"https://github.com/MitulPM/ALTRA","license":"Apache-2.0",
          "architecture":{"64bit":{"url":uri,"hash":checksum,"extract_dir":TOP}}}
    path.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8");return data
def verify(a):
    assert platform.system()=="Windows" and platform.machine()=="AMD64" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="Windows"
    runner=Path(os.environ["RUNNER_TEMP"]).resolve()
    assert all(p.resolve().is_relative_to(runner) for p in (a.binary,a.model,a.output))
    assert sha(a.model)==SHA and a.binary.is_file() and not a.output.exists()
    binary_sha=sha(a.binary);before_registry=registry_environment();before_env=dict(os.environ)
    with tempfile.TemporaryDirectory(prefix="altra-scoop-proof-",dir=runner) as tmp:
        root=Path(tmp);scoop=root/"scoop";src=scoop/"apps"/"scoop"/"current";src.mkdir(parents=True)
        owner=root/"owner-data";owner.mkdir();sentinel=owner/"retain.txt";sentinel.write_bytes(b"retain exact owner data")
        hooks=root/"empty-hooks";hooks.mkdir()
        for directory in (scoop/"buckets",scoop/"cache",scoop/"shims",root/"global",root/"config",root/"home",root/"appdata",root/"localappdata"):directory.mkdir(parents=True,exist_ok=False)
        allowed=("SYSTEMROOT","WINDIR","COMSPEC","PATH","PATHEXT","PSMODULEPATH","PROCESSOR_ARCHITECTURE","PROCESSOR_IDENTIFIER","NUMBER_OF_PROCESSORS","SYSTEMDRIVE","PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMDATA","OS","CI","GITHUB_ACTIONS","RUNNER_OS","RUNNER_TEMP")
        env={k:v for k,v in os.environ.items() if k.upper() in allowed}
        env.update({"SCOOP":str(scoop),"SCOOP_GLOBAL":str(root/"global"),"SCOOP_CACHE":str(scoop/"cache"),"XDG_CONFIG_HOME":str(root/"config"),
             "HOME":str(root/"home"),"USERPROFILE":str(root/"home"),"APPDATA":str(root/"appdata"),"LOCALAPPDATA":str(root/"localappdata"),
             "TEMP":str(root),"TMP":str(root),"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"NUL","GIT_TERMINAL_PROMPT":"0"})
        git=["git","-c","credential.helper=","-c","core.autocrlf=false","-c",f"core.hooksPath={hooks}"]
        call([*git,"init",src],env);call([*git,"-C",src,"fetch","--depth=1","--no-tags",SCOOP_REPO,SCOOP_COMMIT],env,timeout=120)
        call([*git,"-C",src,"checkout","--detach","FETCH_HEAD"],env)
        checkout_head=txt(call([*git,"-C",src,"rev-parse","HEAD"],env));assert checkout_head==SCOOP_COMMIT
        checkout_subject=txt(call([*git,"-C",src,"show","-s","--format=%s","HEAD"],env));assert checkout_subject==SCOOP_SUBJECT
        config_dir=root/"config"/"scoop";config_dir.mkdir()
        (config_dir/"config.json").write_text(json.dumps({"root_path":str(scoop),"global_path":str(root/"global"),"cache_path":str(scoop/"cache"),
             "aria2_enabled":False,"use_external_7zip":False,"use_sqlite_cache":False,"no_junction":True,"show_manifest":False}),encoding="utf-8")
        prefix=["pwsh","-NoLogo","-NoProfile","-NonInteractive","-File",str(src/"bin"/"scoop.ps1")]
        def manager(*args,success=True,timeout=180):return call([*prefix,*args],env,success=success,timeout=timeout,cwd=root)
        version=txt(manager("--version"));banner_kind=verified_version_banner(version,checkout_head,checkout_subject)
        assert not list((scoop/"buckets").iterdir()) and not list((scoop/"shims").iterdir())
        archive_dir=root/"archive"
        call([sys.executable,a.packager,a.binary,archive_dir],env)
        archives=list(archive_dir.glob("*.zip"));assert len(archives)==1;archive=archives[0];archsha=sha(archive)
        assert (archive_dir/(archive.name+".sha256")).read_text().split()==[archsha,archive.name]
        contents={}
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                path=PurePosixPath(item.filename);assert not path.is_absolute() and len(path.parts)>=2 and path.parts[0]==TOP and ".." not in path.parts and "\\" not in item.filename
                assert stat.S_ISREG(item.external_attr>>16) and item.file_size<64*1024*1024
                rel=PurePosixPath(*path.parts[1:]).as_posix();assert rel not in contents
                contents[rel]=hashlib.sha256(z.read(item)).hexdigest()
        assert set(contents)==FILES and contents["bin/altra.exe"]==binary_sha
        md=root/(NAME+".json");bad=root/(BAD+".json")
        bad_manifest=manifest(bad,archive,"0"*64)
        # Exact pinned Scoop core cache_path: app#version#sha256(url)[:7].zip.
        # Seed only the known local archive, retaining Scoop's real hash check.
        def seed_cache(name,record):
            url=record["architecture"]["64bit"]["url"]
            cache=scoop/"cache"/f"{name}#{VERSION}#{hashlib.sha256(url.encode('utf-8')).hexdigest()[:7]}.zip"
            assert not cache.exists();shutil.copyfile(archive,cache);assert sha(cache)==archsha
            return cache
        bad_cache=seed_cache(BAD,bad_manifest)
        refusal=manager("install",bad,"--no-update-scoop","--independent","--arch","64bit",success=False)
        refusal_log=(refusal.stdout+refusal.stderr).decode(errors="replace").lower()
        # Pinned Scoop's outer script loses its subcommand's exit code
        # in pwsh -File (observed status 0 on this real checksum failure).
        # Require its exact refusal diagnostic AND independent absence of
        # installed state and deletion of the rejected archive, not status.
        assert "hash check failed" in refusal_log and re.search(r"expected:\s*"+("0"*64)+r"\b",refusal_log) and re.search(r"actual:\s*"+archsha+r"\b",refusal_log),(refusal.returncode,refusal_log[-3000:])
        assert not bad_cache.exists() # pinned downloader deletes rejected cached file
        assert not (scoop/"apps"/BAD/VERSION/"install.json").exists() and not (scoop/"apps"/BAD/VERSION/"bin"/"altra.exe").exists()
        failed_listing=txt(manager("list"))
        # Pinned list.ps1 explicitly retains failed installs in its table
        # with Info="Install failed"; do not misclassify as installed.
        assert BAD in failed_listing and "Install failed" in failed_listing,failed_listing
        manager("uninstall",BAD)
        assert not (scoop/"apps"/BAD).exists() and BAD not in txt(manager("list"))
        assert sha(archive)==archsha
        wanted=manifest(md,archive,archsha)
        seed_cache(NAME,wanted)
        app=scoop/"apps"/NAME;assert not app.exists()
        try:
            manager("install",md,"--no-update-scoop","--independent","--arch","64bit")
            installed=Path(txt(manager("prefix",NAME))).resolve();assert installed== (app/VERSION).resolve()
            assert NAME in txt(manager("list")) and (installed/"manifest.json").is_file() and (installed/"install.json").is_file()
            recorded=json.loads((installed/"manifest.json").read_text(encoding="utf-8-sig"));assert recorded==wanted
            install=json.loads((installed/"install.json").read_text(encoding="utf-8-sig"));assert str(install["architecture"])=="64bit" and not install.get("bucket")
            actual={p.relative_to(installed).as_posix():sha(p) for p in installed.rglob("*") if p.is_file() and p.name not in ("manifest.json","install.json")}
            assert actual==contents;exe=installed/"bin"/"altra.exe";assert sha(exe)==binary_sha
            floor=pe_metadata(exe.read_bytes());host=sys.getwindowsversion();observed=(host.major,host.minor)
            assert observed>=tuple(floor["declared_os_version"]) and observed>=tuple(floor["declared_subsystem_version"])
            floor.update(observed_host_version=[host.major,host.minor,host.build],actual_host_cpu_execution=True)
            assert txt(call([exe,"version"],env))=="ALTRA 0.0.1 (development build)"
            doctor=json.loads(txt(call([exe,"doctor","--json","--model",a.model],env)));assert doctor["build"]["sha256"]==binary_sha and doctor["model"]["artifact"]["sha256"]==SHA and not doctor["model"]["loaded"]
            ids=list(map(int,call([exe,"run-ids",a.model,8,1,9038,2501],env).stdout.split()));assert ids==IDS
            receipt_sha=sha(installed/"install.json")
        finally:
            if (app/VERSION/"install.json").is_file():manager("uninstall",NAME)
        assert not app.exists() and NAME not in txt(manager("list"))
        missing=manager("prefix",NAME,success=False)
        assert f"could not find app path for '{NAME}'" in (missing.stdout+missing.stderr).decode(errors="replace").lower()
        assert not list((scoop/"buckets").iterdir()) and not list((scoop/"shims").iterdir()) and not list((root/"global").iterdir())
        assert registry_environment()==before_registry and dict(os.environ)==before_env
        assert txt(call([*git,"-C",src,"rev-parse","HEAD"],env))==SCOOP_COMMIT and not txt(call([*git,"-C",src,"status","--porcelain"],env))
        assert sha(a.binary)==binary_sha and sha(a.model)==SHA and sentinel.read_bytes()==b"retain exact owner data" and list(owner.iterdir())==[sentinel]
        return dict(schema=1,kind="actual-local-scoop-native-package",passed=True,scoop_source_commit=SCOOP_COMMIT,
                    scoop_version_banner_kind=banner_kind,scoop_release_tag="v0.5.3",
                    runner="GitHub-hosted Windows x64",binary_sha256=binary_sha,archive_sha256=archsha,model_sha256=SHA,
                    runtime_floor=floor,installed_payload_hashes=contents,install_receipt_sha256=receipt_sha,native_ids=ids,
                    wrong_archive_digest_refused=True,wrong_digest_cli_exit_status=refusal.returncode,failed_install_record_reported_and_removed=True,missing_prefix_cli_exit_status=missing.returncode,actual_scoop_install=True,actual_scoop_uninstall=True,empty_buckets=True,
                    no_shim_or_path_registration=True,user_machine_environment_unchanged=True,original_inputs_unchanged=True,
                    owner_sentinel_unchanged=True,sudo_used=False,global_install=False,public_bucket=False,published=False)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    for name in ("packager","binary","model","output"):p.add_argument("--"+name,type=Path)
    a=p.parse_args()
    if a.self_test:print(json.dumps(self_test(),sort_keys=True));sys.exit(0)
    assert all(getattr(a,n) for n in ("packager","binary","model","output"))
    a.packager=a.packager.resolve();a.binary=a.binary.resolve();a.model=a.model.resolve();a.output=a.output.resolve()
    r=verify(a)
    with a.output.open("x") as f:json.dump(r,f,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
