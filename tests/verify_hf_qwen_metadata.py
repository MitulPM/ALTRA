#!/usr/bin/env python3
"""Actual pinned publisher HF metadata -> partial GGUF; exact native tokenizer array proof."""
import argparse,hashlib,json,mmap,shutil,struct,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
MODEL="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
PINS={"config.json":"18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45","tokenizer.json":"c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539","tokenizer_config.json":"5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583"}
ROLES={"model.norm.weight":"output_norm.weight","model.layers.0.input_layernorm.weight":"blk.0.attn_norm.weight","model.layers.1.post_attention_layernorm.weight":"blk.1.ffn_norm.weight"}
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,model,hf):
    assert sha(model)==MODEL and {k:sha(hf/k) for k in PINS}==PINS
    with model.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        md,ts,_,_,base,_=parse(mm)
        raw={}
        for src,target in {**ROLES,"model.layers.0.self_attn.q_proj.bias":"blk.0.attn_q.bias"}.items():
            dims,code,off=ts[target];assert len(dims)==1 and code==0
            raw[src]=(list(dims),mm[base+off:base+off+dims[0]*4])
    def call(*args,ok=True):
        r=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=180)
        assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[-500:],r.stdout[:100])
        if not ok:assert not r.stdout
        return r.stdout
    with tempfile.TemporaryDirectory(prefix="altra-qwen-hf-metadata-") as tmp:
        d=Path(tmp);bundle=d/"bundle";bundle.mkdir()
        for k in PINS:shutil.copyfile(hf/k,bundle/k)
        manifest=d/"manifest.json"
        def shard(name,names):
            data=b"";header={}
            for n in names:
                dims,bytes_=raw[n];start=len(data);data+=bytes_;header[n]={"dtype":"F32","shape":dims,"data_offsets":[start,len(data)]}
            h=json.dumps(header,separators=(",",":")).encode();h+=b" "*(-len(h)%8)
            (bundle/name).write_bytes(struct.pack("<Q",len(h))+h+data)
        s1="model-00001-of-00002.safetensors";s2="model-00002-of-00002.safetensors";idx="model.safetensors.index.json"
        names=list(ROLES)
        def package(extra=False):
            tail=names[1:]+(["model.layers.0.self_attn.q_proj.bias"] if extra else [])
            shard(s1,names[:1]);shard(s2,tail)
            (bundle/idx).write_text(json.dumps({"metadata":{"total_size":sum(len(raw[n][1]) for n in names[:1]+tail)},"weight_map":{**{n:s1 for n in names[:1]},**{n:s2 for n in tail}}}))
            return remanifest()
        def remanifest():
            entries=[{"file":p.name,"bytes":p.stat().st_size,"sha256":sha(p)} for p in sorted(bundle.iterdir())]
            manifest.write_text(json.dumps({"schema":1,"artifacts":entries},separators=(",",":")))
            return sha(manifest),sum(x["bytes"] for x in entries)
        msha,budget=package()
        snapshots={p.name:sha(p) for p in bundle.iterdir()}
        out=d/"partial.gguf"
        receipt=json.loads(call("convert-qwen-hf-metadata",bundle,manifest,msha,out,budget,16*1024*1024))
        assert receipt["sha256"]==sha(out) and receipt["tensor_count"]==3 and receipt["native_pinned_gguf_tokenizer_arrays_verified"] and not receipt["gguf_template_used"] and receipt["hf_template_verbatim"] and not receipt["hf_normalization_equivalence"] and not receipt["generation_admitted"]
        assert receipt["directory_synced"] and receipt["temp_clean"] and receipt["selected_f32_norm_weights_preserved"]
        data=out.read_bytes();dst,dt,_,_,db,_=parse(data)
        keys=["tokenizer.ggml.tokens","tokenizer.ggml.merges","tokenizer.ggml.token_type","tokenizer.ggml.model","tokenizer.ggml.pre","tokenizer.ggml.bos_token_id","tokenizer.ggml.eos_token_id","tokenizer.ggml.padding_token_id","tokenizer.ggml.add_bos_token",*[k for k in md if k.startswith("qwen2.")]]
        for k in keys:assert dst[k][:2]==md[k][:2],k
        tc=json.loads((hf/"tokenizer_config.json").read_text());assert dst["tokenizer.chat_template"][1][8:].decode()==tc["chat_template"] and dst["tokenizer.chat_template"][1]!=md["tokenizer.chat_template"][1]
        assert dst["altra.import.scope"][1][8:].decode()=="partial-selected-norms-no-generation"
        assert set(dt)==set(ROLES.values())
        for n,target in ROLES.items():
            dims,code,off=dt[target];shape,bytes_=raw[n];assert list(dims)==shape and code==0 and data[db+off:db+off+len(bytes_)]==bytes_
        texts=["Hello, world!","def add(a,b):\n    return a+b","नमस्ते 🌍","a\r\nb\t x","e\u0301","1234567890"]
        for mode in ("model","bos","no-bos"):
            a=call("qwen-tokenize-batch",model,mode,*texts);b=call("qwen-tokenize-batch",out,mode,*texts)
            assert a==b and len(a.splitlines())==len(texts)
        refusals=0;bad=d/"bad.gguf"
        for args in [(bundle,manifest,"0"*64,bad,budget,16*1024*1024),(bundle,manifest,msha,bad,budget-1,16*1024*1024),(bundle,manifest,msha,bad,budget,1024),(bundle,manifest,msha,out,budget,16*1024*1024)]:
            call("convert-qwen-hf-metadata",*args,ok=False);refusals+=1
        call("llama-run-ids",out,128,1,"q8zen4",9707,ok=False);refusals+=1
        call("qwen-chat-render",out,"generate","user","Hello",ok=False);refusals+=1
        # Exact self-consistent changed manifest cannot broaden publisher pin.
        p=bundle/"tokenizer_config.json";old=p.read_bytes();p.write_bytes(old+b" ")
        x,y=remanifest();call("convert-qwen-hf-metadata",bundle,manifest,x,bad,y,16*1024*1024,ok=False);refusals+=1;p.write_bytes(old)
        x,y=package(True);call("convert-qwen-hf-metadata",bundle,manifest,x,bad,y,16*1024*1024,ok=False);refusals+=1
        msha,budget=package()
        assert not bad.exists() and snapshots=={p.name:sha(p) for p in bundle.iterdir()} and sha(out)==receipt["sha256"] and sha(model)==MODEL and {k:sha(hf/k) for k in PINS}==PINS
        return {"schema":1,"binary_sha256":sha(binary),"official_qwen_gguf_sha256":MODEL,"publisher_hf_metadata_sha256":PINS,"output_sha256":receipt["sha256"],"output_bytes":receipt["bytes"],"selected_actual_norm_tensors":len(ROLES),"metadata_fields_byte_exact_to_publisher_gguf":len(keys),"native_tokenizer_policies":3,"native_exact_token_sequences":len(texts)*3,"original_hf_template_verbatim":True,"hf_native_normalization_equivalence":False,"generation_admitted":False,"refusals":refusals,"originals_unchanged":True,"scope":"Actual publisher HF metadata tokenizer/config translation, selected F32 norm payloads derived from official Qwen GGUF, exact native GGUF tokenizer arrays and raw IDs, no full HF model conversion or general chat/HF normalization equivalence."}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for a in ("altra","qwen","hf-metadata","output"):p.add_argument("--"+a,type=Path,required=True)
    a=p.parse_args();r=verify(a.altra.resolve(),a.qwen.resolve(),a.hf_metadata.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r,indent=2))
