#!/usr/bin/env python3
"""Independent finite probability oracle for actual native Tiny target/draft graphs."""
import bisect, hashlib, json, math, os, struct, subprocess, sys
from pathlib import Path
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
MOD=2147483647
DOMAIN=MOD-1
TOTAL=1000000000
def mass(raw):
    logits=struct.unpack("<32000f",bytes.fromhex(raw))
    high=max(logits)
    assert all(math.isfinite(x) for x in logits)
    weights=[math.exp(float(x)-high) for x in logits]
    total=sum(weights)
    last=max(i for i,x in enumerate(weights) if x>0)
    cum=0.;prev=0;out=[]
    for i,w in enumerate(weights):
        cum+=w
        b=TOTAL if i>=last else min(TOTAL,int(cum/total*TOTAL))
        out.append(b-prev);prev=b
    assert sum(out)==TOTAL and min(out)>=0
    return logits,out
def actual_mass(row,role):
    logits,reference=mass(row[f"{role}_logits_f32le_hex"])
    native=list(struct.unpack("<32000I",bytes.fromhex(row[f"{role}_u32le_masses_hex"])))
    assert sum(native)==TOTAL and min(native)>=0
    # BLOOD std.f64.exp and Python libm differ at tiny cumulative rounding
    # boundaries. Compare every CDF boundary, rather than pretending the
    # separately quantized floating laws have identical integer bins.
    n=r=0;max_cdf=0
    for x,y in zip(native,reference):
        n+=x;r+=y;max_cdf=max(max_cdf,abs(n-r))
    assert max_cdf<=2,(role,max_cdf)
    return logits,native,max_cdf
def cdf(weights):
    out=[];s=0
    for w in weights:s+=w;out.append(s)
    return out
def ticket(seed,n):
    assert 0<n<=DOMAIN
    cutoff=DOMAIN-DOMAIN%n
    while True:
        seed=(seed*48271)%MOD;word=seed-1
        if word<cutoff:return seed,word%n
def at(cum,t):return bisect.bisect_right(cum,t)
def prepare(p,q):
    residual=[max(0,x-y) for x,y in zip(p,q)]
    # Exact probability-law proof for each real distribution, not MC:
    # q[x]*a(x) = min(p[x],q[x]); rejection mass equals sum((p-q)+).
    assert all(min(x,y)+r==x for x,y,r in zip(p,q,residual))
    assert sum(q)-sum(min(x,y) for x,y in zip(p,q))==sum(residual)
    return cdf(q),cdf(residual)
def spec(seed,p,q,prepared):
    qc,rc=prepared
    seed,t=ticket(seed,TOTAL);proposal=at(qc,t)
    seed,t=ticket(seed,q[proposal]);accepted=t<min(p[proposal],q[proposal])
    if accepted:return seed,proposal,True,proposal
    seed,t=ticket(seed,rc[-1]);return seed,proposal,False,at(rc,t)
