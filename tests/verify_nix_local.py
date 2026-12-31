#!/usr/bin/env python3
"""Pinned Nix OCI local derivation and actual relocated ELF package lifecycle."""
import argparse,hashlib,importlib.util,json,os,platform,re,shutil,struct,subprocess,tarfile,tempfile
from pathlib import Path
NIX_IMAGE="docker.io/nixos/nix@sha256:0d27df6117ca4a3d8cf24ff931746dcaa0f3a3f1da7daab07e5599df34b30a6a"
NIX_IMAGE_ID="sha256:9da8148e56d81375583fafb555e400c0a2b8bb5e6f1b861d9a8102de6bcf46c6"
PATCHER_SHA="5d0eb32dc14d6f051a81c5a1c2ecfa8116fdd637a38a48863924e0613cdca4da"
PATCHER_ARCHIVE_SHA="2abdc34fbe949c995a1baa4ec310896a085588a45a99cd0d726851bdfac2a4bb"
MODEL="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
IDS=[263,931,29892,727,471,263,2217,7826]
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(args,env=None,timeout=180):
    r=subprocess.run(list(map(str,args)),capture_output=True,env=env,timeout=timeout)
    assert r.returncode==0,(args[0],r.returncode,(r.stdout+r.stderr).decode(errors="replace")[-4500:])
    return r.stdout.decode().strip()
def sections(path):
    # Independent ELF64 LE section payload oracle, not patchelf's report.
    b=path.read_bytes();assert b[:6]==b"\x7fELF\x02\x01"
    off=struct.unpack_from("<Q",b,40)[0];ents,n,si=struct.unpack_from("<HHH",b,58)
    assert ents==64 and 0<n<4096 and si<n and off+ents*n<=len(b)
    sh=lambda i:struct.unpack_from("<IIQQQQIIQQ",b,off+i*ents)
    names=sh(si);st=b[names[4]:names[4]+names[5]];out={}
    for i in range(n):
        row=sh(i);name=st[row[0]:].split(b"\0",1)[0].decode();size=row[5]
        if name in (".text",".rodata"):
            assert row[4]+size<=len(b) and size>0 and name not in out
            out[name]=hashlib.sha256(b[row[4]:row[4]+size]).hexdigest()
    assert set(out)=={".text",".rodata"};return out
def prepare(a,proof):
    proof.mkdir(mode=0o755);payload=proof/"payload";payload.mkdir(mode=0o755)
    spec=importlib.util.spec_from_file_location("deb",a.source/"scripts/package-deb.py")
    deb=importlib.util.module_from_spec(spec);spec.loader.exec_module(deb)
    raw=deb.read(a.binary,64*1024*1024);binary_sha=sha(a.binary)
    floor=deb.elf_contract(a.binary,deb.ARCH["x86_64"][2],deb.ARCH["x86_64"][3])
    bound,lock,count=deb.source_files(a.source)
    files={**bound,"altra":raw}
    for name,data in files.items():
        p=payload/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);p.chmod(0o755 if name=="altra" else 0o644)
    sums="".join(f"{sha(payload/n)}  {n}\n" for n in sorted(files));(payload/"SHA256SUMS").write_text(sums)
    assert sha(a.patcher)==PATCHER_ARCHIVE_SHA
    with tarfile.open(a.patcher) as t:
        member=t.getmember("./bin/patchelf");assert member.isfile() and member.size<8*1024*1024
        (proof/"patchelf").write_bytes(t.extractfile(member).read())
    patcher=proof/"patchelf";patcher.chmod(0o755);assert sha(patcher)==PATCHER_SHA
    assert call([patcher,"--version"])=="patchelf 0.19.2"
    shutil.copyfile(a.source/"tests/nix_container.sh",proof/"verify.sh")
    inputs={p.relative_to(proof).as_posix():sha(p) for p in proof.rglob("*") if p.is_file()}
    (proof/"INPUT-SHA256SUMS").write_text("".join(f"{v}  {k}\n" for k,v in sorted(inputs.items())))
    return dict(binary_sha256=binary_sha,source_file_count=count,dependency_inventory_sha256=hashlib.sha256(lock).hexdigest(),elf=floor,payload_hashes=inputs,code_section_hashes=sections(a.binary))
