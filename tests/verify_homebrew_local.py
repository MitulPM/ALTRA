#!/usr/bin/env python3
"""Exact local Homebrew keg install on disposable hosted macOS only; no publication."""
import argparse, time, hashlib, json, os, platform, re, stat, subprocess, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
IDS=[263,931,29892,727,471,263,2217,7826]
NAME="altra-local-dev-proof"
BREW="/opt/homebrew/bin/brew"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(args,env,timeout=120,success=True):
    p=subprocess.run(list(map(str,args)),env=env,capture_output=True,timeout=timeout)
    if success:assert p.returncode==0,(str(args[0]),p.returncode,(p.stdout+p.stderr).decode(errors="replace")[-2000:])
    return p
def text(args,env):return call(args,env).stdout.decode().strip()
def macho_floor(exe,env):
    load=text(["/usr/bin/otool","-l",exe],env)
    # Do not infer a minimum OS from the host version. Capture the
    # exact binary Mach-O version command and dynamically linked paths.
    blocks=re.split(r"(?m)^Load command \d+\s*$",load)[1:]
    floors=[]
    for b in blocks:
        if re.search(r"(?m)^\s*cmd LC_BUILD_VERSION\s*$",b):
            v=re.search(r"(?m)^\s*minos (\d+(?:\.\d+){1,2})\s*$",b)
            assert v;floors.append(v.group(1))
        elif re.search(r"(?m)^\s*cmd LC_VERSION_MIN_MACOSX\s*$",b):
            v=re.search(r"(?m)^\s*version (\d+(?:\.\d+){1,2})\s*$",b)
            assert v;floors.append(v.group(1))
    assert len(floors)==1,"exact single Mach-O deployment minimum expected"
    dylibs=[]
    for line in text(["/usr/bin/otool","-L",exe],env).splitlines()[1:]:
        m=re.fullmatch(r"\s*(.+) \(compatibility version [^,]+, current version [^)]+\)\s*",line)
        assert m;dylibs.append(m.group(1))
    assert dylibs and all(x.startswith(("/usr/lib/","/System/Library/")) for x in dylibs)
    host=text(["/usr/bin/sw_vers","-productVersion"],env)
    version=lambda x:tuple(map(int,x.split(".")))+tuple([0]*(3-len(x.split("."))))
    assert version(host)>=version(floors[0])
    return {"mach_o_declared_minimum_macos":floors[0],"observed_host_macos":host,"macho_required_dylibs":dylibs,
            "deployment_minimum_independently_executed":False,"actual_host_cpu_execution":True}
def formula(path,archive,digest):
    # Archive URI based on a locally-generated private path, not a remote tap.
    assert archive.resolve().is_file() and len(digest)==64 and all(c in "0123456789abcdef" for c in digest)
    uri=archive.resolve().as_uri();assert uri.startswith("file:///") and all(c not in uri for c in ('"','\\','\n','\r','#'))
    body=f"""class AltraLocalDevProof < Formula
  desc "Temporary ALTRA local native development proof"
  homepage "https://github.com/MitulPM/ALTRA"
  url "{uri}"
  version "0.0.1"
  sha256 "{digest}"
  license "Apache-2.0"
  keg_only "local development qualification; avoid global links"
  depends_on :macos
  depends_on arch: :arm64
  def install
    bin.install "bin/altra"
    pkgshare.install "LICENSE", "NOTICE", "IMPLEMENTATION.md", "SOURCE-SHA256SUMS",
                     "BUILD-METADATA.json", "SHA256SUMS", "licenses"
  end
  test do
    assert_equal "ALTRA 0.0.1 (development build)", shell_output("#{{bin}}/altra version").strip
  end
end
"""
    path.write_text(body,encoding="ascii")
def checksum_refusal(returncode,output,archive_sha):
    # Require both exact digests and the manager's specific mismatch
    # diagnostic, including the current Homebrew wording.
    output=re.sub(r"\x1b\[[0-9;]*[A-Za-z]","",output).lower()
    if returncode==0:return False
    if "sha256 mismatch" in output:
        return ("0"*64 in output and archive_sha in output)
    return bool(re.search(r"reports different checksum:\s*"+("0"*64)+r"\b",output)
                and re.search(r"sha-256 checksum of downloaded file:\s*"+archive_sha+r"\b",output))

def native_admission_floor(model_bytes):
    # Exact ordinary run-ids reservation in main.reference_run/session.open:
    # mapped artifact + 16 MiB workspace + unchanged 256 MiB headroom.
    return model_bytes+16*1024**2+256*1024**2
