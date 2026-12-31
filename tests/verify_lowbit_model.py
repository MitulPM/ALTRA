#!/usr/bin/env python3
"""Pinned GGML low-bit/float decoder and actual scoped Tiny mixed-model proof.

Independent official GGML reference encodes derived rows (never an ALTRA
production dependency or ALTRA encoder claim); ALTRA natively decodes every
selected row and runs the complete generic Llama graph. Only FFN-down weight
roles admitted for this scoped path. No new publisher weights or quality claim.
"""
import argparse, hashlib, json, math, struct
from pathlib import Path
import subprocess, tempfile
from verify_whole_model_quantization import (TINY,FORMATS,sha,read,decoder,encoder,independent_logits,C,np)
from verify_gguf_defensive_admission import parse,record,enc
EXTRA={34:(256,54,"tq1_0"),35:(256,66,"tq2_0"),39:(32,17,"mxfp4"),40:(64,36,"nvfp4"),
       41:(128,18,"q1_0"),42:(64,18,"q2_0"),43:(1,1,"f8_e4m3"),143:(128,28,"ptq1_0")}
FORMATS.update(EXTRA)
KEY="altra.quant.extension.143"
EXT="ggml-org/llama.cpp:b13368:143:PTQ1_0"

def derive(path,raw,md,ts,base,align,weights,selected,extension=None,alias_code=None,corrupt=False):
    keep=[k for k in md if k!="general.file_type"]
    additional=[] if extension is None else [extension]
    header=b"GGUF"+struct.pack("<IQQ",3,len(ts),len(keep)+len(additional))+b"".join(raw[md[k][2]:md[k][3]] for k in keep)+b"".join(record(*r) for r in additional)
    offset=0;items=[]
    for name,(dims,code,_) in ts.items():
        packed=read(raw,ts,base,name)
        target=selected.get(name,code)
        if name in selected:
            packed=encoder(weights["lib"],target,weights[name])
            if corrupt and name==next(iter(selected)):
                # TQ2 first trit becomes reserved 3, payload remains sized.
                packed=bytes([(packed[0]&252)|3])+packed[1:]
        off=(offset+align-1)//align*align
        wire=alias_code if name in selected and alias_code is not None else target
        header+=enc(8,name)+struct.pack("<I",len(dims))+b"".join(struct.pack("<Q",x) for x in dims)+struct.pack("<IQ",wire,off)
        items.append((off,packed));offset=off+len(packed)
    header+=bytes((-len(header))%align)
    with path.open("wb") as f:
        f.write(header);at=0
        for off,data in items:f.write(bytes(off-at));f.write(data);at=off+len(data)
        f.write(bytes((-at)%align))

