#!/usr/bin/env python3
"""Real selected FP32/F16/BF16 -> conventional GGUF quantization and exact dry run.

A disposable mixed-precision source is independently created from the official
TinyStories Q8_0 artifact by decoding selected weights, not by claiming original
higher-precision publisher weights. One source plus one target at a time.
"""
import argparse, hashlib, json, math
from pathlib import Path
import struct, subprocess, tempfile
from verify_whole_model_quantization import (TINY,FORMATS,sha,read,decoder,encoder,independent_logits,C,np)
from verify_gguf_defensive_admission import parse,enc
FORMATS[1]=(1,2,"f16");FORMATS[30]=(1,2,"bf16")
def floats(data,code,dims):
    if code==0:return np.frombuffer(data,dtype="<f4").copy().reshape(tuple(reversed(dims)))
    if code==1:return np.frombuffer(data,dtype="<f2").astype(np.float32).reshape(tuple(reversed(dims)))
    if code==30:return (np.frombuffer(data,dtype="<u2").astype("<u4")<<16).view("<f4").reshape(tuple(reversed(dims)))
    raise ValueError(code)
def convert_f32(vals,code):
    if code==0:return vals.astype("<f4").tobytes()
    if code==1:return vals.astype("<f2").tobytes()
    bits=vals.astype("<f4").view("<u4")
    return ((bits+np.uint32(0x7fff)+((bits>>16)&1))>>16).astype("<u2").tobytes()
def derived(path,raw,metadata,ts,base,align,lib,selected):
    keep=[k for k in metadata if k!="general.file_type"]
    header=b"GGUF"+struct.pack("<IQQ",3,len(ts),len(keep))+b"".join(raw[metadata[k][2]:metadata[k][3]] for k in keep)
    entries=[];off=0
    for n,(dims,c,_) in ts.items():
        data=read(raw,ts,base,n);kind=selected.get(n,c)
        if n in selected:data=convert_f32(decoder(lib,c,dims,data),kind)
        off=(off+align-1)//align*align
        header+=enc(8,n)+struct.pack("<I",len(dims))+b"".join(struct.pack("<Q",x) for x in dims)+struct.pack("<IQ",kind,off)
        entries.append((off,data));off+=len(data)
    header+=bytes((-len(header))%align)
    with path.open("wb") as f:
        f.write(header);at=0
        for offset,data in entries:
            f.write(bytes(offset-at));f.write(data);at=offset+len(data)
        f.write(bytes((-at)%align))