def wait_native(exe,model,native,attempts,deadline_seconds=180):
    floor=native_admission_floor(model.stat().st_size)
    until=time.monotonic()+deadline_seconds
    while True:
        pressure=json.loads(text([exe,"host-memory-probe"],native))
        assert pressure["status"]=="observed" and pressure["runtime_admitted"] is False and pressure["reservation_guaranteed"] is False
        avail=pressure["admission_upper_bound_bytes"]
        assert type(avail) is int and 0<=avail<=pressure["available_bytes"]<=pressure["total_bytes"]
        if avail>=floor:
            result=call([exe,"run-ids",model,"8","1","9038","2501"],native,timeout=120,success=False)
            stderr=result.stderr.decode(errors="replace").strip()
            attempt={"memory":pressure,"minimum_required_bytes":floor,"executed":True,"returncode":result.returncode,"stderr":stderr}
            attempts.append(attempt);print(json.dumps({"homebrew_native_attempt":attempt}),flush=True)
            if result.returncode==0:
                ids=list(map(int,result.stdout.split()));assert ids==IDS;return ids
            assert result.returncode==1 and stderr=="blood failure: altra.policy.AdmissionError" and not result.stdout,attempts
        else:
            attempt={"memory":pressure,"minimum_required_bytes":floor,"executed":False,"returncode":None,"reason":"observed-below-native-floor"}
            attempts.append(attempt);print(json.dumps({"homebrew_native_attempt":attempt}),flush=True)
        if time.monotonic()>=until:raise AssertionError("native memory admission remained held; no policy override")
        time.sleep(min(10,max(0,until-time.monotonic())))
def cleanup_owned(keg_root,opt_link,fq,tap,before_inventory,before_taps,binsha,env):
    # No preexisting keg/opt/tap was permitted. Do not remove unfamiliar
    # content, any other installed formula or untap while our keg remains.
    expected=NAME+" 0.0.1"
    current=text([BREW,"list","--formula","--versions"],env).splitlines()
    assert set(before_inventory).issubset(current) and set(current)-set(before_inventory)<={expected}
    taps=text([BREW,"tap"],env).splitlines()
    assert set(before_taps).issubset(taps) and set(taps)-set(before_taps)<={tap}
    if keg_root.exists():
        assert not keg_root.is_symlink() and expected in current and tap in taps
        dirs=list(keg_root.iterdir());assert len(dirs)==1 and dirs[0].name=="0.0.1" and not dirs[0].is_symlink()
        exe=dirs[0]/"bin/altra";receipt=dirs[0]/"INSTALL_RECEIPT.json"
        assert exe.is_file() and not exe.is_symlink() and sha(exe)==binsha and receipt.is_file()
        # This exact name and tap were absent before, and no new formula
        # except this one exists. No installed dependent was introduced.
        # Skip expensive dependency discovery, never force or autoremoval.
        # Disable Homebrew's automatic removal of any unused installed
        # dependencies for this exact owned keg transaction. The documented
        # HOMEBREW_NO_AUTOREMOVE control is independent of --ignore-dependencies.
        cleanup_env={**env,"HOMEBREW_NO_AUTOREMOVE":"1"}
        call([BREW,"uninstall","--formula","--ignore-dependencies","--verbose",fq],cleanup_env,timeout=150)
    assert not keg_root.exists() and not keg_root.is_symlink()
    assert not opt_link.exists() and not opt_link.is_symlink()
    assert text([BREW,"list","--formula","--versions"],env).splitlines()==before_inventory
    if tap in taps:call([BREW,"untap",tap],env,timeout=90)
    assert text([BREW,"tap"],env).splitlines()==before_taps
