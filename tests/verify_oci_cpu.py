#!/usr/bin/env python3
"""Private, model-free OCI CPU image qualification; no registry upload."""
import argparse,gzip,hashlib,importlib.util,json,os,platform,re,stat,subprocess,tarfile,tempfile
from pathlib import Path,PurePosixPath
# Reuse identical official Fedora platform/config pins from RPM lane.
from verify_rpm_local import FEDORA_IMAGE as BASE,FEDORA_IMAGE_ID as BASE_ID,SHA,IDS
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def call(args,env=None,timeout=180):
    p=subprocess.run(list(map(str,args)),env=env,capture_output=True,timeout=timeout)
    assert p.returncode==0,(args[0],p.returncode,(p.stdout+p.stderr).decode(errors="replace")[-4000:])
    return p.stdout.decode().strip()
def prepare(a,root):
    root.mkdir(mode=0o755);payload=root/"payload";payload.mkdir(mode=0o755)
    spec=importlib.util.spec_from_file_location("deb",a.source/"scripts/package-deb.py")
    deb=importlib.util.module_from_spec(spec);spec.loader.exec_module(deb)
    binary=deb.read(a.binary,64*1024*1024);binary_sha=digest(binary);assert sha(a.binary)==binary_sha
    floor=deb.elf_contract(a.binary,deb.ARCH["x86_64"][2],deb.ARCH["x86_64"][3])
    docs,lock,count=deb.source_files(a.source)
    files={"usr/local/bin/altra":binary,**{"usr/local/share/altra/"+k:v for k,v in docs.items()}}
    meta=dict(schema=1,binary_sha256=binary_sha,source_manifest_sha256=digest(docs["SOURCE-SHA256SUMS"]),source_file_count=count,
              dependency_inventory_sha256=digest(lock),elf=floor,weights_bundled=False,release=False)
    files["usr/local/share/altra/BUILD-METADATA.json"]=(json.dumps(meta,sort_keys=True,indent=2)+"\n").encode()
    files["usr/local/share/altra/SHA256SUMS"]="".join(f"{digest(v)}  {k}\n" for k,v in sorted(files.items())).encode()
    for k,v in files.items():
        p=payload/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(v);p.chmod(0o755 if k=="usr/local/bin/altra" else 0o644)
        os.utime(p,(0,0))
    for path in payload.rglob("*"):
        if path.is_dir():path.chmod(0o755);os.utime(path,(0,0))
    dockerfile=f"""FROM {BASE}
COPY payload/ /
LABEL org.opencontainers.image.title="ALTRA local CPU development proof" org.opencontainers.image.licenses="Apache-2.0" org.opencontainers.image.source="https://github.com/MitulPM/ALTRA" io.altra.binary.sha256="{binary_sha}" io.altra.variant="cpu-reference"
ENV HOME=/tmp
USER 65534:65534
ENTRYPOINT ["/usr/local/bin/altra"]
CMD ["version"]
"""
    (root/"Dockerfile").write_text(dockerfile)
    return {**meta,"payload_hashes":{k:digest(v) for k,v in sorted(files.items())},"dockerfile_sha256":sha(root/"Dockerfile")}
def layer_audit(archive,image,base,meta):
    # A local Docker archive records the exact uncompressed layer paths.
    # Verify config and each diff ID against the runtime image, then
    # independently inspect the only ALTRA-added layer.
    with tarfile.open(archive,"r:") as outer:
        manifest=json.load(outer.extractfile("manifest.json"));assert len(manifest)==1
        row=manifest[0];cfg=outer.extractfile(row["Config"]).read()
        assert digest(cfg)==image["Id"].removeprefix("sha256:")
        config=json.loads(cfg);layers=row["Layers"];diffs=config["rootfs"]["diff_ids"]
        assert diffs==image["RootFS"]["Layers"] and diffs[:-1]==base["RootFS"]["Layers"]
        assert len(layers)==len(diffs)
        for name,wanted in zip(layers,diffs):
            p=PurePosixPath(name);assert not p.is_absolute() and ".." not in p.parts
            with outer.extractfile(name) as f:
                magic=f.read(2);f.seek(0)
                if magic==b"\x1f\x8b":
                    with gzip.GzipFile(fileobj=f) as decoded:actual_hash=hashlib.file_digest(decoded,"sha256").hexdigest()
                else:actual_hash=hashlib.file_digest(f,"sha256").hexdigest()
            assert "sha256:"+actual_hash==wanted
        with outer.extractfile(layers[-1]) as f:
            with tarfile.open(fileobj=f,mode="r|*") as layer:
                actual={}
                for member in layer:
                    p=PurePosixPath(member.name);key=p.as_posix().removeprefix("./")
                    assert not p.is_absolute() and ".." not in p.parts
                    if member.isdir():continue
                    assert member.isfile() and key not in actual and member.uid==member.gid==0
                    assert stat.S_IMODE(member.mode)==(0o755 if key=="usr/local/bin/altra" else 0o644)
                    actual[key]=digest(layer.extractfile(member).read())
                assert actual==meta["payload_hashes"],(sorted(actual),sorted(meta["payload_hashes"]))
    return {"config_sha256":image["Id"],"all_layer_diff_ids":diffs,"exact_added_payload":True,"added_layer_diff_id":diffs[-1]}
