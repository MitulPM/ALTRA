#!/usr/bin/env python3
"""Actual native FFN activation measurement -> weighted mixed Q4_K/Q6_K GGUF.

No external importance file or engine used for production conversion. Official
GGML is an independent decode/baseline encoder in this verification only.
"""
import argparse, hashlib, json, struct
from pathlib import Path
import subprocess,tempfile
from verify_iq_model import activation_moments,importance,CALIBRATION
from verify_whole_model_quantization import TINY,sha,read,decoder,encoder,independent_logits,C,np
from verify_gguf_defensive_admission import parse

def verify(binary,tiny,reference,reference_sha):
    assert sha(tiny)==TINY and sha(reference)==reference_sha
    lib=C.CDLL(str(reference));raw=tiny.read_bytes();md,ts,_,_,base,align=parse(raw)
    roles=[f"blk.{i}.ffn_down.weight" for i in range(6)]
    W={n:decoder(lib,c,dims,read(raw,ts,base,n)) for n,(dims,c,_) in ts.items()}
    moment=activation_moments(W,CALIBRATION);expected=np.stack([importance(m) for m in moment])
    def invoke(*args,ok=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=180)
        if ok:assert p.returncode==0,(args[0],p.returncode,p.stderr[-800:],p.stdout[-100:])
        else:assert p.returncode==2 and not p.stdout,(args[0],p.returncode,p.stderr[-500:])
        return p
    receipt=json.loads(invoke("importance-measure",tiny,TINY,*CALIBRATION).stdout)
    assert receipt["recipe"]=="ALTRA-Q4K-IMATRIX-v1" and receipt["source_sha256"]==TINY and receipt["samples"]==len(CALIBRATION)
    ids_sha=hashlib.sha256(struct.pack("<"+"I"*len(CALIBRATION),*CALIBRATION)).hexdigest()
    assert receipt["calibration_ids_sha256"]==ids_sha and receipt["columns"]==768 and receipt["layers"]==6
    bits=np.array(receipt["weight_f32_bits"],dtype="<u4");weights=bits.view("<f4").reshape(6,768)
    assert hashlib.sha256(bits.tobytes()).hexdigest()==receipt["importance_sha256"]
    delta=float(np.max(np.abs(weights-expected)));assert np.isfinite(weights).all() and (weights>0).all() and np.allclose(weights,expected,rtol=.003,atol=.0003),delta
    strong=receipt["strong_q6_layers"]
    assert strong==sorted(range(6),key=lambda i:(-moment[i].mean(),i))[:2]
    assert json.loads(invoke("importance-measure",tiny,TINY,*CALIBRATION).stdout)==receipt
    with tempfile.TemporaryDirectory(prefix="altra-imatrix-recipe-") as work:
        out=Path(work)/"imatrix.gguf"
        produced=json.loads(invoke("quantize-importance",tiny,out,TINY,"allow-lossy",*CALIBRATION).stdout)
        assert produced["input_sha256"]==TINY and produced["output_sha256"]==sha(out) and produced["importance_sha256"]==receipt["importance_sha256"] and produced["calibration_ids_sha256"]==ids_sha
        assert produced["weighted_q4_layers"]==4 and produced["strong_q6_layers"]==2 and produced["changed_tensors"]==6 and produced["preserved_tensors"]==51 and produced["output_verified"] and produced["durable"] and not produced["quality_validated"]
        dst=out.read_bytes();meta,dt,_,_,db,_=parse(dst);expectedW=W.copy()
        assert meta["altra.requant.importance_sha256"][1][8:].decode()==receipt["importance_sha256"]
        assert meta["altra.requant.calibration_ids_sha256"][1][8:].decode()==ids_sha
        transcript="ALTRA-QUANT-RECIPE-v1\n"
        improved=0;blocks=0;loss_before=0.;loss_after=0.;changed_tensors=[]
        for n,(dims,code,_) in ts.items():
            packed=read(dst,dt,db,n);target=dt[n][1];assert dt[n][0]==dims
            transcript+=f"{json.dumps(n,ensure_ascii=False)}:{code}:{target}:{len(packed)}\n"
            if n not in roles:assert target==code and packed==read(raw,ts,base,n);continue
            i=roles.index(n);assert target==(14 if i in strong else 12)
            expectedW[n]=decoder(lib,target,dims,packed)
            if i in strong:
                assert packed==encoder(lib,14,W[n]);continue
            baseline=encoder(lib,12,W[n]);baseline_dec=decoder(lib,12,dims,baseline)
            source=W[n].astype(np.float64);w=weights[i].astype(np.float64)
            a=np.sum(((baseline_dec.astype(np.float64)-source)**2*w).reshape(-1,256),axis=1)
            b=np.sum(((expectedW[n].astype(np.float64)-source)**2*w).reshape(-1,256),axis=1)
            assert np.all(b<=a+1.e-10),(n,float(np.max(b-a)))
            inc=int(np.sum(b<a-1.e-12));improved+=inc;blocks+=len(a);loss_before+=float(a.sum());loss_after+=float(b.sum())
            if packed!=baseline:changed_tensors.append(n)
        assert hashlib.sha256(transcript.encode()).hexdigest()==produced["recipe_sha256"]
        assert meta["altra.requant.recipe_sha256"][1][8:].decode()==produced["recipe_sha256"] and "altra.requant.target_type" not in meta
        assert improved>0 and loss_after<loss_before and changed_tensors
        prompt=[1,9038,2501];want,ids=independent_logits(expectedW,prompt)
        score=invoke("llama-score-ids",out,32,"scalar",*prompt).stdout.splitlines()
        actual=np.array([float(x.split()[1]) for x in score],np.float32);maxerr=float(np.max(np.abs(want-actual)))
        assert len(actual)==32000 and np.isfinite(actual).all() and maxerr<.003
        assert list(map(int,invoke("llama-run-ids",out,32,2,"scalar",*prompt).stdout.split()))==ids
        output_sha=sha(out)
        bad=Path(work)/"bad.gguf"
        for args in [(tiny,bad,"0"*64,"allow-lossy",*CALIBRATION),(tiny,bad,TINY,"no",*CALIBRATION),(tiny,bad,TINY,"allow-lossy",32000),(tiny,out,TINY,"allow-lossy",*CALIBRATION)]:
            invoke("quantize-importance",*args,ok=False);assert not bad.exists()
        invoke("importance-measure",tiny,"0"*64,*CALIBRATION,ok=False)
        invoke("quantize-importance",tiny,bad,TINY,"allow-lossy",*([1]*129),ok=False)
        assert sha(out)==output_sha and sha(tiny)==TINY
        return {"schema":1,"source_sha256":TINY,"reference_sha256":reference_sha,"importance_sha256":receipt["importance_sha256"],
                "independent_importance_max_abs_error":delta,"actual_samples":len(CALIBRATION),"strong_q6_layers":strong,
                "weighted_q4_tensors":changed_tensors,"weighted_blocks":blocks,"strictly_improved_blocks":improved,
                "weighted_squared_error_unweighted_reference":loss_before,"weighted_squared_error_native_recipe":loss_after,
                "weighted_objective_reduction":1-loss_after/loss_before,"recipe_sha256":produced["recipe_sha256"],"output_sha256":output_sha,
                "whole_model_logits":32000,"max_abs_logit_error":maxerr,"ids":ids,"refusals":6,"original_unchanged":True,
                "scope":"actual native source activation-weighted Q4_K/Q6_K recipe, derived from official Q8, independent rows/logits; weighted training objective is not general quality or official Q4_K_M/UD equivalence"}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("altra","tiny","reference-library"):p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--reference-sha",required=True);a=p.parse_args()
    print(json.dumps(verify(a.altra.resolve(),a.tiny.resolve(),a.reference_library.resolve(),a.reference_sha),indent=2))
