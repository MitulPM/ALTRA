#!/usr/bin/env python3
"""Exact native Tiny external artifact eligibility with real execution controls."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
from verify_tiny_lora import adapter
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def safe(p,name):
    raw=json.dumps({name:{"dtype":"F32","shape":[1],"data_offsets":[0,4]}},separators=(",",":")).encode()
    raw+=b" "*(-len(raw)%8);p.write_bytes(struct.pack("<Q",len(raw))+raw+bytes(4))
def verify(binary,model):
    assert digest(model)==SHA
    def cli(*args,code=0,receipt=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=90)
        assert r.returncode==code,(args[0],r.returncode,r.stderr[-1000:],r.stdout[:250])
        if receipt:return json.loads(r.stdout)
        return r
    def check(role,fmt,path,*,code=0,sha=None,base=model,bsha=SHA,receipt=True):
        j=cli("artifact-compatibility",base,bsha,role,fmt,path,sha or digest(path),code=code,receipt=receipt)
        if not receipt:assert not j.stdout;return
        assert j["base_sha256"]==bsha and j["artifact_sha256"]==(sha or digest(path)) and j["base_identity_verified"] and j["artifact_identity_verified"]
        assert j["base_architecture"]=="llama" and j["role"]==role and j["declared_format"]==fmt and j["eligible"]==(code==0)
        assert not j["activated"] and not j["runtime_executed"] and not j["source_modified"]
        return j
    with tempfile.TemporaryDirectory(prefix="altra-external-compat-") as td:
        d=Path(td)
        lora=d/"name-is-not-a-role.bin";a=np.full((2,288),.01,dtype=np.float32);b=np.zeros((32000,2),dtype=np.float32);b[17]=[4,4]
        ad=adapter(lora,a,b)
        r=check("lora","safetensors",lora);assert r["base_graph_validated"] and r["role_geometry_validated"] and r["details"]=={"target":"output.weight","rank":2,"alpha":2,"dtype":"F32","scale_bp_range":[0,20000]}
        # Real ordinary LoRA runtime uses the same exact validated bytes.
        req=d/"req.json";req.write_text(json.dumps({"schema":1,"requests":[{"input_ids":[1,263],"adapter":ad}]}))
        result=cli("tiny-lora-run",model,SHA,req,digest(req));assert result["requests"][0]["adapter"]["sha256"]==digest(lora)
        assert result["requests"][0]["base_logits_sha256"]!=result["requests"][0]["logits_sha256"]
        raw=bytearray(model.read_bytes());meta,ts,_,_,at,_=parse(raw[:727136]);dims,code,off=ts["output.weight"];assert code==8 and tuple(dims)==(288,32000)
        stride=288//32*34;start=at+off+931*stride;raw[start:start+stride]=bytes(stride)
        draft=d/"no-meaningful-name";draft.write_bytes(raw)
        dr=check("separate-draft","gguf",draft);assert dr["base_graph_validated"] and dr["role_geometry_validated"] and dr["details"]["tokenizer_values_exact"] and not dr["details"]["draft_head"]
        result=cli("tiny-draft-verify",model,SHA,draft,digest(draft),128,2,2,0,"cpu",1,"f32","q8-tokenizer-exact",1024**3,"refuse",1,9038,2501,receipt=False)
        events=[json.loads(x) for x in result.stdout.splitlines()];assert events[-1]["token_ids"]==[263,931] and events[-1]["proposed_tokens"]>0
        refused=[]
        # Exact structurally plausible externally declared roles still cannot
        # activate non-existent graph branches, irrespective of filenames.
        for role,name,fmt in [("adapter","adapter.weight","safetensors"),("draft-head","mtp.weight","safetensors"),("vision-projector","vision_projector.weight","safetensors"),("audio-projector","audio_projector.weight","safetensors"),("ple","per_layer_embedding.weight","safetensors")]:
            p=d/f"{role}.safetensors";safe(p,name);neg=check(role,fmt,p,code=2)
            assert neg["base_graph_validated"] and not neg["role_geometry_validated"] and neg["reason"]=="external-role-not-implemented-for-reference-dense-text-graph"
            refused.append(role)
        bad=d/"bad.safetensors"
        for kind,changes in [("wrong-base",{"base_sha256":"0"*64}),("wrong-target",{"target":"blk.0.attn_q.weight"}),("wrong-rank",{"rank":"3"}),("wrong-alpha",{"alpha":"17"})]:
            adapter(bad,a,b,**changes);neg=check("lora","safetensors",bad,code=2);assert not neg["role_geometry_validated"];refused.append(kind)
        nan=a.copy();nan[0,0]=np.nan;adapter(bad,nan,b);neg=check("lora","safetensors",bad,code=2);assert not neg["role_geometry_validated"];refused.append("nonfinite")
        # Same architecture/profile shape and file length don't create a
        # compatible base revision for a SHA-bound adapter.
        neg=check("lora","safetensors",lora,base=draft,bsha=digest(draft),code=2);assert not neg["base_graph_validated"];refused.append("base-revision-not-admitted")
        # Draft header still parses but exact tokenizer/metadata differs.
        needle=b"tokenizer.ggml.tokens";i=raw.find(needle);assert i>=0
        # Change same-length tokenizer name to break exact schema (no parse
        # or shape coercion permitted).
        raw[i:i+len(needle)]=b"tokenizer.ggml.tokenx"
        altered=d/"tokenizer-changed.gguf";altered.write_bytes(raw)
        neg=check("separate-draft","gguf",altered,code=2);assert not neg["role_geometry_validated"];refused.append("draft-tokenizer-changed")
        # Exact pin and explicit permissions/bindings.
        for kwargs in [{"sha":"0"*64},{"bsha":"0"*64},{"sha":SHA}]:
            check("lora","safetensors",lora,code=2,receipt=False,**kwargs);refused.append("digest")
        link=d/"link";link.symlink_to(lora);check("lora","safetensors",link,code=2,receipt=False);refused.append("symlink")
        check("unknown","safetensors",lora,code=2,receipt=False);refused.append("unknown-role")
        check("separate-draft","safetensors",lora,code=2,receipt=False);refused.append("wrong-format")
        assert digest(model)==SHA and digest(lora)==ad["sha256"]
        return dict(schema=1,binary_sha256=digest(binary),base_sha256=SHA,lora_sha256=digest(lora),draft_sha256=digest(draft),actual_lora_runtime=True,actual_draft_runtime=True,refusals=refused,whole_c03_r5_accepted=False,positive_projector_ple_external_head=False,source_unchanged=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);a=p.parse_args();print(json.dumps(verify(a.binary.resolve(),a.tiny.resolve()),sort_keys=True))
