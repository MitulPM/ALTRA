#!/usr/bin/env python3
"""Independent paired native model hashing and exact dense graph/state witness.

No protected or user model is modified. Timing is host-local, fresh-process,
interleaved, with uncontrolled page cache; retained capacity is checked by the
native regression, not inferred as a measured allocation count.
"""
import argparse,hashlib,json,statistics,subprocess,tempfile,time,os
from pathlib import Path
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
LFM="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(bin,*args):
    p=subprocess.run([bin,*map(str,args)],capture_output=True,timeout=300)
    assert p.returncode==0,(args[0],p.returncode,p.stderr[-1200:])
    return json.loads(p.stdout)
def sample(bin,model,expected):
    # wait4 returns the actual child's peak RSS on Linux, not a
    # cumulative maximum across previous runs or a sampled estimate.
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        t=time.monotonic_ns()
        p=subprocess.Popen([bin,"verify-model",model,expected],stdout=out,stderr=err)
        try:
            end=time.monotonic()+180
            while True:
                pid,status,usage=os.wait4(p.pid,os.WNOHANG)
                if pid:
                    p.returncode=os.waitstatus_to_exitcode(status);break
                if time.monotonic()>end:raise TimeoutError("verify-model")
                time.sleep(.001)
            ns=time.monotonic_ns()-t
            out.seek(0);err.seek(0)
            assert p.returncode==0,(p.returncode,err.read()[-500:])
            obj=json.load(out)
            assert obj["sha256"]==expected and obj["bytes"]==model.stat().st_size and obj["expected_match"] and not obj["runtime_validated"]
            return {"elapsed_ns":ns,"peak_rss_kib":usage.ru_maxrss,"receipt":obj}
        finally:
            if p.returncode is None:p.kill();p.wait(timeout=5)

def verify(base,candidate,tiny,lfm,pairs):
    report={"schema":1,"base_binary_sha256":sha(base),"candidate_binary_sha256":sha(candidate),
            "scope":"actual Linux CPU model integrity and exact LFM recipe parity; no GPU or universal timing claim",
            "cache_controlled":False,"models":[]}
    for model,expected in ((tiny,TINY),(lfm,LFM)):
        assert sha(model)==expected
        runs=[]
        for i in range(pairs):
            row={}
            for name,bin in ([("base",base),("candidate",candidate)] if i%2==0 else [("candidate",candidate),("base",base)]):
                row[name]=sample(bin,model,expected)
            assert row["base"]["receipt"]==row["candidate"]["receipt"]
            runs.append(row)
        assert sha(model)==expected
        stats={name:{"median_ns":statistics.median(x[name]["elapsed_ns"] for x in runs),
                     "median_peak_rss_kib":statistics.median(x[name]["peak_rss_kib"] for x in runs)}
               for name in ("base","candidate")}
        report["models"].append({"model_sha256":expected,"bytes":model.stat().st_size,"paired_runs":runs,"summary":stats,
                                 "same_full_sha":True,"source_unchanged":True})
    # Actual compiled graph and state serialization, comparing every logit
    # F32 bit at each prediction boundary against the exact prior binary.
    cases=[]
    for prompt,steps in (([124894],2),([124894,35808],1)):
        before=call(base,"lfm-contract-generate",lfm,LFM,"free",steps,len(prompt),*prompt)
        after=call(candidate,"lfm-contract-generate",lfm,LFM,"free",steps,len(prompt),*prompt)
        assert before["generated_or_replayed_ids"]==after["generated_or_replayed_ids"] and len(after["predictions"])==steps
        rows=[]
        for a,b in zip(before["predictions"],after["predictions"]):
            assert a["state_sha256"]==b["state_sha256"] and a["state_bytes"]==b["state_bytes"]
            u=a["prediction"];v=b["prediction"]
            assert u["logits_f32le_hex"]==v["logits_f32le_hex"]
            raw=bytes.fromhex(v["logits_f32le_hex"])
            assert len(raw)==128000*4 and hashlib.sha256(raw).hexdigest()==v["logits_f32le_sha256"]
            assert u["greedy_id"]==v["greedy_id"] and u["target_id"]==v["target_id"]
            rows.append({"token":v["target_id"],"state_sha256":b["state_sha256"],"state_bytes":b["state_bytes"],
                         "logits_sha256":v["logits_f32le_sha256"],"exact_logits":128000})
        cases.append({"prompt":prompt,"output":after["generated_or_replayed_ids"],"rows":rows})
    report["lfm_graph_cases"]=cases
    assert sha(lfm)==LFM
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"mutated";raw=tiny.read_bytes();p.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        observed=sha(p)
        for bin in (base,candidate):
            rc=subprocess.run([bin,"verify-model",p,TINY],capture_output=True,timeout=120)
            assert rc.returncode==2
            out=json.loads(rc.stdout)
            assert out["sha256"]==observed and not out["expected_match"]
            assert call(bin,"verify-model",p,observed)["expected_match"]
        assert sha(tiny)==TINY and sha(p)==observed
    report["mutated_exact_digest_refused_for_original_sha"]=True
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("base","candidate","tiny","lfm"):p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--pairs",type=int,default=5)
    a=p.parse_args();assert 3<=a.pairs<=10
    print(json.dumps(verify(a.base.resolve(),a.candidate.resolve(),a.tiny.resolve(),a.lfm.resolve(),a.pairs),indent=2))
