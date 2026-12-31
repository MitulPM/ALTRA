#!/usr/bin/env python3
"""Actual native source-bound IQ4 bulk/weighted pack vs pinned independent GGML."""
import argparse, ctypes as C, hashlib, json, pathlib, subprocess, tempfile
import numpy as np
from verify_iq_model import EXTRA, CALIBRATION, pack
from verify_whole_model_quantization import TINY, FORMATS, sha,read,decoder,independent_logits
from verify_gguf_defensive_admission import parse
REF="7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157"
def main():
    p=argparse.ArgumentParser()
    for k in ("altra","tiny","reference-library","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
    a=p.parse_args();b=a.altra.resolve(strict=True);m=a.tiny.resolve(strict=True);ref=a.reference_library.resolve(strict=True)
    assert sha(m)==TINY and sha(ref)==REF
    lib=C.CDLL(str(ref));lib.ggml_quantize_chunk.argtypes=[C.c_int,C.c_void_p,C.c_void_p,C.c_int64,C.c_int64,C.c_int64,C.c_void_p];lib.ggml_quantize_chunk.restype=C.c_size_t
    lib.ggml_quantize_free.argtypes=[];lib.ggml_quantize_free.restype=None
    raw=m.read_bytes();md,ts,_,_,base,_=parse(raw);roles=[f"blk.{i}.ffn_down.weight" for i in range(6)]
    W={n:decoder(lib,c,dims,read(raw,ts,base,n)) for n,(dims,c,_) in ts.items()}
    def invoke(*args,ok=True):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,text=True,timeout=180)
        assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[-500:])
        if not ok:assert not r.stdout
        return r.stdout
    results=[];refusals=0
    with tempfile.TemporaryDirectory(prefix="altra-native-iq4-") as td:
        d=pathlib.Path(td);matrix=d/"native.altra-imatrix"
        saved=json.loads(invoke("importance-save",m,TINY,matrix,*CALIBRATION));ms=sha(matrix)
        shown=json.loads(invoke("importance-show",matrix,ms))
        assert shown["source_sha256"]==TINY and shown["samples"]==len(CALIBRATION)
        w=np.asarray(shown["weight_f32_bits"],dtype="<u4").view("<f4").reshape(6,768)
        assert np.isfinite(w).all() and (w>0).all()
        for code in (20,23):
            el,by,name=EXTRA[code]
            # Exact unweighted bulk quantize_chunk, not IQ4_NL's distinct
            # ntry=-1 row_ref entry point. Native CLI states bulk semantics.
            for shift in (0,3):
                x=np.array([(((i+shift)*17)%43-21)/16*(1+(i//32)%5) for i in range(el)],np.float32)
                expected=np.empty(by,np.uint8)
                assert lib.ggml_quantize_chunk(code,x.ctypes.data,expected.ctypes.data,0,1,el,None)==by
                row=json.loads(invoke("quantize-row",code,*map(str,x.tolist())))
                assert bytes.fromhex(row["payload_hex"])==expected.tobytes()
            candidate=d/"candidate.gguf"
            receipt=json.loads(invoke("quantize-iq4-importance",m,candidate,TINY,"allow-lossy",code,matrix,ms));cs=sha(candidate)
            assert receipt["recipe"]=="ALTRA-IQ4-IMATRIX-v1" and receipt["target_code"]==code and receipt["output_sha256"]==cs
            assert receipt["calibration_matrix_sha256"]==ms and receipt["importance_sha256"]==shown["importance_sha256"]
            assert receipt["changed_tensors"]==6 and receipt["preserved_tensors"]==51 and receipt["samples"]==len(CALIBRATION)
            assert receipt["output_verified"] and receipt["durable"] and receipt["temp_clean"] and not receipt["quality_validated"]
            dst=candidate.read_bytes();dm,dt,_,_,db,_=parse(dst)
            assert set(ts)==set(dt)
            proof=json.loads(invoke("quant-tensor-proof",candidate,cs,*roles));assert len(proof["tensors"])==6
            checked={r["name"]:r for r in proof["tensors"]};expectedW=W.copy();changed_rows=0;weighted_diff=False
            for n,(dims,c,_) in ts.items():
                actual=read(dst,dt,db,n);assert dt[n][0]==dims
                if n in roles:
                    i=roles.index(n);assert dt[n][1]==code
                    expected=pack(lib,code,W[n],w[i])
                    assert actual==expected,(code,n,"packed mismatch")
                    flat=pack(lib,code,W[n][:1],np.ones(768,np.float32))
                    weighted_diff|=flat!=actual[:len(flat)]
                    expectedW[n]=decoder(lib,code,dims,actual)
                    z=expectedW[n].copy();z[z==0]=0
                    assert checked[n]["packed_sha256"]==hashlib.sha256(actual).hexdigest()
                    assert checked[n]["decoded_f32_sha256"]==hashlib.sha256(z.astype("<f4").tobytes()).hexdigest()
                    changed_rows+=dims[1]
                else:assert dt[n][1]==c and actual==read(raw,ts,base,n)
            assert weighted_diff
            expected,ids=independent_logits(expectedW,[1,9038,2501])
            actual=np.array([float(x.split()[1]) for x in invoke("llama-score-ids",candidate,32,"scalar",1,9038,2501).splitlines()],np.float32)
            err=float(np.max(np.abs(actual-expected)));assert len(actual)==32000 and np.isfinite(actual).all() and err<0.003,(code,err)
            actual_ids=list(map(int,invoke("llama-run-ids",candidate,32,2,"scalar",1,9038,2501).split()));assert actual_ids==ids
            invoke("quantize-iq4-importance",m,candidate,TINY,"allow-lossy",code,matrix,ms,ok=False);refusals+=1
            invoke("llama-run-ids",candidate,32,2,"q8a",1,ok=False);refusals+=1
            results.append({"code":code,"type":name,"actual_native_mixed_sha256":cs,"native_packed_rows_exact":changed_rows,"decoded_elements":changed_rows*768,
                            "whole_model_logit_count":len(actual),"max_abs_logit_error":err,"target_ids":actual_ids,"weighted_differs_from_flat":weighted_diff,
                            "unselected_51_exact":True,"native_unweighted_bulk_cases":2})
            candidate.unlink();assert sha(m)==TINY
            lib.ggml_quantize_free()
        new=d/"refused.gguf"
        for args in [
            ("quantize-iq4-importance",m,new,TINY,"allow-lossy",19,matrix,ms),
            ("quantize-iq4-importance",m,new,TINY,"allow-lossy",20,matrix,"0"*64),
            ("quantize-iq4-importance",m,new,"0"*64,"allow-lossy",20,matrix,ms),
            ("quantize-iq4-importance",m,new,TINY,"deny-lossy",20,matrix,ms),
            ("quantize",m,new,TINY,20,"allow-lossy","blk.0.attn_q.weight"),
            ("quantize-row",20,*([0]*31)),
        ]:
            invoke(*args,ok=False);refusals+=1;assert not new.exists()
    assert sha(m)==TINY
    result={"status":"pass","binary_sha256":sha(b),"source_sha256":TINY,"reference_sha256":REF,"actual_native_calibration_matrix_sha256":ms,
            "actual_native_importance_sha256":shown["importance_sha256"],"actual_calibration_samples":len(CALIBRATION),
            "formats":results,"refusals":refusals,"original_unchanged":True,"official_ud_or_other_iq_encoders_claimed":False,"quality_claimed":False}
    a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
if __name__=="__main__":main()