def verify(binary,tiny,reference,reference_sha):
    assert sha(tiny)==TINY and sha(reference)==reference_sha
    lib=C.CDLL(str(reference))
    for f,restype in [("ggml_type_name",C.c_char_p),("ggml_type_size",C.c_size_t),("ggml_blck_size",C.c_int64)]:
        fn=getattr(lib,f);fn.argtypes=[C.c_int];fn.restype=restype
    for code,(el,by,n) in EXTRA.items():
        assert lib.ggml_type_name(code).decode()==n and lib.ggml_type_size(code)==by and lib.ggml_blck_size(code)==el
    raw=tiny.read_bytes();md,ts,_,_,base,align=parse(raw)
    assert len(ts)==57
    roles=[n for n,(dims,code,_) in ts.items() if n.endswith(".ffn_down.weight")]
    assert len(roles)==6 and all(ts[n][0]==(768,288) for n in roles)
    W={n:decoder(lib,code,dims,read(raw,ts,base,n)) for n,(dims,code,_) in ts.items()};W["lib"]=lib
    def invoke(*args,ok=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=180)
        if ok:assert p.returncode==0,(args[0],p.returncode,p.stderr[-800:])
        else:assert p.returncode!=0 and not p.stdout,(args[0],p.returncode,p.stdout[-200:])
        return p
    prompt=[1,9038,2501];results=[];refusals=[]
    # Ensure native registry describes only the scoped graph role, not
    # arbitrary model support or a silent alias for the high enum.
    registry=json.loads(invoke("quant-formats").stdout)
    assert not registry["whole_model_support"] and not registry["gpu_supported"]
    listed={x["code"]:x for x in registry["codes"]}
    assert listed[143]["versioned_extension"]==EXT
    assert all(listed[c]["scoped_graph_role"]=="llama-ffn-down-reference-only" and listed[c]["block_elements"]==x[0] and listed[c]["block_bytes"]==x[1] for c,x in EXTRA.items())
    with tempfile.TemporaryDirectory(prefix="altra-lowbit-model-") as work:
        d=Path(work);candidate=d/"mixed.gguf"
        for code,(_,_,name) in EXTRA.items():
            selected={n:code for n in roles}
            derive(candidate,raw,md,ts,base,align,W,selected,(KEY,8,EXT) if code==143 else None)
            candidate_sha=sha(candidate);dst=candidate.read_bytes();meta,dt,_,_,db,_=parse(dst)
            assert set(dt)==set(ts) and (KEY in meta)==(code==143)
            proof=json.loads(invoke("quant-tensor-proof",candidate,candidate_sha,*roles).stdout)
            assert proof["model_sha256"]==candidate_sha and proof["finite_fp32_canonical_zero"] and not proof["whole_model_validated"]
            verified={r["name"]:r for r in proof["tensors"]};assert len(verified)==6
            expectedW=W.copy();packed=hashlib.sha256();rows=0
            for n,(dims,original,_) in ts.items():
                got=read(dst,dt,db,n);assert dt[n][0]==dims
                if n in selected:
                    assert dt[n][1]==code and got==encoder(lib,code,W[n])
                    expectedW[n]=decoder(lib,code,dims,got)
                    canonical=expectedW[n].copy();canonical[canonical==0]=0
                    result=verified[n]
                    assert result["type_code"]==code and result["columns"]==768 and result["rows"]==288
                    assert result["packed_sha256"]==hashlib.sha256(got).hexdigest()
                    assert result["decoded_f32_sha256"]==hashlib.sha256(canonical.astype("<f4").tobytes()).hexdigest(),(code,n,"decoded float digest differs")
                    packed.update(got);rows+=result["rows"]
                else:assert dt[n][1]==original and got==read(raw,ts,base,n)
            p=json.loads(invoke("llama-model-probe",candidate,32).stdout)
            assert p["graph_validated"] and p["weights_all_read"] and not p["q8_activation_eligible"]
            want,expected_ids=independent_logits(expectedW,prompt)
            scores=[x.split() for x in invoke("llama-score-ids",candidate,32,"scalar",*prompt).stdout.splitlines()]
            assert len(scores)==32000 and [int(x[0]) for x in scores]==list(range(32000))
            actual=np.array([float(x[1]) for x in scores],np.float32)
            delta=float(np.max(np.abs(want-actual)))
            assert np.isfinite(actual).all() and delta<0.003,(code,delta)
            ids=list(map(int,invoke("llama-run-ids",candidate,32,2,"scalar",*prompt).stdout.split()))
            assert ids==expected_ids,(code,ids,expected_ids)
            invoke("llama-run-ids",candidate,32,2,"q8a",*prompt,ok=False)
            refusals.append(f"specialized-q8-activation-{code}")
            results.append({"code":code,"format":name,"rows":rows,"decoded_elements":rows*768,"whole_model_logit_count":32000,
                            "max_abs_logit_error":delta,"actual_ids":ids,"model_sha256":candidate_sha,"packed_sha256":packed.hexdigest(),
                            "all_native_decoded_f32_digests_equal":True,"unchanged_tensors_exact":True})
            candidate.unlink();assert sha(tiny)==TINY
        # Credential-free local source; one derived model at a time.
        for label,selected,marker,alias,corrupt in [
            ("ptq-missing-namespace",{roles[0]:143},None,None,False),
            ("ptq-wrong-version",{roles[0]:143},(KEY,8,"ggml-org/llama.cpp:future:143:PTQ1_0"),None,False),
            ("ptq-spelling-only",{roles[0]:143},(KEY,8,"PTQ1_0"),None,False),
            ("ptq-wrong-type",{roles[0]:143},(KEY,4,143),None,False),
            ("ptq-orphan-marker",{roles[0]:34},(KEY,8,EXT),None,False),
            ("unknown-fork-code",{roles[0]:143},(KEY,8,EXT),144,False),
            ("unknown-fork-namespace",{roles[0]:143},("altra.quant.extension.999",8,EXT),None,False),
            ("attention-role",{"blk.0.attn_q.weight":39},None,None,False),
            ("norm-role",{"blk.0.ffn_norm.weight":43},None,None,False),
            ("malformed-ternary",{roles[0]:35},None,None,True)]:
            derive(candidate,raw,md,ts,base,align,W,selected,marker,alias,corrupt)
            expected=sha(candidate)
            invoke("llama-run-ids",candidate,32,2,"scalar",*prompt,ok=False)
            if label.startswith("ptq") or label.startswith("unknown") or label=="malformed-ternary":
                invoke("quant-tensor-proof",candidate,expected,*list(selected),ok=False)
            candidate.unlink();refusals.append(label)
        assert sha(tiny)==TINY and not candidate.exists()
    return {"schema":1,"official_source_sha256":TINY,"official_reference_sha256":reference_sha,"formats":results,"strict_refusals":refusals,
            "original_unchanged":True,"extension_identity":EXT,"scope":"actual independently derived Tiny Llama FFN-down weight roles only, native CPU scalar, all packed rows and all logits; no native low-bit encoder, broad architecture/GPU/publisher-model quality claim"}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("altra","tiny","reference-library"):p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--reference-sha",required=True);a=p.parse_args()
    print(json.dumps(verify(a.altra.resolve(),a.tiny.resolve(),a.reference_library.resolve(),a.reference_sha),indent=2))
