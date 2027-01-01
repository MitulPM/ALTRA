#!/usr/bin/env python3
"""Strictly hosted private WinGet candidate; never enable a trust setting."""
import argparse, contextlib, hashlib, http.server, json, os, platform, re, shutil, stat, subprocess, sys, tempfile, threading, uuid, zipfile
from pathlib import Path, PurePosixPath
from verify_scoop_local import FILES, IDS, SHA, TOP, sha, registry_environment

class Held(Exception): pass
def require(ok, reason):
    if not ok: raise Held(reason)

def trust_bits(doc):
    require(type(doc) is dict and doc.get("$schema")=="https://aka.ms/winget-settings-export.schema.json", "unrecognized-settings-schema")
    a=doc.get("adminSettings")
    require(type(a) is dict,"missing-admin-settings")
    names=("LocalManifestFiles","InstallerHashOverride","LocalArchiveMalwareScanOverride","BypassCertificatePinningForMicrosoftStore")
    require(all(type(a.get(k)) is bool for k in names),"unknown-admin-settings")
    return {k:a[k] for k in names}

def policy_ready(bits):
    require(bits["LocalManifestFiles"] is True,"LocalManifestFiles-disabled-requires-administrator")
    require(all(bits[k] is False for k in ("InstallerHashOverride","LocalArchiveMalwareScanOverride","BypassCertificatePinningForMicrosoftStore")),"unsafe-existing-trust-policy")
    return True

def manifest(id,name,alias,url,digest):
    require(re.fullmatch(r"MitulPM\.ALTRA\.LocalProof\.[a-f0-9]{16}",id) is not None,"invalid-private-id")
    require(name=="ALTRA private qualification "+id.rsplit(".",1)[-1],"invalid-private-name")
    require(alias=="altra-proof-"+id.rsplit(".",1)[-1],"invalid-private-alias")
    require(re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}/[a-f0-9]{32}/altra\.zip",url) is not None,"not-private-loopback-url")
    require(re.fullmatch("[a-f0-9]{64}",digest) is not None,"invalid-archive-digest")
    # 1.6 singleton schema admits HTTP(S) installer URLs. Only literal local
    # loopback and independently pinned digest; no public URL or TLS bypass.
    return f"""# yaml-language-server: $schema=https://aka.ms/winget-manifest.singleton.1.6.0.schema.json
PackageIdentifier: {id}
PackageVersion: 0.0.1
PackageLocale: en-US
Publisher: MitulPM
PackageName: {name}
License: Apache-2.0
ShortDescription: Disposable exact local ALTRA development archive
InstallerType: zip
NestedInstallerType: portable
NestedInstallerFiles:
- RelativeFilePath: {TOP}/bin/altra.exe
  PortableCommandAlias: {alias}
Scope: user
ElevationRequirement: elevationProhibited
Installers:
- Architecture: x64
  InstallerUrl: {url}
  InstallerSha256: {digest}
ManifestType: singleton
ManifestVersion: 1.6.0
"""

def verify_archive(archive,binary):
    actual=sha(archive)
    require(archive.with_name(archive.name+".sha256").read_text().split()==[actual,archive.name],"archive-sidecar-mismatch")
    content={}
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            p=PurePosixPath(info.filename)
            require(not p.is_absolute() and len(p.parts)>=2 and p.parts[0]==TOP and ".." not in p.parts and "\\" not in info.filename and stat.S_ISREG(info.external_attr>>16) and 0<info.file_size<64*1024*1024,"unsafe-archive-member")
            rel=PurePosixPath(*p.parts[1:]).as_posix()
            require(rel not in content,"duplicate-archive-member")
            content[rel]=hashlib.sha256(z.read(info)).hexdigest()
        require(set(content)==FILES and content["bin/altra.exe"]==sha(binary),"publisher-payload-mismatch")
        raw=z.read(TOP+"/BUILD-METADATA.json");meta=json.loads(raw)
        require(meta["schema"]==1 and meta["target"]=="windows-x64" and meta["binary_sha256"]==sha(binary) and meta["source_manifest_sha256"]==content["SOURCE-SHA256SUMS"] and not meta["model_weights_bundled"] and not meta["publication"],"publisher-metadata-mismatch")
        checks={line.split("  ",1)[1]:line.split("  ",1)[0] for line in z.read(TOP+"/SHA256SUMS").decode("utf8").splitlines()}
        require(checks=={k:v for k,v in content.items() if k!="SHA256SUMS"},"publisher-payload-checksums-mismatch")
    return actual,content

