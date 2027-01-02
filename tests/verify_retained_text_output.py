#!/usr/bin/env python3
"""Matched ordinary CPU text output and retained artifact read accounting.

Uses real model files, independent procfs sampling, and disposable replacement.
Sampled read counts are lower bounds, not exact syscall totals. Elapsed independent measurements
are paired but do not control disk caches, thermal conditions or host noise.
"""
import argparse, hashlib, json, os, shutil, signal, statistics, subprocess, tempfile, time
from pathlib import Path

TINY = "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
LFM = "1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def args(binary, model, sha, mode, prompt, output="text"):
    return [str(binary), "generate", "--model", str(model), "--sha256", sha,
            "--mode", mode, "--context", "128", "--max-tokens", "1",
            "--prompt", prompt, "--output", output]

def run(cmd, timeout=180):
    start=time.monotonic_ns()
    p=subprocess.run(cmd, capture_output=True, timeout=timeout)
    return p,time.monotonic_ns()-start

def sampled(cmd,model):
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        p=subprocess.Popen(cmd,stdout=out,stderr=err)
        path=Path("/proc")/str(p.pid);rows=[];mapped=False
        end=time.monotonic()+180
        try:
            while p.poll() is None:
                if time.monotonic()>end:raise TimeoutError(cmd)
                try:
                    data=dict(x.split(":",1) for x in (path/"io").read_text().splitlines())
                    rows.append(int(data["rchar"]))
                    mapped|=str(model) in (path/"maps").read_text()
                except (OSError,ValueError,KeyError):pass
                time.sleep(.001)
            out.seek(0);err.seek(0)
            assert p.returncode==0,err.read()[-1000:]
            assert rows and mapped
            return out.read(),dict(observations=len(rows),max_observed_process_rchar=max(rows),actual_model_mapping_seen=mapped)
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=5)

def replace_during_mapping(binary, model, sha):
    # Tiny file only; do not copy or mutate the caller's original artifact.
    with tempfile.TemporaryDirectory(prefix="altra-retained-text-") as td:
        root=Path(td); src=root/"model.gguf"; shutil.copyfile(model,src)
        new=root/"replacement";new.write_bytes(b"not a model")
        cmd=args(binary,src,sha,"scalar","Once upon a time,")
        p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            end=time.monotonic()+15;seen=False
            while p.poll() is None and time.monotonic()<end:
                try:
                    if str(src) in (Path("/proc")/str(p.pid)/"maps").read_text():
                        os.kill(p.pid,signal.SIGSTOP)
                        # Wait for the actual stop before changing the pathname.
                        _,status=os.waitpid(p.pid,os.WUNTRACED)
                        assert os.WIFSTOPPED(status)
                        os.replace(new,src);seen=True
                        os.kill(p.pid,signal.SIGCONT);break
                except FileNotFoundError:break
            stdout,stderr=p.communicate(timeout=30)
            assert seen and p.returncode!=0 and not stdout,(seen,p.returncode,stdout,stderr[-500:])
            assert src.read_bytes()==b"not a model"
            return {"actual_mapping_seen":True,"replacement_refused":True,"exit":p.returncode,"stdout_bytes":len(stdout)}
        finally:
            if p.poll() is None:
                p.kill();p.wait(timeout=5)
            for f in (p.stdout,p.stderr):f.close()

def verify(base,candidate,model,sha,mode,prompt,pairs):
    assert digest(model)==sha
    commands=[args(b,model,sha,mode,prompt) for b in (base,candidate)]
    outputs=[sampled(c,model) for c in commands]
    assert outputs[0][0]==outputs[1][0] and outputs[0][0],outputs
    a,z=(x[1] for x in outputs)
    assert a["max_observed_process_rchar"]-z["max_observed_process_rchar"]>=model.stat().st_size*0.75,(a,z)
    times=[]
    for i in range(pairs):
        row={}
        for j in ([0,1] if i%2==0 else [1,0]):
            p,t=run(commands[j]);assert p.returncode==0 and p.stdout==outputs[0][0],p.stderr[-500:]
            row[("base","candidate")[j]]=t
        times.append(row)
    bad=commands[1].copy();bad[bad.index("--sha256")+1]="0"*64
    p,_=run(bad);assert p.returncode!=0 and not p.stdout
    assert digest(model)==sha
    return dict(model_sha256=sha,model_bytes=model.stat().st_size,mode=mode,prompt=prompt,
                exact_output_sha256=hashlib.sha256(outputs[0][0]).hexdigest(),base=a,candidate=z,
                observed_process_read_lower_bound_difference=a["max_observed_process_rchar"]-z["max_observed_process_rchar"],pairs=times,
                base_median_ns=statistics.median(x["base"] for x in times),
                candidate_median_ns=statistics.median(x["candidate"] for x in times),
                wrong_digest_refused=True,cache_controlled=False,physical_gpu_qualified=False)

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("base",type=Path);ap.add_argument("candidate",type=Path)
    ap.add_argument("--tiny",type=Path,required=True);ap.add_argument("--lfm",type=Path);ap.add_argument("--pairs",type=int,default=5);ap.add_argument("--lfm-pairs",type=int,default=3)
    a=ap.parse_args();base=a.base.resolve();candidate=a.candidate.resolve();tiny=a.tiny.resolve()
    assert Path("/proc/self/io").exists() and a.pairs>0 and a.lfm_pairs>0
    result=dict(schema=1,base_binary_sha256=digest(base),candidate_binary_sha256=digest(candidate),
                tiny=verify(base,candidate,tiny,TINY,"scalar","Once upon a time,",a.pairs),
                source_replacement=replace_during_mapping(candidate,tiny,TINY))
    if a.lfm:result["lfm"]=verify(base,candidate,a.lfm.resolve(),LFM,"scalar","Hello",a.lfm_pairs)
    print(json.dumps(result,indent=2))
