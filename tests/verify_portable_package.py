#!/usr/bin/env python3
"""Two identical unsigned local archives, exact installed native execution."""
import argparse
import hashlib
import json
from pathlib import Path,PurePosixPath
import os
import stat
import subprocess
import sys
import tempfile
import zipfile

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
EXPECTED=[263,931,29892,727,471,263,2217,7826]
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def verify(packager,binary,model):
    assert sha(model)==SHA
    with tempfile.TemporaryDirectory(prefix="altra-portable-proof-") as tmp:
        root=Path(tmp)
        archives=[]
        for name in ("first","second"):
            subprocess.run([sys.executable,str(packager),str(binary),str(root/name)],check=True,timeout=60)
            files=list((root/name).glob("*.zip"))
            assert len(files)==1
            archive=files[0]
            digest=sha(archive)
            assert (root/name/(archive.name+".sha256")).read_text().split()==[digest,archive.name]
            archives.append(archive)
        assert sha(archives[0])==sha(archives[1])
        install=root/"installed";install.mkdir()
        seen=set()
        with zipfile.ZipFile(archives[0]) as z:
            for f in z.infolist():
                p=PurePosixPath(f.filename)
                mode=f.external_attr>>16
                assert not p.is_absolute() and len(p.parts)>=2 and ".." not in p.parts and "\\" not in f.filename
                assert stat.S_ISREG(mode) and f.filename not in seen and f.file_size<64*1024*1024
                seen.add(f.filename)
                dest=install.joinpath(*p.parts);dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(z.read(f))
                if os.name!="nt": dest.chmod(mode&0o777)
        dirs=list(install.iterdir());assert len(dirs)==1
        stage=dirs[0]
        exe=next((stage/"bin").iterdir())
        assert exe.name in {"altra","altra.exe"} and sha(exe)==sha(binary)
        declared={}
        for line in (stage/"SHA256SUMS").read_text().splitlines():
            value,rel=line.split("  ",1)
            assert rel not in declared
            declared[rel]=value
        actual={p.relative_to(stage).as_posix():sha(p) for p in stage.rglob("*") if p.is_file() and p.name!="SHA256SUMS"}
        assert actual==declared
        meta=json.loads((stage/"BUILD-METADATA.json").read_text())
        assert meta["model_weights_bundled"] is False and meta["interpreter_required_for_inference"] is False
        assert meta["binary_sha256"]==sha(binary) and meta["signed"] is False
        assert not any(p.lower().endswith((".gguf",".safetensors",".bin",".py",".dll",".so",".dylib")) for p in actual)
        # Explicitly no PYTHONPATH or SDK needed to execute the packaged engine.
        env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","ALTRA_HTTP_TOKEN")}
        version=subprocess.check_output([str(exe),"version"],env=env,timeout=15).decode().strip()
        assert version==meta["version"]
        tokens=list(map(int,subprocess.check_output([str(exe),"run-ids",str(model),"8","1","9038","2501"],env=env,timeout=120).split()))
        assert tokens==EXPECTED and sha(model)==SHA
        assert len(list((stage/"bin").iterdir()))==1
        return {"schema":1,"passed":True,"target":meta["target"],"archive_sha256":sha(archives[0]),"archive_bytes":archives[0].stat().st_size,
                "binary_sha256":sha(binary),"model_sha256":SHA,"same_binary_reproducible":True,
                "quality_tokens":tokens,"no_model_bundled":True,"no_sdk_interpreter_required":True,"published":False,"signed":False}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--packager",type=Path,required=True);p.add_argument("--binary",type=Path,required=True)
    p.add_argument("--model",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    r=verify(a.packager.resolve(),a.binary.resolve(),a.model.resolve())
    with a.output.open("x") as f:json.dump(r,f,indent=2)
    print(json.dumps(r,sort_keys=True))
