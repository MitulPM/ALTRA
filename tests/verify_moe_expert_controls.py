#!/usr/bin/env python3
"""Actual native CPU-only MoE controls. Use a genuine pinned full model;
missing-weight/refusal checks can run separately but are not acceptance."""
import argparse, hashlib, json, pathlib, re, subprocess
SHA="3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20"
SIZE=8868428480
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--altra",type=pathlib.Path,required=True)
    ap.add_argument("--model",type=pathlib.Path)
    ap.add_argument("--output",type=pathlib.Path,required=True)
    ap.add_argument("--refusals-only",action="store_true")
    a=ap.parse_args(); b=a.altra.resolve(strict=True)
    def run(path,flags,steps="2",mode="cache"):
        return subprocess.run([str(b),"moe-run-mode",str(path),steps,mode,*flags],capture_output=True,text=True,timeout=600)
    # These must refuse before opening even a nonexistent model.
    missing=a.output.parent/"no-model-expert-control-test.gguf"; assert not missing.exists()
    bad=[["--expert-cache","1"],["--expert-cache","268435457"],["--expert-cache","0"],
         ["--expert-cpu-share","99"],["--prefetch","2"],["--prefetch","1","--prefetch","0"],
         ["--ram-limit","1"],["--vram-limit","1"],["--fit","false"],["--load-mode","mmap"],
         ["--placement","auto"],["--overlap","true"],["--fallback","silent"],["--unexpected","1"]]
    for flags in bad:
        p=run(missing,flags+["--ids","1"])
        assert p.returncode!=0 and not p.stdout and "Verifying complete pinned" not in p.stderr,(flags,p.stderr)
    p=run(missing,["--prefetch","0","--ids","1"],mode="hybrid")
    assert p.returncode!=0 and not p.stdout and "Verifying complete pinned" not in p.stderr
    receipt={"binary_sha256":digest(b),"pre_content_refusals":len(bad)+1,"full_model_verified":False}
    if a.refusals_only:
        a.output.write_text(json.dumps(receipt,indent=2)+"\n");return
    m=a.model.resolve(strict=True); assert m.stat().st_size==SIZE and digest(m)==SHA
    before=m.stat()
    cases=[]
    for cache,prefetch in [(0,0),(4*1024*1024,0),(32*1024*1024,1)]:
        flags=["--expert-cache",str(cache),"--prefetch",str(prefetch),"--expert-cpu-share","100",
               "--ram-limit",str(1024**3),"--vram-limit","0","--fit","true","--load-mode","read",
               "--placement","fixed","--overlap","false","--fallback","refuse","--ids","1","1","1"]
        p=run(m,flags)
        assert p.returncode==0,(p.stdout,p.stderr)
        ids=[int(t) for t in p.stdout.splitlines()];assert ids and len(ids)<=2
        req=re.search(r"ALTRA expert-controls (.*)",p.stderr)
        obs=re.search(r"ALTRA expert-observed (.*)",p.stderr)
        assert req and obs,(p.stdout,p.stderr)
        def fields(v):return dict(x.split("=",1) for x in v.group(1).split("; "))
        requested,effective=fields(req),fields(obs)
        assert int(requested["effective_cache_limit_bytes"])==cache and int(requested["requested_cache_bytes"])==cache
        assert requested["prefetch"]==str(bool(prefetch)).lower()
        assert int(requested["effective_ram_limit_bytes"])<=1024**3
        assert requested["cpu_share_percent"]=="100" and requested["requested_fallback"]=="refuse"
        assert requested["load_mode"]=="read" and requested["overlap"]=="false" and requested["vram_bytes"]=="0"
        assert 0<=int(effective["resident_cache_bytes"])<=cache and int(effective["direct_reads"])>0
        assert int(effective["gpu_pairs"])==0 and effective["cpu_share_percent"]=="100"
        if not prefetch:assert all(int(effective[k])==0 for k in ["prefetch_queued","prefetch_bytes","cache_reads","resident_cache_bytes"])
        if cases:assert ids==cases[0]["ids"],(ids,cases)
        cases.append({"ids":ids,"requested":requested,"observed":effective})
    assert m.stat().st_ino==before.st_ino and m.stat().st_size==before.st_size and m.stat().st_mtime_ns==before.st_mtime_ns and digest(m)==SHA
    # Positive admissions are workload/timing dependent; no manufactured cache
    # hit or movement. The measured result remains visible as a distinct gate.
    last=cases[-1]["observed"]
    receipt.update(full_model_verified=True,model_sha256=SHA,original_unchanged=True,cases=cases,
                   actual_prefetch_movement_observed=int(last["prefetch_bytes"])>0,
                   actual_cache_hit_observed=int(last["cache_reads"])>0,
                   full_physical_gpu_or_mlock_qualification=False)
    a.output.write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