@contextlib.contextmanager
def loopback_archive(raw):
    token=uuid.uuid4().hex;path="/"+token+"/altra.zip";requests=[]
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def handle_request(self,head):
            if self.path!=path or self.client_address[0]!="127.0.0.1":
                self.send_error(404);return
            self.send_response(200);self.send_header("Content-Type","application/zip");self.send_header("Content-Length",str(len(raw)));self.end_headers()
            if not head:self.wfile.write(raw);requests.append(len(raw))
        def do_GET(self):self.handle_request(False)
        def do_HEAD(self):self.handle_request(True)
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield f"http://127.0.0.1:{server.server_port}{path}",requests
        finally:server.shutdown();thread.join(timeout=5)

def arp():
    import winreg as w
    out={}
    for scope,hive,view in (("user",w.HKEY_CURRENT_USER,w.KEY_WOW64_64KEY),("machine64",w.HKEY_LOCAL_MACHINE,w.KEY_WOW64_64KEY),("machine32",w.HKEY_LOCAL_MACHINE,w.KEY_WOW64_32KEY)):
        try:root=w.OpenKey(hive,r"Software\Microsoft\Windows\CurrentVersion\Uninstall",0,w.KEY_READ|view)
        except FileNotFoundError:continue
        with root:
            for i in range(w.QueryInfoKey(root)[0]):
                name=w.EnumKey(root,i)
                with w.OpenKey(root,name,0,w.KEY_READ|view) as key:
                    values={}
                    for k in range(w.QueryInfoKey(key)[1]):
                        label,v,t=w.EnumValue(key,k);values[label]=(v,t)
                    out[(scope,name)]=values
    return out

def is_under_owned(path,own):
    # No junction/reparse traversal into another package.
    if path.is_symlink() or not path.is_dir() or getattr(path.lstat(),"st_file_attributes",0)&0x400:return False
    resolved=path.resolve()
    return resolved==own.resolve() and path.absolute()==own.absolute()