def verify(a):
    assert platform.system()=="Linux" and platform.machine()=="x86_64"
    if not a.static_only:
        assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="Linux"
        runner=Path(os.environ["RUNNER_TEMP"]).resolve()
        assert all(p.resolve().is_relative_to(runner) for p in (a.binary,a.tiny,a.output)) and sha(a.tiny)==SHA
    else:runner=None
    with tempfile.TemporaryDirectory(prefix="altra-oci-cpu-",dir=runner) as td:
        root=Path(td);context=root/"context";meta=prepare(a,context)
        assert meta==prepare(a,root/"repeat")
        result=dict(schema=1,static_payload=meta,deterministic_input=True,actual_oci_build=False,actual_oci_run=False)
        if a.static_only:return result
        cfg=root/"docker-config";cfg.mkdir(mode=0o700)
        env={k:v for k,v in os.environ.items() if k in ("PATH","LANG","LC_ALL")};env["DOCKER_CONFIG"]=str(cfg);env["DOCKER_BUILDKIT"]="1"
        def dock(*args,timeout=180):return call(["docker",*args],env,timeout)
        dock("pull","--platform","linux/amd64",BASE,timeout=300)
        base=json.loads(dock("image","inspect",BASE))[0]
        assert base["Id"]==BASE_ID and base["Os"]=="linux" and base["Architecture"]=="amd64"
        tag="altra-local-cpu-proof:"+meta["binary_sha256"][:12]+"-"+os.urandom(4).hex()
        iid=root/"iid"
        dock("build","--pull=false","--network","none","--no-cache","--platform","linux/amd64","--iidfile",iid,"--tag",tag,context,timeout=240)
        try:
            image=json.loads(dock("image","inspect",tag))[0];image_id=image["Id"]
            assert image_id==iid.read_text().strip() and image_id!=BASE_ID
            conf=image["Config"];assert conf["User"]=="65534:65534" and conf["Entrypoint"]==["/usr/local/bin/altra"] and conf["Cmd"]==["version"]
            assert conf["Labels"]["io.altra.binary.sha256"]==meta["binary_sha256"] and conf["Labels"]["io.altra.variant"]=="cpu-reference"
            archive=root/"cpu-image.tar";dock("image","save","-o",archive,tag,timeout=240)
            audit=layer_audit(archive,image,base,meta)
            def run(*args,entry=None):
                command=["run","--rm","--pull","never","--network","none","--read-only","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=64m","--cap-drop","ALL","--security-opt","no-new-privileges","--cpus","2","--memory","1g","--mount",f"type=bind,source={a.tiny.resolve()},target=/model.gguf,readonly"]
                if entry:command.extend(["--entrypoint",entry])
                return dock(*command,image_id,*args)
            assert run("-u",entry="/usr/bin/id")=="65534"
            assert run()=="ALTRA 0.0.1 (development build)"
            doctor=json.loads(run("doctor","--json","--model","/model.gguf"))
            assert doctor["build"]["sha256"]==meta["binary_sha256"] and doctor["model"]["artifact"]["sha256"]==SHA and not doctor["model"]["loaded"]
            ids=list(map(int,run("run-ids","/model.gguf","8","1","9038","2501").split()));assert ids==IDS
            export_sha=sha(archive);archive_bytes=archive.stat().st_size
        finally:dock("image","rm",tag)
        assert sha(a.binary)==meta["binary_sha256"] and sha(a.tiny)==SHA
        result.update(actual_oci_build=True,actual_oci_run=True,actual_unprivileged_ids=ids,base_image=BASE,base_image_id=BASE_ID,
                      layer_audit=audit,local_export_sha256=export_sha,local_export_bytes=archive_bytes,local_image_removed=True,
                      network_none=True,read_only_root_and_model=True,cpu_only=True,backend_variants_qualified=False,registry_push=False,
                      owner_environment_modified=False,model_bundled=False,compiler_rebuild_reproducible=None)
        return result
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for x in ("source","binary","output"):p.add_argument("--"+x,type=Path,required=True)
    p.add_argument("--tiny",type=Path);p.add_argument("--static-only",action="store_true");a=p.parse_args();r=verify(a)
    with a.output.open("x") as f:json.dump(r,f,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
