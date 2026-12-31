#!/usr/bin/env python3
"""Exact ordinary Tiny lookup proposal/target parity; no speed claim."""
import argparse,hashlib,json,subprocess
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def suffix(h,depth,bound):
    for n in range(min(bound,len(h)-1),0,-1):
        tail=len(h)-n
        for pos in range(tail-1,-1,-1):
            if h[pos:pos+n]==h[tail:] and min(tail,pos+n+depth)>pos+n:return h[pos+n:min(tail,pos+n+depth)]
    return []
def repeat(h,depth):
    for p in range(1,min(8,len(h)//2)+1):
        if h[-2*p:-p]==h[-p:]:return [h[-p+i%p] for i in range(depth)]
    return []
def main(a):
    assert digest(a.model)==SHA
    def run(*args,ok=True):
        r=subprocess.run([str(a.binary),*map(str,args)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(args[:16],r.returncode,r.stderr[-1500:])
        if not ok:assert not r.stdout
        return r
    cases=[("long-suffix",[1,2,3,4,5,9,1,2,3,4,5]),("repeat",[1,9038,2501,9038,2501]),("ordinary",[1,9038,2501]),("period-one",[1]*12)]
    results=[]
    for label,prompt in cases:
        base=["generate","--model",a.model,"--sha256",SHA,"--context",128,"--max-tokens",12]
        tail=["--ids",*prompt]
        expected=list(map(int,run(*base,*tail).stdout.split()))
        for mode in ["lookup","lookup-suffix","lookup-repeat","lookup-adaptive"]:
            r=run(*base,"--spec-type",mode,"--draft-depth",4,"--trace","true",*tail)
            rows=[json.loads(x) for x in r.stdout.splitlines()]
            finish=rows.pop();assert finish["type"]=="optimization_finish" and finish["token_ids"]==expected and not finish["speed_claimed"]
            history=prompt[:];proposed=accepted=0;candidate_widths=[];selected_widths=[];pressure_events=0
            while rows:
                limit=min(4,12-(len(history)-len(prompt)))
                candidate=repeat(history,limit) if mode=="lookup-repeat" else suffix(history,limit,4 if mode=="lookup" else 16)
                if mode=="lookup-adaptive":
                    control=rows.pop(0);assert control["type"]=="adaptive_width" and control["candidate_ids"]==candidate and control["candidate_width"]==len(candidate)
                    width=control["selected_width"];assert 0<=width<=len(candidate) and control["elapsed_ns"]>0
                    if control["pressure"]:assert width==0;pressure_events+=1
                    if len(selected_widths)<2:assert width==0 # two measured ordinary windows first
                    selected_widths.append(width);candidate_widths.append(len(candidate));candidate=candidate[:width]
                row=rows.pop(0);assert row["type"]=="lookup_window" and row["proposed_ids"]==candidate
                actual=row["committed_ids"];assert actual==expected[len(history)-len(prompt):len(history)-len(prompt)+len(actual)]
                n=0
                for left,right in zip(candidate,actual):
                    if left!=right:break
                    n+=1
                assert n==row["accepted_prefix"]
                if n<len(candidate) and n<len(actual):assert actual[n]!=candidate[n] and len(actual)==n+1
                proposed+=len(candidate);accepted+=n;history+=actual
            assert history==prompt+expected and finish["proposed_tokens"]==proposed and finish["accepted_tokens"]==accepted
            plain=run(*base,"--spec-type",mode,"--draft-depth",4,*tail)
            assert list(map(int,plain.stdout.split()))==expected
            results.append(dict(case=label,mode=mode,ids=expected,proposed=proposed,accepted=accepted,adaptive_candidate_widths=candidate_widths,adaptive_selected_widths=selected_widths,pressure_events=pressure_events))
    assert any(x["mode"]=="lookup-repeat" and x["proposed"] for x in results)
    assert any(x["mode"]=="lookup-suffix" and x["proposed"] for x in results)
    assert any(x["mode"]=="lookup-adaptive" and any(x["adaptive_candidate_widths"]) for x in results)
    base=["generate","--model",a.model,"--sha256",SHA,"--context",128,"--max-tokens",8]
    for flags in [["--spec-type","mtp"],["--spec-type","dflash"],["--spec-type","eagle"],["--spec-type","lookup-repeat","--draft-depth",0],["--spec-type","lookup-adaptive","--draft-depth",5],["--spec-type","lookup-adaptive","--draft-depth",4,"--draft-device","gpu"],["--spec-type","lookup-suffix","--draft-depth",4,"--draft-threads",2],["--spec-type","lookup-repeat","--draft-depth",4,"--batch-size",4]]:
        run(*base,*flags,"--ids",1,ok=False)
    assert digest(a.model)==SHA
    report=dict(schema=1,binary_sha256=digest(a.binary),model_sha256=SHA,independent_proposal_oracle=True,actual_native_tests=results,refusals=8,source_unchanged=True,
                adaptive_selected_nonzero=any(any(x["adaptive_selected_widths"]) for x in results),learned_draft_or_gpu_qualified=False,speed_claimed=False)
    a.output.write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("binary","model","output"):p.add_argument("--"+k,type=Path,required=True)
    main(p.parse_args())