def verify(a):
    # Do not invoke the user's own package manager or override trust policy.
    assert platform.system()=="Darwin" and platform.machine()=="arm64"
    assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="macOS" and os.geteuid()!=0
    runner=Path(os.environ["RUNNER_TEMP"]).resolve()
    assert a.binary.resolve().is_relative_to(runner) and a.model.resolve().is_relative_to(runner)
    assert Path(BREW).is_file() and sha(a.model)==SHA
    binsha=sha(a.binary);original={p:sha(p) for p in (a.binary,a.model)}
    with tempfile.TemporaryDirectory(prefix="altra-homebrew-proof-",dir=runner) as tmp:
        root=Path(tmp);cache=root/"brew-cache";logs=root/"brew-logs";owner=root/"owner-data";owner.mkdir()
        sentinel=owner/"retain.txt";sentinel.write_bytes(b"retain exact owner data")
        env={k:v for k,v in os.environ.items() if k in ("HOME","USER","LOGNAME","SHELL","TMPDIR","PATH","LANG","LC_ALL","CI","GITHUB_ACTIONS","RUNNER_OS","RUNNER_TEMP")}
        env.update({"HOMEBREW_NO_AUTO_UPDATE":"1","HOMEBREW_NO_INSTALL_FROM_API":"1","HOMEBREW_NO_ANALYTICS":"1","HOMEBREW_NO_INSTALL_CLEANUP":"1",
                    "HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK":"1","HOMEBREW_NO_INSTALL_UPGRADE":"1","HOMEBREW_NO_AUTOREMOVE":"1","HOMEBREW_CACHE":str(cache),"HOMEBREW_LOGS":str(logs)})
        version=text([BREW,"--version"],env).splitlines()[0]
        prefix=Path(text([BREW,"--prefix"],env)).resolve();cellar=Path(text([BREW,"--cellar"],env)).resolve()
        assert prefix==Path("/opt/homebrew") and cellar==prefix/"Cellar"
        keg_root=cellar/NAME;global_link=prefix/"bin/altra";opt_link=prefix/"opt"/NAME
        assert not keg_root.exists() and not opt_link.exists() and not opt_link.is_symlink()
        before_global=(global_link.is_symlink(),os.readlink(global_link) if global_link.is_symlink() else None,sha(global_link) if global_link.is_file() else None)
        before_inventory=text([BREW,"list","--formula","--versions"],env).splitlines()
        assert not any(l.split()[0]==NAME for l in before_inventory if l)
        out=root/"archive";call([sys.executable,a.packager,a.binary,out],env)
        archives=list(out.glob("*.zip"));assert len(archives)==1
        archive=archives[0];archsha=sha(archive);assert (out/(archive.name+".sha256")).read_text().split()==[archsha,archive.name]
        # Verify archive is the exact reviewed native binary and documentation, no links or data.
        with zipfile.ZipFile(archive) as z:
            contents={}
            for item in z.infolist():
                p=PurePosixPath(item.filename);mode=item.external_attr>>16
                assert not p.is_absolute() and len(p.parts)>=2 and ".." not in p.parts and "\\" not in item.filename
                assert stat.S_ISREG(mode) and item.file_size<64*1024*1024
                assert p.parts[0]=="altra-0.0.1-dev-macos-arm64"
                rel=PurePosixPath(*p.parts[1:]).as_posix();assert rel not in contents
                contents[rel]=hashlib.sha256(z.read(item)).hexdigest()
            assert contents["bin/altra"]==binsha
            assert set(contents)=={"bin/altra","LICENSE","NOTICE","IMPLEMENTATION.md","SOURCE-SHA256SUMS","BUILD-METADATA.json","SHA256SUMS",
                "licenses/llama.cpp-MIT.txt","licenses/BLOOD-MIT.txt","licenses/BLOOD-THIRD-PARTY-NOTICES.md","licenses/BLOOD-UNICODE-LICENSE.txt","licenses/Arm-Optimized-Routines-LICENSE.txt"}
        # Modern Homebrew resolves formulas only via a tap, even for local files.
        # Create an exact disposable Git tap with no remote/network and remove
        # just this tap after the package transaction.
        tap="altra-local/proof";fq=f"{tap}/{NAME}"
        before_taps=text([BREW,"tap"],env).splitlines();assert tap not in before_taps
        taprepo=root/"homebrew-proof";(taprepo/"Formula").mkdir(parents=True)
        rb=taprepo/"Formula"/(NAME+".rb")
        git=["/usr/bin/git","-C",taprepo,"-c","user.name=ALTRA proof","-c","user.email=proof@example.invalid","-c","core.hooksPath=/dev/null"]
        call([*git,"init"],env)
        def commit_formula():
            call([*git,"add","Formula"],env);call([*git,"commit","-m","Local formula proof"],env)
        formula(rb,archive,"0"*64)
        commit_formula()
        attempts=[];primary_error=None;cleanup_error=None
        try:
            call([BREW,"tap",tap,taprepo.as_uri()],env)
            installed_tap=Path(text([BREW,"--repository",tap],env));assert installed_tap.is_dir()
            installed_rb=installed_tap/"Formula"/(NAME+".rb");assert installed_rb.read_bytes()==rb.read_bytes()
            bad=call([BREW,"install","--formula","--build-from-source",fq],env,success=False)
            bad_log=(bad.stdout+bad.stderr).decode(errors="replace")
            assert checksum_refusal(bad.returncode,bad_log,archsha),(bad.returncode,bad_log[-2500:])
            assert not keg_root.exists() and sha(archive)==archsha
            formula(rb,archive,archsha)
            commit_formula()
            call(["/usr/bin/git","-C",installed_tap,"pull","--ff-only"],env)
            assert installed_rb.read_bytes()==rb.read_bytes()
            call([BREW,"install","--formula","--build-from-source",fq],env,timeout=180)
            actual_inventory=text([BREW,"list","--formula","--versions"],env).splitlines()
            assert set(actual_inventory)-set(before_inventory)=={NAME+" 0.0.1"} and set(before_inventory).issubset(actual_inventory)
            dirs=list(keg_root.iterdir());assert len(dirs)==1 and dirs[0].name=="0.0.1"
            keg=dirs[0];exe=keg/"bin/altra";receipt=keg/"INSTALL_RECEIPT.json"
            assert receipt.is_file() and sha(exe)==binsha
            # Homebrew formula is keg-only: ensure no global command was replaced.
            current_global=(global_link.is_symlink(),os.readlink(global_link) if global_link.is_symlink() else None,sha(global_link) if global_link.is_file() else None)
            assert current_global==before_global
            actual_docs={p.relative_to(keg/"share"/NAME).as_posix():sha(p) for p in (keg/"share"/NAME).rglob("*") if p.is_file()}
            assert actual_docs=={key:value for key,value in contents.items() if key!="bin/altra"}
            native={k:v for k,v in env.items() if not k.startswith("HOMEBREW_")}
            native.update({"HOME":str(owner),"XDG_CACHE_HOME":str(owner)})
            assert text([exe,"version"],native)=="ALTRA 0.0.1 (development build)"
            doctor=json.loads(text([exe,"doctor","--json","--model",a.model],native));assert doctor["build"]["sha256"]==binsha and doctor["model"]["artifact"]["sha256"]==SHA and not doctor["model"]["loaded"]
            ids=wait_native(exe,a.model,native,attempts)
            call([BREW,"test","--force",fq],env)
            receipt_sha=sha(receipt)
            runtime_floor=macho_floor(exe,native)
        except Exception as exc:
            primary_error=repr(exc)
        finally:
            try:cleanup_owned(keg_root,opt_link,fq,tap,before_inventory,before_taps,binsha,env)
            except subprocess.TimeoutExpired as exc:
                # Retain only bounded diagnostic identities, never arbitrary
                # raw diagnostic text or environment values.
                def diag(v):
                    raw=v if isinstance(v,bytes) else (v or "").encode()
                    return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"mentions_autoremove":b"autoremove" in raw.lower(),"mentions_uninstall":b"uninstall" in raw.lower()}
                cleanup_error={"type":"TimeoutExpired","timeout_seconds":exc.timeout,"stdout":diag(exc.stdout),"stderr":diag(exc.stderr)}
            except Exception as exc:cleanup_error=repr(exc)
        if primary_error or cleanup_error:
            # Preserve independent failure and cleanup receipts rather than
            # masking initial admission with a later untap failure.
            failed={"schema":1,"kind":"actual-local-homebrew-keg","passed":False,"binary_sha256":binsha,"model_sha256":SHA,"archive_sha256":archsha,"native_attempts":attempts,"primary_error":primary_error,"cleanup_error":cleanup_error,"cleanup_verified":cleanup_error is None}
            with a.output.open("x") as f:json.dump(failed,f,indent=2);f.write("\n")
            raise AssertionError((primary_error,cleanup_error))
        assert text([BREW,"tap"],env).splitlines()==before_taps
        assert not keg_root.exists() and not opt_link.exists() and not opt_link.is_symlink()
        assert text([BREW,"list","--formula","--versions"],env).splitlines()==before_inventory
        assert (global_link.is_symlink(),os.readlink(global_link) if global_link.is_symlink() else None,sha(global_link) if global_link.is_file() else None)==before_global
        assert {p:sha(p) for p in original}==original and sentinel.read_bytes()==b"retain exact owner data" and list(owner.iterdir())==[sentinel]
        return {"schema":1,"kind":"actual-local-homebrew-keg","passed":True,"brew_version":version,"runner":"GitHub-hosted macOS ARM64","binary_sha256":binsha,
                "archive_sha256":archsha,"model_sha256":SHA,"runtime_floor":runtime_floor,"install_receipt_sha256":receipt_sha,"native_ids":ids,"native_attempts":attempts,"archive_checksum_mismatch_refused":True,
                "private_local_git_tap":True,"prior_tap_inventory_restored":True,"formula_test_passed":True,"actual_brew_install":True,"actual_brew_uninstall":True,"prior_formula_inventory_unchanged":True,
                "original_model_and_binary_unchanged":True,"owner_data_unchanged":True,"global_link_unchanged":True,"no_bundled_model":True,
                "sudo_used":False,"public_tap":False,"signed_release":False,"published":False,"older_macos_qualified":False}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("packager","binary","model","output"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();r=verify(a)
    with a.output.open("x") as f:json.dump(r,f,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