def verify(binary,tiny,reference,ref_sha):
    assert sha(tiny)==TINY and sha(reference)==ref_sha
    lib=C.CDLL(str(reference));raw=tiny.read_bytes();md,ts,_,_,base,align=parse(raw)
    roles=sorted(n for n in ts if n.endswith(".ffn_down.weight"))
    assert len(roles)==6
    selected={n:[0,1,30][i%3] for i,n in enumerate(roles)}
    def invoke(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=240)
        assert r.returncode==(0 if ok else 2),(args[0],r.returncode,r.stderr[-800:],r.stdout[-200:])
        if not ok:assert not r.stdout
        return r
    results=[];prompt=[1,9038,2501]
    with tempfile.TemporaryDirectory(prefix="altra-high-precision-quant-") as work:
        d=Path(work);source=d/"mixed-source.gguf";derived(source,raw,md,ts,base,align,lib,selected)
        source_sha=sha(source);src=source.read_bytes();_,st,_,_,sb,_=parse(src)
        assert {n:st[n][1] for n in roles}==selected
        W={n:(floats(read(src,st,sb,n),c,dims) if c in (0,1,30) else decoder(lib,c,dims,read(src,st,sb,n))) for n,(dims,c,_) in st.items()}
        for code in (2,3,6,7,8,10,11,12,13,14):
            out=d/"target.gguf"
            plan=json.loads(invoke("quantize-plan",source,source_sha,code,"allow-lossy",*roles).stdout)
            assert plan["dry_run"] and not plan["payload_written"] and plan["changed_tensors"]==6 and plan["requantized_tensors"]==0
            assert not out.exists()
            rc=json.loads(invoke("quantize",source,out,source_sha,code,"allow-lossy",*roles).stdout)
            assert rc["output_sha256"]==sha(out) and rc["output_bytes"]==plan["estimated_output_bytes"]==out.stat().st_size and rc["high_precision_tensors_quantized"]==6 and rc["requantized_tensors"]==0 and not rc["lossy_requantization"]
            dst=out.read_bytes();_,dt,_,_,db,_=parse(dst);expectedW=W.copy();packed=hashlib.sha256()
            planrows={r["name"]:r for r in plan["tensor_plan"]};assert len(planrows)==57
            for n,(dims,c,_) in st.items():
                got=read(dst,dt,db,n);pr=planrows[n];assert dt[n][0]==dims and pr["source_code"]==c and pr["target_code"]==dt[n][1] and pr["output_bytes"]==len(got)
                if n in roles:
                    assert pr["selected"] and dt[n][1]==code and got==encoder(lib,code,W[n]),(code,n)
                    expectedW[n]=decoder(lib,code,dims,got);packed.update(got)
                else:assert not pr["selected"] and dt[n][1]==c and got==read(src,st,sb,n)
            want,ids=independent_logits(expectedW,prompt)
            scores=invoke("llama-score-ids",out,32,"scalar",*prompt).stdout.splitlines()
            actual=np.array([float(x.split()[1]) for x in scores],np.float32)
            delta=float(np.max(np.abs(actual-want)))
            assert len(actual)==32000 and np.isfinite(actual).all() and delta<0.003
            actual_ids=list(map(int,invoke("llama-run-ids",out,32,2,"scalar",*prompt).stdout.split()))
            assert actual_ids==ids
            results.append({"target_code":code,"output_sha256":sha(out),"exact_bytes":out.stat().st_size,"packed_sha256":packed.hexdigest(),"exact_rows":1728,"max_abs_logit_error":delta,"ids":ids})
            out.unlink();assert sha(source)==source_sha
        # One mixed recipe combines five existing source/target roles while
        # retain overrides deliberately selected output and one attention row.
        rules=[r"10:^blk\.[0-2]\.ffn_down\.weight$",r"14:^blk\.[3-5]\.ffn_down\.weight$",
               r"2:^blk\.[0-5]\.attn_q\.weight$",r"keep:^blk\.0\.attn_q\.weight$",
               r"2:^output\.weight$",r"keep:^output\.weight$"]
        mixed=d/"mixed-result.gguf"
        plan=json.loads(invoke("quantize-mixed-plan",source,source_sha,"allow-lossy",*rules).stdout)
        rc=json.loads(invoke("quantize-mixed",source,mixed,source_sha,"allow-lossy",*rules).stdout)
        assert rc["target_code"] is None and rc["recipe_sha256"]==plan["recipe_sha256"] and rc["output_bytes"]==plan["estimated_output_bytes"]==mixed.stat().st_size
        assert rc["high_precision_tensors_quantized"]==6 and rc["requantized_tensors"]==5 and rc["changed_tensors"]==11 and rc["lossy_requantization"]
        dst=mixed.read_bytes();metadata,dt,_,_,db,_=parse(dst);expectedW=W.copy()
        expected_codes={n:(10 if i<3 else 14) for i,n in enumerate(roles)}
        expected_codes.update({f"blk.{i}.attn_q.weight":2 for i in range(1,6)})
        transcript="ALTRA-QUANT-RECIPE-v1\n"
        for n,(dims,c,_) in st.items():
            got=read(dst,dt,db,n);out_code=expected_codes.get(n,c)
            assert dt[n][1]==out_code
            transcript+=f"{json.dumps(n,ensure_ascii=False)}:{c}:{out_code}:{len(got)}\n"
            if n in expected_codes:
                assert got==encoder(lib,out_code,W[n]);expectedW[n]=decoder(lib,out_code,dims,got)
            else:assert got==read(src,st,sb,n)
        assert hashlib.sha256(transcript.encode()).hexdigest()==rc["recipe_sha256"]
        v=metadata["altra.requant.recipe_sha256"][1];assert v[8:].decode()==rc["recipe_sha256"]
        assert "altra.requant.target_type" not in metadata
        want,ids=independent_logits(expectedW,prompt)
        actual=np.array([float(x.split()[1]) for x in invoke("llama-score-ids",mixed,32,"scalar",*prompt).stdout.splitlines()],np.float32)
        delta=float(np.max(np.abs(actual-want)));assert len(actual)==32000 and delta<0.003
        assert list(map(int,invoke("llama-run-ids",mixed,32,2,"scalar",*prompt).stdout.split()))==ids
        mixed_result={"recipe_sha256":rc["recipe_sha256"],"exact_bytes":mixed.stat().st_size,"sha256":sha(mixed),"max_abs_logit_error":delta,"ids":ids,"roles":expected_codes}
        mixed.unlink()
        for invalid in [[r"10:^blk\.[0-5]\.ffn_down\.weight$",r"14:^blk\.0\.ffn_down\.weight$"],
                        [r"2:^missing$"],[r"2:^blk\.[0-5]\.ffn_norm\.weight$"],[r"2:^foo|bar$"],
                        [r"9:^blk\.0\.ffn_down\.weight$"],[r"10:^blk\.0\.attn_q\.weight$"]]:
            invoke("quantize-mixed-plan",source,source_sha,"allow-lossy",*invalid,ok=False)
            invoke("quantize-mixed",source,mixed,source_sha,"allow-lossy",*invalid,ok=False)
            assert not mixed.exists()
        bad=d/"refused.gguf"
        for args in [(source,"0"*64,2,"allow-lossy",*roles),(source,source_sha,9,"allow-lossy",*roles),(source,source_sha,10,"allow-lossy","blk.0.attn_q.weight"),(source,source_sha,2,"allow-lossy","output_norm.weight"),(source,source_sha,2,"allow-lossy",roles[0],roles[0]),(source,source_sha,2,"no",*roles)]:
            invoke("quantize-plan",*args,ok=False);assert not bad.exists()
        assert sha(source)==source_sha and sha(tiny)==TINY
        return {"schema":1,"source_official_q8_sha256":TINY,"derived_source_sha256":source_sha,"reference_library_sha256":ref_sha,"source_roles":selected,"targets":results,"mixed":mixed_result,"mixed_refusals":12,"dry_run_exact":True,"unchanged_original":True,"refusals":6,"scope":"Independent derived F32/F16/BF16 selected tensors of original Q8 model, real CPU graph; not publisher high-precision weights or quality claim"}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("altra","tiny","reference-library"):p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--reference-sha",required=True);a=p.parse_args()
    print(json.dumps(verify(a.altra.resolve(),a.tiny.resolve(),a.reference_library.resolve(),a.reference_sha),indent=2))