def verify(a,evidence):
    require(platform.system()=="Windows" and platform.machine()=="AMD64" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="Windows" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","not-disposable-github-hosted-windows-x64")
    runner=Path(os.environ["RUNNER_TEMP"]).resolve()
    require(all(p.resolve().is_relative_to(runner) for p in (a.binary,a.model,a.output)),"paths-not-private-runner-temp")
    require(a.packager.resolve()==Path(__file__).resolve().parents[1]/"scripts"/"package-portable.py","unexpected-publisher-packager")
    require(a.binary.is_file() and sha(a.model)==SHA,"unexpected-source-model")
    binary_sha=sha(a.binary);evidence.update(binary_sha256=binary_sha,model_sha256=SHA)
    winget=shutil.which("winget")
    require(winget is not None,"WinGet-not-preinstalled-no-bootstrap")
    def cmd(*args,timeout=90):
        return subprocess.run([str(winget),*map(str,args)],capture_output=True,timeout=timeout)
    def read_settings():
        r=cmd("settings","export")
        require(r.returncode==0,"settings-export-refused")
        return trust_bits(json.loads(r.stdout.decode("utf-8-sig")))
    v=cmd("--version")
    require(v.returncode==0 and re.fullmatch(rb"v[0-9]+\.[0-9]+\.[0-9]+(?:[-+.][0-9A-Za-z.]+)?",v.stdout.strip()) is not None,"manager-version-unrecognized")
    evidence["winget_version"]=v.stdout.decode().strip()
    settings=read_settings();evidence["observed_admin_settings"]=settings
    policy_ready(settings)
    # Built-in App Installer provenance only. No package bootstrap or repair.
    prov=subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",
        "Get-AppxPackage -Name Microsoft.DesktopAppInstaller | Select-Object PackageFamilyName,Publisher,SignatureKind | ConvertTo-Json -Compress"],capture_output=True,timeout=30)
    require(prov.returncode==0 and prov.stdout.strip(),"AppInstaller-provenance-unavailable")
    pd=json.loads(prov.stdout.decode("utf-8-sig"))
    require(type(pd) is dict and pd.get("PackageFamilyName")=="Microsoft.DesktopAppInstaller_8wekyb3d8bbwe" and str(pd.get("Publisher","")).startswith("CN=Microsoft Corporation,") and pd.get("SignatureKind") in (3,4,"Store","System"),"AppInstaller-provenance-unrecognized")
    before=arp();env_before=registry_environment()
    nonce=uuid.uuid4().hex[:16];id="MitulPM.ALTRA.LocalProof."+nonce;name="ALTRA private qualification "+nonce;alias="altra-proof-"+nonce
    require(not any(id.lower() in k[1].lower() or nonce in repr(v) for k,v in before.items()),"package-identity-already-present")
    evidence["package_identifier"]=id
    with tempfile.TemporaryDirectory(prefix="altra-winget-proof-",dir=runner) as tmp:
        root=Path(tmp);out=root/"archive";install=root/"install";md=root/"package.yaml"
        sentinel=root/"owner-sentinel";sentinel.write_bytes(b"retain exact disposable sentinel")
        p=subprocess.run([sys.executable,str(a.packager),str(a.binary),str(out)],capture_output=True,timeout=90)
        require(p.returncode==0,"portable-publisher-packaging-failed")
        archive=out/(TOP+".zip");ash,content=verify_archive(archive,a.binary)
        evidence["archive_sha256"]=ash;evidence["verified_publisher_content"]=content
        raw=archive.read_bytes()
        require(hashlib.sha256(raw).hexdigest()==ash,"archive-mutated-before-serving")
        with loopback_archive(raw) as (url,requests):
            md.write_text(manifest(id,name,alias,url,ash),encoding="utf8")
            pinned=md.read_bytes()
            evidence["manifest_sha256"]=hashlib.sha256(pinned).hexdigest()
            validation=cmd("validate","--manifest",md,"--no-proxy")
            evidence["local_manifest_validation_exit"]=validation.returncode
            require(validation.returncode==0,"local-manifest-validation-refused")
            # Exact negative manifest before any affirmative install. A true
            # download and failure is mandatory; don't count policy refusals
            # as the archive-hash witness.
            bad=root/"bad.yaml"
            badid="MitulPM.ALTRA.LocalProof."+uuid.uuid4().hex[:16]
            badnonce=badid.rsplit(".",1)[-1]
            bad.write_text(manifest(badid,"ALTRA private qualification "+badnonce,"altra-proof-"+badnonce,url,"0"*64),encoding="utf8")
            common=["--scope","user","--silent","--disable-interactivity","--no-upgrade","--no-proxy"]
            neg=cmd("install","--manifest",bad,"--location",root/"bad-install",*common,timeout=180)
            evidence["checksum_negative_exit"]=neg.returncode
            # Winget APPINSTALLER_CLI_ERROR_INSTALLER_HASH_MISMATCH=0x8a150011.
            # Match the real code plus local bytes served and no installed inventory.
            require((neg.returncode & 0xffffffff)==0x8a150011 and requests and arp()==before and not (root/"bad-install").exists(),"negative-not-exact-hash-refusal")
            require(read_settings()==settings and registry_environment()==env_before and sha(archive)==ash and md.read_bytes()==pinned and not install.exists(),"changed-policy-or-input-before-install")
            positive=False;owned=False
            def owned_entry():
                current=arp();new={k:v for k,v in current.items() if k not in before}
                if not new:return False
                if len(new)!=1 or any(current.get(k)!=v for k,v in before.items()):return False
                k,v=next(iter(new.items()))
                loc=v.get("InstallLocation",("",None))[0]
                return k[0]=="user" and id.lower() in k[1].lower() and v.get("DisplayName",("",None))[0]==name and v.get("DisplayVersion",("",None))[0]=="0.0.1" and isinstance(loc,str) and is_under_owned(Path(loc),install)
            try:
                r=cmd("install","--manifest",md,"--location",install,*common,timeout=180)
                evidence["install_exit"]=r.returncode
                owned=owned_entry()
                require(r.returncode==0 and owned,"manager-install-or-isolation-refused")
                evidence["actual_winget_install"]=True
                require(len(requests)>=2,"installer-not-retrieved-from-only-local-archive")
                paths=list(install.rglob("*"))
                require(all(not p.is_symlink() and not (getattr(p.lstat(),"st_file_attributes",0)&0x400) for p in paths),"installed-payload-reparse-point")
                actual={p.relative_to(install).as_posix():sha(p) for p in paths if p.is_file()}
                expected={TOP+"/"+k:v for k,v in content.items()}
                require(actual==expected,"installed-full-payload-mismatch")
                exe=install/TOP/"bin"/"altra.exe"
                require(sha(exe)==binary_sha,"installed-binary-mismatch")
                d=subprocess.run([str(exe),"doctor","--json","--model",str(a.model)],capture_output=True,timeout=90)
                require(d.returncode==0,"native-doctor-failed")
                doctor=json.loads(d.stdout);require(doctor["build"]["sha256"]==binary_sha and doctor["model"]["artifact"]["sha256"]==SHA and not doctor["model"]["loaded"],"native-doctor-identity-mismatch")
                n=subprocess.run([str(exe),"run-ids",str(a.model),"8","1","9038","2501"],capture_output=True,timeout=90)
                require(n.returncode==0 and list(map(int,n.stdout.split()))==IDS,"native-tiny-output-mismatch")
                evidence["native_ids"]=IDS;positive=True
            finally:
                if owned_entry():
                    require(md.read_bytes()==pinned and read_settings()==settings,"manifest-or-settings-changed-before-uninstall")
                    u=cmd("uninstall","--manifest",md,"--scope","user","--silent","--disable-interactivity","--no-proxy",timeout=180)
                    evidence["uninstall_exit"]=u.returncode
                    require(u.returncode==0,"manager-uninstall-refused")
                    evidence["actual_winget_uninstall"]=True
            require(positive and arp()==before and registry_environment()==env_before and not install.exists(),"inventory-or-environment-not-restored")
            require(read_settings()==settings and sentinel.read_bytes()==b"retain exact disposable sentinel" and sha(archive)==ash and sha(a.binary)==binary_sha and sha(a.model)==SHA,"source-or-owner-data-changed")
            evidence.update({"qualified":True,"actual_winget_install":True,"actual_winget_uninstall":True,"inventory_restored":True,"exact_archive_hash_refusal":True,"native_output_verified":True,"settings_unchanged":True,"loopback_archive_transfers":requests})

