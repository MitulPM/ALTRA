#!/usr/bin/env python3
"""Exact model native batched token/sentence vectors; no hidden fallback."""
import argparse,json,mmap,struct,subprocess
from pathlib import Path
import numpy as np
from verify_minilm_encoder import PIN,PINS,REV,digest,tokenizer,reference_embedding

def verify(binary,folder,google):
    assert {k:digest(folder/k) for k in PINS}==PINS
    tok=tokenizer(folder,google)
    def call(command,*args,ok=True):
        r=subprocess.run([str(binary),command,str(folder),PIN,*args],capture_output=True,timeout=240)
        assert (r.returncode==0)==ok,(command,args[:1],r.returncode,r.stdout[:150],r.stderr[-500:])
        if not ok:assert not r.stdout;return
        return json.loads(r.stdout)
    texts=["Hello, world!","A cat sits on a mat.","Héllo Café! 中文",""]
    ids=[[101]+tok.convert_tokens_to_ids(tok.tokenize(t))+[102] for t in texts]
    proofs=[]; outputs={}; total_values=0;single_exact=0
    with (folder/"model.safetensors").open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        n=struct.unpack("<Q",mm[:8])[0];meta=json.loads(mm[8:8+n]);w={}
        for name,d in meta.items():
            if name=="__metadata__":continue
            start,end=d["data_offsets"];kind={"F32":"<f4","I64":"<i8"}[d["dtype"]]
            w[name]=np.frombuffer(mm,dtype=kind,count=(end-start)//np.dtype(kind).itemsize,offset=8+n+start).reshape(d["shape"])
        for mode in ("mean","mean-l2","tokens","tokens-l2"):
            receipt=call("minilm-embed-batch",mode,*texts);normalized=mode.endswith("-l2");tokenwise=mode.startswith("tokens")
            assert receipt["model_sha256"]==PIN and receipt["revision"]==REV and receipt["mode"]==mode and receipt["batch_size"]==4 and receipt["total_tokens"]==sum(map(len,ids))
            assert receipt["dimension"]==384 and receipt["model_snapshots_prepared"]==1 and receipt["max_batch_inputs"]==4 and receipt["max_batch_total_tokens"]==128 and receipt["max_input_tokens"]==128
            assert receipt["l2_normalized"]==normalized and not receipt["semantic_quality_qualified"] and not receipt["truncated"]
            output=[]
            for i,row in enumerate(receipt["results"]):
                assert row["index"]==i and row["token_count"]==len(ids[i]) and row["tokens"]==ids[i] and row["dimension"]==384
                obs=np.asarray(row["token_embeddings" if tokenwise else "embedding"],dtype=np.float64)
                assert ("embedding" not in row) if tokenwise else ("token_embeddings" not in row)
                assert obs.shape==((len(ids[i]),384) if tokenwise else (384,)) and np.all(np.isfinite(obs))
                ref=reference_embedding(w,ids[i],normalized,tokenwise)
                mx=float(np.max(np.abs(obs-ref)))
                # Existing sentence gate unchanged; same conservative numeric bound for token rows.
                assert mx<0.00015,(mode,i,mx)
                a=obs.reshape(-1,384);b=ref.reshape(-1,384);cos=np.sum(a*b,axis=-1)/(np.linalg.norm(a,axis=-1)*np.linalg.norm(b,axis=-1))
                assert float(cos.min())>0.999999
                if normalized:assert np.max(np.abs(np.linalg.norm(obs,axis=-1)-1))<1e-6
                if not tokenwise:
                    single=call("minilm-embed",mode,texts[i]);assert row["tokens"]==single["tokens"] and row["embedding"]==single["embedding"];single_exact+=1
                total_values+=obs.size;proofs.append(dict(mode=mode,index=i,token_count=len(ids[i]),shape=list(obs.shape),max_abs=mx,min_cosine=float(cos.min())))
                output.append(obs)
            outputs[mode]=output
        for i in range(4):
            assert np.max(np.abs(outputs["tokens"][i].mean(axis=0)-outputs["mean"][i]))<5e-7
            row=outputs["tokens"][i];assert np.max(np.abs(row/np.linalg.norm(row,axis=-1,keepdims=True)-outputs["tokens-l2"][i]))<5e-7
        # Exact supported input boundary, not merely a refusal just beyond it.
        edge_text="hello "*126;edge_ids=[101]+tok.convert_tokens_to_ids(tok.tokenize(edge_text))+[102]
        assert len(edge_ids)==128
        edge=call("minilm-embed-batch","mean-l2",edge_text)
        assert edge["total_tokens"]==128 and edge["results"][0]["tokens"]==edge_ids
        actual=np.asarray(edge["results"][0]["embedding"]);ref=reference_embedding(w,edge_ids,True)
        edge_error=float(np.max(np.abs(actual-ref)));assert edge_error<0.00015
        total_values+=actual.size
        del w
    refusals=[("mean",),("mean","a","b","c","d","e"),("mean","valid","[MASK]"),("mean","valid","hello "*127),("mean","hello "*64,"hello "*64),("mean","valid","ΟΣ"),("wrong","valid"),("tokens-l2","valid","[PAD]")]
    for args in refusals:call("minilm-embed-batch",*args,ok=False)
    assert {k:digest(folder/k) for k in PINS}==PINS
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=PIN,revision=REV,batch_size=4,modes=4,exact_single_sentence_vectors=single_exact,independent_values=total_values,max_abs=max(edge_error,*[p["max_abs"] for p in proofs]),min_cosine=min(p["min_cosine"] for p in proofs),input_boundary_tokens=128,input_boundary_error=edge_error,refusals=len(refusals),atomic_refusal_no_stdout=True,source_artifacts_unchanged=True,semantic_quality_qualified=False,proofs=proofs)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);p.add_argument("--bundle",type=Path,required=True);p.add_argument("--google-tokenization",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args();r=verify(a.altra.resolve(),a.bundle.resolve(),a.google_tokenization.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
