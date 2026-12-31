#!/usr/bin/env python3
"""Actual whole Tiny scalar graph vs lossless scale/payload-plane output head."""
import hashlib,json,os,statistics,subprocess,sys,tempfile,time
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
HEAD_BYTES=9_792_000
CAP=512*1024*1024
WORKLOADS={"short":[1,9038,2501],"long":[1]+[9038,2501,263]*8}
STEPS=8
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,model):
    bd=digest(binary);assert digest(model)==SHA
    cpu=min(os.sched_getaffinity(0)); base=["taskset","-c",str(cpu),str(binary)]
    cases=[]
    def native(mode,ids,cap=CAP,sha=SHA,refuse=False):
        with tempfile.TemporaryDirectory(prefix="altra-packed-head") as d:
            cmd=[*base,"tiny-packed-head-run",str(model),sha,mode,str(cap),str(STEPS),"--ids",*map(str,ids)]
            stdout=Path(d)/"stdout";stderr=Path(d)/"stderr"
            with stdout.open("wb") as out,stderr.open("wb") as err:
                start=time.monotonic()
                proc=subprocess.Popen(cmd,stdout=out,stderr=err)
                while True:
                    pid,status,usage=os.wait4(proc.pid,os.WNOHANG)
                    if pid:break
                    if time.monotonic()-start>150:
                        proc.kill();_,status,usage=os.wait4(proc.pid,0)
                        proc.returncode=os.waitstatus_to_exitcode(status)
                        raise TimeoutError(cmd[:4])
                    time.sleep(.01)
                proc.returncode=os.waitstatus_to_exitcode(status)
                wall=time.monotonic()-start
            output=stdout.read_bytes();error=stderr.read_bytes()
            if refuse:
                assert proc.returncode==2 and not output,(proc.returncode,output[:200],error[-300:])
                return
            assert proc.returncode==0,(proc.returncode,error[-1000:])
            x=json.loads(output)
            x["observed_max_rss_kib"]=usage.ru_maxrss;x["fresh_process_wall_seconds"]=wall
            assert x["model_sha256"]==SHA and x["layout"]==mode and x["worker_count"]==1
            assert x["head_rows"]==32000 and x["head_cols"]==288 and x["head_bytes"]==HEAD_BYTES
            assert x["actual_positions"]==len(ids)+len(x["token_ids"])-1==len(x["trace"])==len(x["graph_step_ns"])
            assert x["actual_packed_head_calls"]==(x["actual_positions"] if mode=="soa-v1" else 0)
            assert x["extra_workspace_bytes"]==(HEAD_BYTES if mode=="soa-v1" else 0)
            assert x["graph_ns"]==sum(x["graph_step_ns"])>0 and x["graph_plus_prepare_ns"]==x["graph_ns"]+x["prepare_ns"]
            assert x["observed_max_rss_kib"]>0 and x["fresh_process_wall_seconds"]>0
            assert not x["fallback"] and not x["default_changed"] and not x["float_expansion"]
            assert len(x["raw_head_sha256"])==len(x["execution_head_sha256"])==64
            if mode=="soa-v1":assert x["raw_head_sha256"]!=x["execution_head_sha256"] and x["prepare_ns"]>0
            else:assert x["raw_head_sha256"]==x["execution_head_sha256"]
            return x
    for name,ids in WORKLOADS.items():
        ordinary=subprocess.run([*base,"generate","--model",str(model),"--sha256",SHA,"--mode","scalar","--context","128","--max-tokens",str(STEPS),"--ids",*map(str,ids)],capture_output=True,timeout=120,check=True)
        expected=list(map(int,ordinary.stdout.split()))
        pairs=[]
        for order in [("aos-v1","soa-v1"),("soa-v1","aos-v1"),("aos-v1","soa-v1"),("soa-v1","aos-v1")]:
            m={x:native(x,ids) for x in order};a=m["aos-v1"];b=m["soa-v1"]
            assert a["trace"]==b["trace"] and a["token_ids"]==b["token_ids"]==expected
            assert a["raw_head_sha256"]==b["raw_head_sha256"]
            assert b["workspace_reserved_bytes"]-a["workspace_reserved_bytes"]==b["joint_admitted_bytes"]-a["joint_admitted_bytes"]==HEAD_BYTES
            pairs.append({"order":order,"reference":a,"candidate":b})
            print(f"{name} {order}: graph + preparation {a['graph_plus_prepare_ns']/1e6:.1f}/{b['graph_plus_prepare_ns']/1e6:.1f}ms",file=sys.stderr,flush=True)
        def median(mode,k):return statistics.median(p[mode][k] for p in pairs)
        ratio=median("candidate","graph_plus_prepare_ns")/median("reference","graph_plus_prepare_ns")
        # Cost of validation and preparation included, no default promotion even if bounded gate passes.
        qualifies=ratio<=0.95 and all(p["candidate"]["graph_plus_prepare_ns"]<p["reference"]["graph_plus_prepare_ns"] for p in pairs)
        cases.append({"workload":name,"input_ids":ids,"expected_ordinary_ids":expected,"pairs":pairs,"candidate_over_reference_median_graph_plus_prepare":ratio,"passes_predeclared_time_gate":qualifies,
                      "reference_median_rss_kib":median("reference","observed_max_rss_kib"),"candidate_median_rss_kib":median("candidate","observed_max_rss_kib")})
    for mode,ids,cap,sha in [("unknown",[1],CAP,SHA),("soa-v1",[32000],CAP,SHA),("soa-v1",[1],1,SHA),("soa-v1",[1],CAP,"0"*64),("soa-v1",[1]*121,CAP,SHA)]:
        native(mode,ids,cap,sha,True)
    totalqual=all(c["passes_predeclared_time_gate"] for c in cases)
    assert digest(model)==SHA and digest(binary)==bd
    return {"schema":1,"binary_sha256":bd,"model_sha256":SHA,"cpu_affinity":[cpu],"single_worker":True,"host_noise_controlled":False,"actual_fresh_graph_pairs":8,"whole_graph_bitwise_equal":True,"actual_refusals":5,"cases":cases,"minimum_median_gain_percent":5,"all_pairs_must_improve":True,"preparation_included":True,
            "candidate_decision":"eligible-for-further-qualification-only" if totalqual else "reject-packed-head-performance-promotion-retain-aos-reference","default_changed":False,"physical_gpu_claimed":False,"source_unchanged":True}
if __name__=="__main__":
    print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