def self_test():
    good={"$schema":"https://aka.ms/winget-settings-export.schema.json","adminSettings":{"LocalManifestFiles":True,"InstallerHashOverride":False,"LocalArchiveMalwareScanOverride":False,"BypassCertificatePinningForMicrosoftStore":False}}
    assert policy_ready(trust_bits(good))
    n=0
    for k in good["adminSettings"]:
        bad=json.loads(json.dumps(good));bad["adminSettings"][k]=not bad["adminSettings"][k]
        try:policy_ready(trust_bits(bad))
        except Held:n+=1
        else:raise AssertionError("unsafe policy admitted")
    try:trust_bits({"adminSettings":{}})
    except Held:n+=1
    else:raise AssertionError("unknown policy admitted")
    d="0123456789abcdef";id="MitulPM.ALTRA.LocalProof."+d;url="http://127.0.0.1:1234/"+("a"*32)+"/altra.zip"
    doc=manifest(id,"ALTRA private qualification "+d,"altra-proof-"+d,url,"1"*64)
    assert "ElevationRequirement: elevationProhibited" in doc and "Scope: user" in doc
    for u in ("https://example.com/file.zip","http://127.0.0.2:1234/"+("a"*32)+"/altra.zip","file:///C:/tmp/altra.zip"):
        try:manifest(id,"ALTRA private qualification "+d,"altra-proof-"+d,u,"1"*64)
        except Held:n+=1
        else:raise AssertionError("external package transport admitted")
    return {"synthetic_only":True,"policy_refusals":n,"actual_winget_install":False,"qualified":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    for k in ("packager","binary","model","output"):p.add_argument("--"+k,type=Path)
    a=p.parse_args()
    if a.self_test:print(json.dumps(self_test()));sys.exit(0)
    assert all(getattr(a,k) for k in ("packager","binary","model","output"))
    require(not a.output.exists(),"receipt-exists")
    result={"schema":1,"kind":"private-WinGet-local-qualification","qualified":False,"actual_winget_install":False,"actual_winget_uninstall":False,"settings_mutation_attempted":False,"trust_override_used":False,"public_submission":False,"source_or_admin_config_mutation_attempted":False}
    try:verify(a,result)
    except (Held,OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError,AssertionError) as e:result["held_reason"]=str(e)[:300]
    finally:
        a.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8");print(json.dumps(result))
    raise SystemExit(0 if result["qualified"] else 2)
