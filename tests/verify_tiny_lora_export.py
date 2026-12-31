#!/usr/bin/env python3
"""Exact local PEFT-style conversion and F32 merged Tiny GGUF independent oracle."""
import argparse,hashlib,json,math,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def make_peft(path,a,b,dtype="F32"):
    ar=a.astype("<f4").tobytes();br=b.astype("<f4").tobytes()
    head={"__metadata__":{"format":"pt"},"base_model.model.lm_head.lora_A.weight":{"dtype":dtype,"shape":list(a.shape),"data_offsets":[0,len(ar)]},"base_model.model.lm_head.lora_B.weight":{"dtype":"F32","shape":list(b.shape),"data_offsets":[len(ar),len(ar)+len(br)]}}
    h=json.dumps(head,separators=(",",":")).encode();h+=b" "*(-len(h)%8);path.write_bytes(struct.pack("<Q",len(h))+h+ar+br)
def parse_sf(path):
    raw=path.read_bytes();n=struct.unpack_from("<Q",raw)[0];head=json.loads(raw[8:8+n]);return head,raw[8+n:]
def verify(binary,base):
    assert digest(base)==SHA
    raw=base.read_bytes();md,ts,_,_,offset,_=parse(raw)
    dims,code,off=ts["output.weight"];assert dims==(288,32000) and code==8
    blocks=np.frombuffer(raw,dtype=np.dtype([("d","<f2"),("q","i1",(32,))]),count=32000*9,offset=offset+off)
    base_w=(blocks["d"].astype(np.float32)[:,None]*blocks["q"].astype(np.float32)).reshape(32000,288)
    a=(np.sin(np.arange(2*288)*.37)*.08).astype(np.float32).reshape(2,288)
    b=(np.cos(np.arange(32000*2)*.11)*.21).astype(np.float32).reshape(32000,2);b[17]=[4,-4]
    scale=7500;alpha=2
    def native(*args,ok=True,as_json=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=180)
        assert (p.returncode==0)==ok,(args[:3],p.returncode,p.stdout[:200],p.stderr[-1000:])
        if not ok:assert not p.stdout;return
        return json.loads(p.stdout) if as_json else p.stdout
    with tempfile.TemporaryDirectory(prefix="altra-lora-export-") as d:
        d=Path(d);source=d/"peft.safetensors";config=d/"owner-config.json";dst=d/"native.safetensors";out=d/"merged.gguf"
        make_peft(source,a,b);source_sha=digest(source)
        cfg=dict(schema=1,peft_type="LORA",task_type="CAUSAL_LM",base_sha256=SHA,target_modules=["lm_head"],r=2,lora_alpha=2,bias="none",fan_in_fan_out=False,use_rslora=False,use_dora=False,adapter_license="MIT")
        config.write_text(json.dumps(cfg,separators=(",",":")));config_sha=digest(config)
        c=native("tiny-lora-convert",source,source_sha,config,config_sha,dst,2*1024*1024)
        assert c["source_adapter_sha256"]==source_sha and c["source_config_sha256"]==config_sha and c["base_sha256"]==SHA and c["adapter_license"]=="MIT" and c["output_sha256"]==digest(dst) and c["directory_synced"] and c["temp_clean"]
        meta,payload=parse_sf(dst);assert meta["__metadata__"]==dict(schema="altra-lora-v1",base_sha256=SHA,target="output.weight",rank="2",alpha="2",source_adapter_sha256=source_sha,source_config_sha256=config_sha,adapter_license="MIT")
        assert payload==a.astype("<f4").tobytes()+b.astype("<f4").tobytes()
        second=d/"second.safetensors";c2=native("tiny-lora-convert",source,source_sha,config,config_sha,second,2*1024*1024)
        assert c2["output_sha256"]==c["output_sha256"] and second.read_bytes()==dst.read_bytes();second.unlink()
        adapter_sha=digest(dst)
        def merge(path=out,s=scale,lic="MIT",budget=96*1024*1024,ash=adapter_sha,ok=True,base_sha=SHA,permission="allow-local-derivative"):
            return native("tiny-lora-merge",base,base_sha,dst,ash,s,lic,path,budget,permission,ok=ok)
        m=merge();assert m["base_sha256"]==SHA and m["adapter_sha256"]==adapter_sha and m["scale_bp"]==scale and m["adapter_license"]=="MIT" and m["local_derivative_only"] and m["directory_synced"] and m["temp_clean"] and m["preserved_tensors"]==56
        output_sha=digest(out);assert output_sha==m["output_sha256"]
        # Regenerate once into same new path after deliberate deletion of
        # disposable first output; no two full merged artifacts retained.
        out.unlink();m2=merge();assert m2==m and digest(out)==output_sha
        merged=out.read_bytes();mm,mt,_,_,mo,_=parse(merged)
        assert {k:v[:2] for k,v in md.items() if k!="general.file_type"}=={k:v[:2] for k,v in mm.items() if not k.startswith("altra.lora.")}
        line={k:v[1][8:].decode() for k,v in mm.items() if k.startswith("altra.lora.")}
        assert line=={"altra.lora.base_sha256":SHA,"altra.lora.adapter_sha256":adapter_sha,"altra.lora.scale_bp":str(scale),"altra.lora.adapter_license":"MIT","altra.lora.base_license":"MIT-original-author;GGUF-wrapper-license-not-declared","altra.lora.merge":"output-head-f32-from-q8-v1"}
        assert set(ts)==set(mt)
        for k,(dims,code,off) in ts.items():
            dd,cc,oo=mt[k];assert dims==dd
            if k=="output.weight":assert cc==0;continue
            assert cc==code;size=math.prod(dims)*4 if code==0 else math.prod(dims)//32*34
            assert raw[offset+off:offset+off+size]==merged[mo+oo:mo+oo+size]
        mw=np.frombuffer(merged,dtype="<f4",count=32000*288,offset=mo+mt["output.weight"][2]).reshape(32000,288)
        # Entire changed head independently checked in bounded chunks.
        max_weight=0.0
        for start in range(0,32000,512):
            expected=(base_w[start:start+512].astype(np.float64)+(alpha/a.shape[0])*(scale/10000)*(b[start:start+512].astype(np.float64)@a.astype(np.float64))).astype(np.float32)
            max_weight=max(max_weight,float(np.max(np.abs(expected-mw[start:start+512]))));assert np.array_equal(expected,mw[start:start+512])
        prompts=[[1,263],[1,263,931]]
        manifest=d/"runtime.json";manifest.write_text(json.dumps(dict(schema=1,requests=[dict(input_ids=t,adapter=dict(path=str(dst),sha256=adapter_sha,scale_bp=scale)) for t in prompts])))
        rt=native("tiny-lora-run",base,SHA,manifest,digest(manifest))
        proof=[]
        for i,t in enumerate(prompts):
            r=native("tiny-lora-merged-score",out,output_sha,*t)
            actual=np.frombuffer(bytes.fromhex(r["logits_f32le_hex"]),dtype="<f4");online=np.frombuffer(bytes.fromhex(rt["requests"][i]["logits_f32le_hex"]),dtype="<f4")
            hidden=np.frombuffer(bytes.fromhex(r["final_activation_f32le_hex"]),dtype="<f4")
            assert r["final_activation_f32le_hex"]==rt["requests"][i]["final_activation_f32le_hex"]
            ref=mw@hidden
            err=float(np.max(np.abs(actual-online)));oracle_err=float(np.max(np.abs(actual-ref)))
            # Merged F32 rounding/reduction vs online Q8 + additive F64 are not
            # bit-identical by contract; strict prospective numeric bounds.
            assert err<0.0003 and oracle_err<0.0003,(err,oracle_err)
            assert r["greedy_id"]==rt["requests"][i]["greedy_id"]==int(np.argmax(ref))
            ordinary=native("generate","--model",out,"--sha256",output_sha,"--mode","scalar","--max-tokens",1,"--ids",*t,as_json=False)
            assert ordinary==f'{r["greedy_id"]}\n'.encode()
            proof.append(dict(prompt=t,runtime_merge_max_abs=err,numpy_merge_max_abs=oracle_err,ordinary_greedy=r["greedy_id"]))
        refusals=0;bad=d/"bad.gguf";bad_sf=d/"bad.safetensors"
        for opts in [dict(path=out),dict(path=bad,s=20001),dict(path=bad,lic="Apache-2.0"),dict(path=bad,lic="unknown"),dict(path=bad,budget=1),dict(path=bad,ash="0"*64),dict(path=bad,base_sha="0"*64),dict(path=bad,permission="no")]:
            merge(**opts,ok=False);refusals+=1
        for args in [(source,source_sha,config,config_sha,dst,2*1024*1024),(source,"0"*64,config,config_sha,bad_sf,2*1024*1024),(source,source_sha,config,"0"*64,bad_sf,2*1024*1024),(source,source_sha,config,config_sha,bad_sf,1)]:
            native("tiny-lora-convert",*args,ok=False);refusals+=1
        wrong=d/"wrong.json"
        for bad_cfg in [{**cfg,"use_dora":True},{**cfg,"target_modules":["q_proj"]},{**cfg,"r":3},{**cfg,"base_sha256":"0"*64},{**cfg,"adapter_license":"unknown"},{**cfg,"unreviewed":True}]:
            wrong.write_text(json.dumps(bad_cfg));native("tiny-lora-convert",source,source_sha,wrong,digest(wrong),bad_sf,2*1024*1024,ok=False);refusals+=1
        assert not bad.exists() and not bad_sf.exists() and digest(source)==source_sha and digest(config)==config_sha and digest(dst)==adapter_sha and digest(out)==output_sha
        assert {p.name for p in d.iterdir()}=={source.name,config.name,dst.name,out.name,manifest.name,wrong.name}
    assert digest(base)==SHA
    return dict(schema=1,binary_sha256=digest(binary),base_sha256=SHA,source_adapter_sha256=source_sha,owner_config_sha256=config_sha,converted_adapter_sha256=adapter_sha,merged_sha256=output_sha,preserved_tensors=56,converted_tensor_values=a.size+b.size,merged_weight_values=32000*288,merged_weight_max_abs=max_weight,runtime_and_merged_logit_values=len(prompts)*32000,logit_max_abs=max(p["runtime_merge_max_abs"] for p in proof),independent_merged_max_abs=max(p["numpy_merge_max_abs"] for p in proof),ordinary_generation_exact=True,artifact_repeat_exact=True,declared_adapter_license="MIT",base_license_status="MIT-original-author;GGUF-wrapper-license-not-declared",refusals=refusals,originals_unchanged=True,local_derivative_only=True,semantic_quality_qualified=False,proofs=proof)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("altra","model","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=verify(a.altra.resolve(),a.model.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