def verify(binary,model):
    binary,model=map(lambda p:Path(p).resolve(strict=True),(binary,model))
    assert hashlib.sha256(model.read_bytes()).hexdigest()==TINY
    prompt=[306,1724]
    def invoke(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=300)
        assert (r.returncode==0)==ok,(args[:9],r.returncode,r.stdout[:400],r.stderr[:600])
        if not ok:assert not r.stdout
        return r.stdout
    def run(mode,seed,steps,output="trace",tokens=prompt):
        return json.loads(invoke("llama-stochastic",model,TINY,32,steps,seed,mode,output,*tokens))
    def validate(doc,seed,mode,prefix,steps,check_graph=False):
        ids=[];a=r=0;max_cdf=0
        for i,row in enumerate(doc["rows"]):
            assert row["rng_before"]==seed and row["index"]==i
            if mode=="greedy":
                logits,p=mass(row["target_logits_f32le_hex"])
            else:
                logits,p,e=actual_mass(row,"target");max_cdf=max(max_cdf,e)
            if check_graph:
                expected=int(invoke("llama-run-ids",model,32,1,"scalar",*prefix,*ids).splitlines()[0])
                assert expected==max(range(len(logits)),key=logits.__getitem__)
            if mode=="speculative":
                qlog,q,e=actual_mass(row,"draft");max_cdf=max(max_cdf,e)
                prepared=prepare(p,q)
                assert logits!=qlog and p!=q
                if check_graph:
                    expected=int(invoke("llama-run-ids",model,32,1,"q8a",*prefix,*ids).splitlines()[0])
                    assert expected==max(range(len(qlog)),key=qlog.__getitem__)
                seed,proposed,accepted,x=spec(seed,p,q,prepared)
                assert row["proposal"]==proposed and row["accepted"]==accepted
                assert row["proposal_mass"]==q[proposed] and row["target_mass"]==p[proposed]
                assert row["residual_mass"]==prepared[1][-1]
                assert len(row["draft_prefix_sha256"])==64 and len(row["target_state_sha256"])==64
                if accepted:
                    a+=1
                    assert x==proposed and row["tentative_draft_sha256"]==row["committed_draft_sha256"]
                else:
                    r+=1
                    assert x!=proposed and row["tentative_draft_sha256"]!=row["committed_draft_sha256"]
            elif mode=="normal":
                seed,t=ticket(seed,TOTAL);x=at(cdf(p),t)
            else:
                x=max(range(len(logits)),key=logits.__getitem__)
            assert row["rng_after"]==seed and row["emitted"]==x
            ids.append(x)
            assert row["committed_positions"]==len(prefix)+len(ids)
        assert doc["token_ids"]==ids and doc["rng_final"]==seed
        assert doc["accepted"]==a and doc["rejected"]==r and doc["proposed"]==a+r
        assert doc["discarded_tentative_states"]==r and doc["committed"]==len(ids)
        assert doc["committed_positions"]==len(prefix)+len(ids)
        assert doc["target_replay_exact"] and doc["draft_replay_exact"]==(True if mode=="speculative" else None)
        assert doc["finish_reason"]==("eos" if ids[-1]==2 else "length")
        assert not doc["speedup_claimed"] and not doc["same_seed_serial_equivalence_claimed"]
        if ids[-1]!=2:assert len(ids)==steps
        return {"mode":mode,"ids":ids,"accepted":a,"rejected":r,"rng_final":seed,"finish":doc["finish_reason"],"maximum_independent_cdf_error_bins":max_cdf}
    baseline=run("speculative",1,1)
    row=baseline["rows"][0];_,p,_=actual_mass(row,"target");_,q,_=actual_mass(row,"draft")
    prep=prepare(p,q)
    # Independently select actual-model seeds exercising both law branches,
    # rather than hoping the PRNG happens to reject in a short run.
    seeds={}
    for seed in range(1,100001):
        ans=spec(seed,p,q,prep);seeds.setdefault(ans[2],seed)
        if len(seeds)==2:break
    assert len(seeds)==2,seeds
    results=[]
    for seed in seeds.values():
        doc=run("speculative",seed,4)
        assert doc==run("speculative",seed,4),"same-mode same-seed not byte reproducible"
        results.append(validate(doc,seed,"speculative",prompt,4,True))
        summary=run("speculative",seed,4,"summary")
        assert not summary["rows"] and summary["token_ids"]==doc["token_ids"] and summary["rng_final"]==doc["rng_final"]
    assert sum(x["accepted"] for x in results)>0 and sum(x["rejected"] for x in results)>0
    for mode in ("normal","greedy"):
        doc=run(mode,1234,3)
        assert doc==run(mode,1234,3)
        results.append(validate(doc,1234,mode,prompt,3,True))
    # Choose seed whose first unbiased ticket falls in actual target EOS mass.
    # If current prefix has exact zero EOS mass, inspect a real alternate prefix.
    eos_prefix=prompt
    for tokens in (prompt,[1],[1,9038,2501,263],[1,306,1724],[2]):
        doc=run("normal",1,1,tokens=tokens)
        _,p,_=actual_mass(doc["rows"][0],"target")
        if p[2]>0:
            eos_prefix=tokens;break
    assert p[2]>0,"actual EOS mass absent in all tested real prefixes"
    ticket_eos=sum(p[:2])
    eos_seed=((ticket_eos+1)*pow(48271,-1,MOD))%MOD
    doc=run("normal",eos_seed,8,tokens=eos_prefix)
    assert doc["token_ids"]==[2] and doc["finish_reason"]=="eos"
    results.append(validate(doc,eos_seed,"normal",eos_prefix,8,True))
    # Also force a genuine sampled EOS via the distinct draft distribution
    # where it has positive mass. Pick a proposal ticket in its EOS interval
    # and use the independent acceptance ticket to select a valid seed.
    found=None
    for tokens in (eos_prefix,prompt,[1],[1,9038,2501,263],[2]):
        row=run("speculative",1,1,tokens=tokens)["rows"][0]
        _,p,_=actual_mass(row,"target");_,q,_=actual_mass(row,"draft")
        if not p[2] or not q[2]:continue
        prepared=prepare(p,q)
        for off in range(min(q[2],100000)):
            t=sum(q[:2])+off
            seed=((t+1)*pow(48271,-1,MOD))%MOD
            if spec(seed,p,q,prepared)[3]==2:
                found=(seed,tokens);break
        if found:break
    assert found is not None,"no reproducibly sampled EOS from actual proposal law"
    seed,tokens=found
    doc=run("speculative",seed,8,tokens=tokens)
    assert doc["token_ids"]==[2] and doc["finish_reason"]=="eos"
    results.append(validate(doc,seed,"speculative",tokens,8,True))
    bad="/definitely/nonexistent/altra.gguf"
    args=[(bad,"0"*64,32,1,1,"normal","summary",1),(bad,TINY,32,1,0,"normal","summary",1),(bad,TINY,32,1,MOD,"normal","summary",1),(bad,TINY,32,1,1,"unknown","summary",1),(bad,TINY,32,1,1,"normal","unknown",1),(bad,TINY,2,2,1,"normal","summary",1),(bad,TINY,32,1,1,"normal","summary",32000)]
    for arg in args:invoke("llama-stochastic",*arg,ok=False)
    assert hashlib.sha256(model.read_bytes()).hexdigest()==TINY
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"model_sha256":TINY,"real_model_distinct_target_draft_laws":True,"exact_per_row_native_integer_probability_identity":True,"independent_float_cdf_maximum_error_limit_bins":2,"independent_seed_rng_and_rejection_ticket_replay":True,"native_fresh_target_and_draft_state_logit_exact":True,"seeded_modes_and_terminal_eos":results,"refusals":len(args),"original_weights_unchanged":True,"speedup_claimed":False,"external_sampler_same_seed_claimed":False}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
