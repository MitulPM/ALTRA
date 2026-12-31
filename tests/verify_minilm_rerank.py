#!/usr/bin/env python3
"""Actual MiniLM bi-encoder pair scores, independent ranking and stable ties."""
import argparse,json,mmap,struct,subprocess
from pathlib import Path
import numpy as np
from verify_minilm_encoder import PIN,PINS,REV,digest,tokenizer,reference_embedding
def verify(binary,folder,google):
    assert {k:digest(folder/k) for k in PINS}==PINS
    tok=tokenizer(folder,google)
    def ids(text):return [101]+tok.convert_tokens_to_ids(tok.tokenize(text))+[102]
    def call(query,*docs,pin=PIN,ok=True):
        r=subprocess.run([str(binary),"minilm-rerank",str(folder),pin,query,*docs],capture_output=True,timeout=150)
        assert (r.returncode==0)==ok,(query[:20],docs[:1],r.returncode,r.stdout[:200],r.stderr[-500:])
        if not ok:assert not r.stdout;return
        return r.stdout,json.loads(r.stdout)
    examples=[
        ("A cat is sitting on the mat.",["Computing prime numbers with a loop.","The cat sits on a mat.","A cat is sitting on the mat.","The cat sits on a mat."]),
        ("Computing prime numbers with a loop.",["The cat sits on a mat.","A prime number generation program.","Computing prime numbers with a loop.",""]),
        ("Héllo Café! 中文",["An empty café.","Héllo Café! 中文","A long bicycle ride."]),
    ]
    proofs=[];exact_repeat=0;ties=0
    with (folder/"model.safetensors").open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        n=struct.unpack("<Q",mm[:8])[0];meta=json.loads(mm[8:8+n]);w={}
        for name,d in meta.items():
            if name=="__metadata__":continue
            start,end=d["data_offsets"];kind={"F32":"<f4","I64":"<i8"}[d["dtype"]]
            w[name]=np.frombuffer(mm,dtype=kind,count=(end-start)//np.dtype(kind).itemsize,offset=8+n+start).reshape(d["shape"])
        for query,docs in examples:
            qi=ids(query);di=[ids(t) for t in docs];q=reference_embedding(w,qi,True)
            expected=[float(np.clip(q@reference_embedding(w,d,True),-1,1)) for d in di]
            order=sorted(range(len(docs)),key=lambda i:(-expected[i],i))
            raw,res=call(query,*docs);again,_=call(query,*docs);assert raw==again;exact_repeat+=1
            assert res["model_sha256"]==PIN and res["revision"]==REV and res["query_tokens"]==qi and res["total_tokens"]==len(qi)+sum(map(len,di))
            assert res["ranking"]=="bi-encoder-cosine" and res["normalization"]=="(cosine+1)/2" and res["tie_break"]=="input-index-ascending" and res["candidate_count"]==len(docs) and res["model_snapshots_prepared"]==1
            assert not res["cross_encoder"] and not res["calibrated_probability"] and not res["semantic_quality_qualified"] and not res["truncated"]
            assert [x["index"] for x in res["results"]]==order
            for rank,row in enumerate(res["results"],1):
                i=row["index"];score=row["cosine"];norm=row["normalized_score"];err=abs(score-expected[i])
                assert row["rank"]==rank and row["tokens"]==di[i] and row["token_count"]==len(di[i])
                assert -1<=score<=1 and 0<=norm<=1 and abs(norm-(score+1)/2)<1e-12 and err<1e-5
                proofs.append(dict(query=query,candidate=docs[i],rank=rank,index=i,score=score,normalized_score=norm,reference_score=expected[i],abs_error=err))
            assert res["results"][0]["cosine"]>0.999999 and docs[res["results"][0]["index"]]==query
            if len(set(docs))!=len(docs):
                tie=[x for x in res["results"] if x["index"] in (1,3)];assert [x["index"] for x in tie]==[1,3] and tie[0]["cosine"]==tie[1]["cosine"];ties+=1
        # Reordered candidates have the same per-content scores, stable tie order now follows new input indexes.
        q,docs=examples[0];_,first=call(q,*docs);_,other=call(q,*reversed(docs))
        assert {docs[r["index"]]:r["cosine"] for r in first["results"]}=={list(reversed(docs))[r["index"]]:r["cosine"] for r in other["results"]}
        del w
    refusals=[("query",),("query","a","b","c","d","e"),("query","valid","[MASK]"),("hello "*127,"valid"),("hello "*64,"hello "*64),("ΟΣ","valid"),("query","valid","hello "*127),("query","[PAD]")]
    for row in refusals:call(*row,ok=False)
    call("query","valid",pin="0"*64,ok=False)
    assert {k:digest(folder/k) for k in PINS}==PINS
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=PIN,revision=REV,pair_scores=len(proofs),rankings=len(examples),exact_repeat_json=exact_repeat,stable_duplicate_ties=ties,permutation_score_invariant=True,max_abs=max(p["abs_error"] for p in proofs),refusals=len(refusals)+1,atomic_refusal_no_stdout=True,source_artifacts_unchanged=True,cross_encoder=False,semantic_quality_qualified=False,proofs=proofs)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("altra","bundle","google-tokenization","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=verify(a.altra.resolve(),a.bundle.resolve(),a.google_tokenization.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
