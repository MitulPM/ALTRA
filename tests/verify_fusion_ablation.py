#!/usr/bin/env python3
"""Actual matched LFM fast/fused whole-token diagnostic; no promotion."""
import argparse,hashlib,json,os,re,statistics,subprocess,time
from pathlib import Path
SHA="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main(a):
    assert sha(a.model)==SHA
    cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>=a.workers
    cpu_list=",".join(map(str,cpus[:a.workers]))
    def run(*args,ok=True):
        r=subprocess.run(["taskset","-c",cpu_list,str(a.binary),*map(str,args)],capture_output=True,timeout=300)
        assert (r.returncode==0)==ok,(args[:8],r.returncode,r.stderr[-1500:])
        if not ok:assert not r.stdout
        return r
    report=dict(schema=1,binary_sha256=sha(a.binary),model_sha256=SHA,workers=a.workers,affinity_count=len(cpus[:a.workers]),minimum_benefit_fraction=0.05,predeclared_selection="exact parity and every paired compute time at least five percent better for both workloads; never automatically promote",cases=[])
    def save():a.output.write_text(json.dumps(report,indent=2)+"\n")
    # Short and longer frozen bounded raw-token inputs. Explicit same schedule,
    # output count, arithmetic, workers, artifact and context within each pair.
    for name,ids in [("short",[124894]),("longer",[124894,1,10,16,22,229,25,358])]:
        started=time.monotonic_ns();r=run("lfm-fusion-ablation",a.model,SHA,2,a.workers,"profile",*ids);wall=time.monotonic_ns()-started
        doc=json.loads(r.stdout);assert doc["binary_sha256"]==report["binary_sha256"] and doc["model_sha256"]==SHA
        assert doc["workers"]==a.workers and doc["prompt_count"]==len(ids) and doc["context"]==len(ids)+2
        assert not doc["capture_available"] and not doc["automatic_promotion"] and not doc["physical_gpu_qualified"] and doc["resident_model_shared"]
        passes=doc["passes"];assert [p["mode"] for p in passes]==["separate","paired","paired","separate","separate","paired"]
        first=passes[0];same=True;fractions=[];cap=doc["context"]
        reserve=((cap+15)//16)*8*512*16*8+30*3*2048*4
        assert doc["mapped_bytes"]==a.model.stat().st_size and doc["reserved_state_bytes"]==reserve and doc["admitted_workspace_bytes"]==reserve+256*1024*1024
        for p in passes:
            rows=p["boundaries"];expected_pos=len(ids)+len(p["token_ids"])-1
            assert p["position"]==expected_pos==len(rows)
            assert p["completed_projection_pairs"]==(30*len(p["token_ids"]) if p["mode"]=="paired" else 0)
            assert 0<p["whole_token_compute_ns"]<=p["diagnostic_wall_ns"]
            assert 30*3*2048*4<=p["actual_state_payload_bytes"]<=reserve
            for i,row in enumerate(rows,1):
                assert row["position"]==i and row["head_executed"]==(i>=len(ids))
                for k in ("raw_kv_sha256","committed_recurrent_sha256"):assert re.fullmatch(r"[a-f0-9]{64}",row[k])
                if row["head_executed"]:assert re.fullmatch(r"[a-f0-9]{64}",row["full_logits_sha256"])
                else:assert row["full_logits_sha256"] is None
            same &= all(p[k]==first[k] for k in ("token_ids","position","boundaries","actual_state_payload_bytes"))
        for i in (0,2,4):
            pair=passes[i:i+2];off=next(x["whole_token_compute_ns"] for x in pair if x["mode"]=="separate");on=next(x["whole_token_compute_ns"] for x in pair if x["mode"]=="paired")
            fractions.append((off-on)/off)
        wins=all(f>=0.05 for f in fractions)
        assert doc["all_actual_state_and_logits_and_output_exact"]==same and doc["every_pair_at_least_five_percent_benefit"]==wins and doc["candidate_eligible_on_this_host"]==(wins and same)
        # Independently invoke the existing ordinary default fast CPU graph on
        # exact same raw IDs/context/worker count, outside measured pairs.
        ordinary=run("generate","--model",a.model,"--sha256",SHA,"--context",cap,"--max-tokens",2,"--mode","fast","--threads",a.workers,"--ids",*ids)
        ordinary_ids=list(map(int,ordinary.stdout.split()));assert ordinary_ids==first["token_ids"]
        report["cases"].append(dict(name=name,prompt_ids=ids,actual=doc,wall_ns_including_admission=wall,paired_benefit_fractions=fractions,median_benefit_fraction=statistics.median(fractions),ordinary_fast_ids_exact=True));save()
    report["candidate_eligible_on_both_workloads"]=all(c["actual"]["candidate_eligible_on_this_host"] for c in report["cases"])
    report["automatic_promotion"]=False
    missing="/nonexistent-altra-dense-model.gguf"
    for s,w,mode,ids,digest in [(2,1,"capture",[1],SHA),(2,3,"profile",[1],SHA),(0,1,"profile",[1],SHA),(5,1,"profile",[1],SHA),(2,1,"profile",[128000],SHA),(2,1,"profile",[1]*17,SHA),(2,1,"profile",[1],"0"*64)]:
        run("lfm-fusion-ablation",missing,digest,s,w,mode,*ids,ok=False)
    assert sha(a.model)==SHA;report["unsupported_refusals"]=7;report["source_unchanged"]=True;save()
    print(json.dumps(report,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("binary","model","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--workers",type=int,choices=[1,2],default=2)
    main(p.parse_args())
