#!/usr/bin/env python3
"""Independent actual local catalog and explicit standard HF cache acceptance."""
import argparse,hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
TINY_REV="99dd1a73db5a37100bd4ae633f4cfce6560e1567"
QWEN_SHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
QWEN_REV="9217f5db79a29953eb74d5343926648285ec7e67"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,tiny,qwen):
    binary=Path(binary).resolve(strict=True);tiny=Path(tiny).resolve(strict=True);qwen=Path(qwen).resolve(strict=True)
    assert digest(tiny)==TINY_SHA and digest(qwen)==QWEN_SHA
    def run(*args,ok=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=90)
        if ok:
            assert p.returncode==0,(p.returncode,p.stderr[:1024])
            return json.loads(p.stdout)
        assert p.returncode!=0 and not p.stdout,(p.returncode,p.stdout[:1024])
    official={r["id"]:r for r in run("catalog-official")["models"]}
    assert len(official)>=6
    for r in official.values():
        assert r["bytes"]>0 and len(r["sha256"])==64 and len(r["revision"])==40
        assert r["license"] and r["declared_context"]>0 and r["modality"]=="text" and r["quant"]=="Q8_0"
    assert official["stories15m-q8"]["revision"]==TINY_REV
    assert official["qwen25-05b-q8"]["revision"]==QWEN_REV
    fits={r["id"]:r for r in run("catalog-official-fit","128")["models"]}
    assert set(fits)==set(official)
    for r in fits.values():
        f=r["fit"];assert f["estimate"] and f["gpu_fit"] is None and not f["runtime_validated"]
        assert f["weights_bytes"]==r["bytes"]
    tiny_scan=run("catalog-discover",tiny,"128",TINY_SHA)
    qwen_scan=run("catalog-discover",qwen,"128",QWEN_SHA)
    assert tiny_scan["matched_official_catalog_id"]=="stories15m-q8" and tiny_scan["declared_context"]==128
    assert qwen_scan["matched_official_catalog_id"]=="qwen25-05b-q8" and qwen_scan["declared_context"]==32768
    for model_id,scan in (("stories15m-q8",tiny_scan),("qwen25-05b-q8",qwen_scan)):
        assert scan["fit"]["estimated_total_cpu_bytes"]==fits[model_id]["fit"]["estimated_total_cpu_bytes"]>scan["bytes"]
    run("catalog-discover",tiny,"128","0"*64,ok=False)
    with tempfile.TemporaryDirectory(prefix="altra-model-discovery-") as d:
        base=Path(d);folder=base/"models";folder.mkdir()
        (folder/"nested").mkdir()
        original=folder/"nested"/"small.gguf";shutil.copyfile(tiny,original)
        (folder/"bad.gguf").write_bytes(b"BAD")
        (folder/"link.gguf").symlink_to(tiny)
        result=run("catalog-discover",folder,"128")
        assert [r["sha256"] for r in result["records"]]==[TINY_SHA] and len(result["refused"])==2
        assert digest(original)==TINY_SHA and (folder/"link.gguf").is_symlink()
        run("catalog-discover",folder,"128",TINY_SHA,ok=False)
        run("catalog-discover",folder/"link.gguf","128",ok=False)
        hub=base/"hub";repo_dir=hub/"models--ggml-org--tiny-llamas"
        snap=repo_dir/"snapshots"/TINY_REV;snap.mkdir(parents=True)
        blobs=repo_dir/"blobs";blobs.mkdir();blob=blobs/TINY_SHA;shutil.copyfile(tiny,blob)
        snapshot_file=snap/"stories15M-q8_0.gguf";snapshot_file.symlink_to("../../blobs/"+TINY_SHA)
        args=["catalog-cache",hub,"ggml-org/tiny-llamas",TINY_REV,"stories15M-q8_0.gguf",TINY_SHA,"128"]
        accepted=run(*args)
        assert accepted["exact_catalog_source_match"] and accepted["network_requests"] is False
        assert accepted["artifact"]["sha256"]==TINY_SHA
        # Standard no-symlink HF cache layout.
        snapshot_file.unlink();shutil.copyfile(tiny,snapshot_file)
        assert run(*args)["artifact"]["sha256"]==TINY_SHA
        snapshot_file.unlink();snapshot_file.symlink_to(str(tiny))
        run(*args,ok=False)
        snapshot_file.unlink();snapshot_file.symlink_to("../../blobs/"+TINY_SHA)
        bad=list(args);bad[4]="../escape.gguf";run(*bad,ok=False)
        bad=list(args);bad[3]="main";run(*bad,ok=False)
        bad=list(args);bad[5]="0"*64;run(*bad,ok=False)
        bad=list(args);bad[2]="../tiny-llamas";run(*bad,ok=False)
        blob.write_bytes(b"wrong");run(*args,ok=False)
        assert digest(tiny)==TINY_SHA and digest(qwen)==QWEN_SHA
    return {"schema":1,"official_records":len(official),"official_scope_metadata":True,"actual_local_models":[TINY_SHA,QWEN_SHA],
            "tiny_fit_bytes":tiny_scan["fit"]["estimated_total_cpu_bytes"],"qwen25_fit_bytes":qwen_scan["fit"]["estimated_total_cpu_bytes"],
            "recursive_folder_valid_and_refused":[1,2],"explicit_hf_standard_symlink_and_regular_file_cache":True,
            "refusals":9,"network_requests":False,"original_model_hashes_preserved":True,"physical_gpu_fit":None}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("binary");p.add_argument("tiny");p.add_argument("qwen");a=p.parse_args();print(json.dumps(verify(a.binary,a.tiny,a.qwen),indent=2,sort_keys=True))