def nix_cleanup_script(out):
    # Store-path identity is drawn from the actual pinned private derivation.
    # No shell interpolation of arbitrary path or external refs is permitted.
    assert re.fullmatch(r"/nix/store/[0-9a-df-np-sv-z]{32}-altra-local-dev-proof-0[.]0[.]1",out)
    return f'''set -euo pipefail
test -f /.dockerenv
test "$(id -u)" = 0
test "$(nix --version)" = 'nix (Nix) 2.36.1'
export NIX_CONFIG=$'substituters =\\nfallback = false'
test "$(cat /tmp/altra-out)" = "{out}"
profile=/tmp/altra-private-profile
old_env=$(readlink -f "$profile")
[[ "$old_env" =~ ^/nix/store/[0-9a-df-np-sv-z]{{32}}-user-environment$ ]]
nix-store --query --references "$old_env" | grep -Fx "{out}"
old_manifest=$(nix-store --query --references "$old_env" | grep -E '^/nix/store/[0-9a-df-np-sv-z]{{32}}-env-manifest[.]nix$')
[[ "$old_manifest" =~ ^/nix/store/[0-9a-df-np-sv-z]{{32}}-env-manifest[.]nix$ ]]
test -f "$old_manifest"
nix-store --query --references "$old_manifest" | grep -Fx "{out}"
# Exact old profile derivation, obtained before uninstall invalidates any
# output/deriver relationship. Never select arbitrary manifest referrers.
old_drv=$(nix-store --query --deriver "$old_env")
[[ "$old_drv" =~ ^/nix/store/[0-9a-df-np-sv-z]{{32}}-user-environment[.]drv$ ]]
test -f "$old_drv"
test "$(nix-store --query --outputs "$old_drv")" = "$old_env"
nix-store --query --references "$old_drv" | grep -Fx "$old_manifest"
echo "ALTRA_OLD_ENV_DERIVER=$old_drv"
nix-env --profile "$profile" --uninstall altra-local-dev-proof
test ! -e "$profile/bin/altra"
nix-env --profile "$profile" --delete-generations old
new_env=$(readlink -f "$profile")
[[ "$new_env" =~ ^/nix/store/[0-9a-df-np-sv-z]{{32}}-user-environment$ ]]
test "$old_env" != "$new_env"
test -d "$new_env"
new_drv=$(nix-store --query --deriver "$new_env")
[[ "$new_drv" =~ ^/nix/store/[0-9a-df-np-sv-z]{{32}}-user-environment[.]drv$ ]]
test -f "$new_drv"
test "$old_drv" != "$new_drv"
test "$(nix-store --query --outputs "$new_drv")" = "$new_env"

echo "ALTRA_CURRENT_ENV=$new_env"
# Referrers must be checked after each individual deletion; batch delete has
# no guaranteed reverse-reference ordering. Self refs are harmless. Any
# other reference/root is a refusal, never a reason to force deletion.
delete_exact() {{
    local path="$1" roots refs
    test "$path" != "$new_env" && test "$path" != "$new_drv"
    test "$path" = "$old_env" || test "$path" = "$old_drv" || test "$path" = "$old_manifest" || test "$path" = "{out}"
    test -e "$path"
    roots=$(nix-store --query --roots "$path")
    refs=$(nix-store --query --referrers "$path")
    printf 'ALTRA_CHECK_PATH=%s\nALTRA_ROOTS_BEGIN\n%s\nALTRA_ROOTS_END\nALTRA_REFERRERS_BEGIN\n%s\nALTRA_REFERRERS_END\n' "$path" "$roots" "$refs"
    test -z "$roots"
    while IFS= read -r ref; do
        test -z "$ref" || test "$ref" = "$path"
    done <<<"$refs"
    # Preserve normal liveness checks. Existing per-command keep-outputs
    # false policy does not alter the container/global configuration.
    nix-store --option keep-outputs false --delete "$path"
    test ! -e "$path"
    echo "ALTRA_DELETED=$path"
}}
delete_exact "$old_env"
# S69 observed the exact obsolete environment derivation still referenced
# the manifest. Remove it only once its verified old output is absent.
test ! -e "$old_env"
delete_exact "$old_drv"
delete_exact "$old_manifest"
delete_exact "{out}"
test -d "$new_env"
test -f "$new_drv"
test "$(readlink -f "$profile")" = "$new_env"
test ! -e "$profile/bin/altra"
'''
def verify(a):
    assert platform.system()=="Linux" and platform.machine()=="x86_64"
    if not a.static_only:
        assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="Linux"
        runner=Path(os.environ["RUNNER_TEMP"]).resolve()
        assert all(p.resolve().is_relative_to(runner) for p in [a.binary,a.tiny,a.patcher,a.output]) and sha(a.tiny)==MODEL
    else:runner=None
    with tempfile.TemporaryDirectory(prefix="altra-nix-",dir=runner) as td:
        root=Path(td);proof=root/"proof";meta=prepare(a,proof)
        assert meta==prepare(a,root/"second")
        result=dict(schema=1,static_payload=meta,deterministic_input=True,actual_nix_derivation=False,actual_nix_install=False)
        if a.static_only:return result
        cfg=root/"docker-config";cfg.mkdir(mode=0o700)
        env={k:v for k,v in os.environ.items() if k in ("PATH","LANG","LC_ALL")};env["DOCKER_CONFIG"]=str(cfg)
        def docker(*args,timeout=180):return call(["docker",*args],env,timeout)
        docker("pull","--platform","linux/amd64",NIX_IMAGE,timeout=300)
        image=json.loads(docker("image","inspect",NIX_IMAGE))[0]
        assert image["Id"]==NIX_IMAGE_ID and image["Architecture"]=="amd64" and image["Os"]=="linux"
        assert image["Config"]["Labels"]["org.opencontainers.image.version"]=="2.36.1"
        assert any(p.endswith("@"+NIX_IMAGE.split("@")[1]) for p in image["RepoDigests"])
        bash=image["Config"]["Cmd"][0];assert bash.startswith("/nix/store/") and bash.endswith("/bin/bash")
        container=docker("run","-d","--pull","never","--network","none","--security-opt","no-new-privileges","--memory","2g","--cpus","2",
                         "--mount",f"type=bind,source={proof},target=/proof,readonly","--mount",f"type=bind,source={a.tiny.resolve()},target=/model.gguf,readonly",
                         "--env",f"ALTRA_BINARY_SHA={meta['binary_sha256']}","--env",f"ALTRA_MODEL_SHA={MODEL}","--env",f"ALTRA_PATCHER_SHA={PATCHER_SHA}",
                         NIX_IMAGE,bash,"-c","sleep infinity")
        try:
            log=docker("exec",container,bash,"/proof/verify.sh",timeout=300)
            vals=dict(x.split("=",1) for x in log.splitlines() if x.startswith("ALTRA_"))
            out=vals["ALTRA_INSTALLED"];assert out.startswith("/nix/store/") and out.endswith("-altra-local-dev-proof-0.0.1")
            patched=root/"relocated";docker("cp",f"{container}:{out}/bin/altra",patched)
            new_sha=sha(patched);assert new_sha!=meta["binary_sha256"] and sections(patched)==meta["code_section_hashes"]
            def native(*args):return docker("exec","--user","65534:65534","--env","HOME=/tmp",container,"/tmp/altra-private-profile/bin/altra",*args)
            assert native("version")=="ALTRA 0.0.1 (development build)"
            doctor=json.loads(native("doctor","--json","--model","/model.gguf"));assert doctor["build"]["sha256"]==new_sha and doctor["model"]["artifact"]["sha256"]==MODEL and not doctor["model"]["loaded"]
            ids=list(map(int,native("run-ids","/model.gguf","8","1","9038","2501").split()));assert ids==IDS
            # Only this exact generated profile/generations/output, never global GC.
            cleanup=nix_cleanup_script(out)
            # Capture exact observed roots/referrers and each successful
            # deletion, including a failed refusal, before container removal.
            applied=subprocess.run(["docker","exec",container,bash,"-c",cleanup],env=env,capture_output=True,timeout=300)
            cleanup_log={"exit":applied.returncode,"stdout":applied.stdout.decode(errors="replace"),"stderr":applied.stderr.decode(errors="replace")}
            if applied.returncode:
                failure={**result,"actual_nix_derivation":True,"actual_nix_install":True,"native_ids":ids,"actual_exact_store_output_deleted":False,"cleanup":cleanup_log,"passed":False}
                with a.output.open("x") as f:json.dump(failure,f,indent=2);f.write("\n")
                raise AssertionError(("exact cleanup refused",cleanup_log))
            assert cleanup_log["stdout"].count("ALTRA_DELETED=")==4
        finally:docker("rm","-f",container)
        assert sha(a.binary)==meta["binary_sha256"] and sha(a.tiny)==MODEL
        result.update(cleanup=cleanup_log,actual_nix_derivation=True,actual_nix_install=True,actual_nix_uninstall=True,actual_exact_store_output_deleted=True,old_private_profile_environment_deleted=True,old_private_profile_manifest_deleted=True,old_private_profile_derivation_deleted=True,
                      original_binary_sha256=meta["binary_sha256"],relocated_binary_sha256=new_sha,code_sections_unchanged=True,
                      native_ids=ids,image=NIX_IMAGE,image_id=NIX_IMAGE_ID,loader=vals["ALTRA_LOADER"],libc_runtime=vals["ALTRA_LIBC"],
                      no_nixpkgs=True,network_none=True,no_public_cache=True,no_owner_store_or_profile=True,
                      exact_source_binary_preserved_in_payload=True,executable_relocation_explicit=True,release=False,old_device_qualified=False)
        return result
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for x in ("source","binary","patcher","output"):p.add_argument("--"+x,type=Path,required=True)
    p.add_argument("--tiny",type=Path);p.add_argument("--static-only",action="store_true");a=p.parse_args()
    result=verify(a)
    with a.output.open("x") as f:json.dump(result,f,indent=2);f.write("\n")
    print(json.dumps(result,sort_keys=True))
