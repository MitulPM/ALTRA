#!/usr/bin/env python3
"""Actual separate LFM CPU Q8 prefill/decode worker counts, not metadata."""
import argparse,hashlib,json,os,subprocess
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,model,tiny):
    assert digest(model)==SHA
    with model.open("rb") as f:_,ts,_,_,_,_=parse(f.read(16*1024*1024))
    matrices=[dims for name,(dims,code,off) in ts.items() if name.startswith("blk.") and code==8]
    assert all(len(dims)==2 for dims in matrices) and len(matrices)>150
    graph_matvecs=len(matrices);graph_rows=sum(d[1] for d in matrices);head_rows=ts["token_embd.weight"][0][1]
    allowed=sorted(os.sched_getaffinity(0));assert len(allowed)>=2
    mask=",".join(map(str,allowed[:2]))
    def cli(*args,ok=True,prefix=("taskset","-c",mask),timeout=300):
        r=subprocess.run([*prefix,str(binary),*map(str,args)],capture_output=True,timeout=timeout)
        assert r.returncode==(0 if ok else 2),(args[0],r.returncode,r.stderr[-1200:],r.stdout[:200])
        if not ok:assert not r.stdout
        return r
    def opts(workers=1,steps=2,path=model,sha=SHA,mode="fast"):
        return ["--model",path,"--sha256",sha,"--mode",mode,"--context",8,"--max-tokens",steps,"--threads",workers,"--ids",124894,585]
    base=cli("generate",*opts()).stdout
    assert len(base.split())==2
    rows=[]
    for pre,dec in [(2,1),(1,2)]:
        r=cli("cpu-policy-run",mask,pre,"inherit","inherit","cpu","cpu",*opts(dec))
        assert r.stdout==base
        obs=[json.loads(line.split("ALTRA cpu-phase-dispatch ",1)[1]) for line in r.stderr.decode().splitlines() if line.startswith("ALTRA cpu-phase-dispatch ")]
        assert len(obs)==1;obs=obs[0]
        assert obs["model_sha256"]==SHA and obs["pool_width"]>=2 and obs["actual_joined_task_partition_counts"] and not obs["physical_simultaneity_measured"] and not obs["host_settings_changed"] and not obs["fallback"] and obs["prefill_includes_first_logits"]
        for phase,count,positions,matvecs,expected_rows in [("prefill",pre,2,2*graph_matvecs+1,2*graph_rows+head_rows),("decode",dec,1,graph_matvecs+1,graph_rows+head_rows)]:
            x=obs[phase];assert x["requested_workers"]==count and x["positions"]==positions and x["q8_matvecs"]==matvecs and x["rows_committed"]==expected_rows,(phase,x,matvecs,expected_rows)
            assert x["serial_matvecs"]==(matvecs if count==1 else 0)
            assert x["joined_task_partitions"]==(matvecs*count if count>1 else 0)
            expected=count if count>1 else 0
            assert x["min_joined_partitions_per_parallel_matvec"]==x["max_joined_partitions_per_parallel_matvec"]==expected
        rows.append(obs)
    denied=[
        (mask,3,"inherit","inherit","cpu","cpu",opts(1)),
        (mask,1,"inherit","inherit","cpu","cpu",opts(3)),
        (mask,2,"spread","inherit","cpu","cpu",opts()),
        (mask,2,"inherit","high","cpu","cpu",opts()),
        (mask,2,"inherit","inherit","gpu","cpu",opts()),
        (mask,2,"inherit","inherit","cpu","cpu",opts(1,steps=1)),
        (mask,2,"inherit","inherit","cpu","cpu",opts(1,mode="compat")),
        (mask,2,"inherit","inherit","cpu","cpu",opts(1,path=tiny,sha="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6")),
    ]
    for a,b,c,d,e,f,g in denied:cli("cpu-policy-run",a,b,c,d,e,f,*g,ok=False)
    assert digest(model)==SHA and sorted(os.sched_getaffinity(0))==allowed
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=SHA,inherited_mask=mask,exact_raw_output_ids=list(map(int,base.split())),actual_independent_phase_dispatch=rows,graph_matvecs_per_position=graph_matvecs,graph_rows_per_position=graph_rows,head_rows=head_rows,refusals=len(denied),unchanged_source_and_caller_affinity=True,physical_thread_simultaneity_claimed=False)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--dense",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);a=p.parse_args();print(json.dumps(verify(a.binary.resolve(),a.dense.resolve(),a.tiny.resolve()),sort_keys=True))
