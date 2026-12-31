#!/usr/bin/env python3
"""Actual native preflight and effective sampler profile; no downloads."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import tempfile

def cli(binary, args, code=None):
    p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=180)
    if code is not None:
        assert p.returncode==code,(args[:4],p.returncode,p.stderr[-300:])
    return p

def result(binary, args):
    p=cli(binary,args,0)
    return [json.loads(x) for x in p.stdout.splitlines()]

def check(binary,kind,model):
    vocab,eos,ctx,prompt=(32000,2,128,1) if kind=="tiny" else (128000,124900,131072,124894)
    base=["sample-ids",kind,model,1]
    greedy=["--seed","7","--top-k","5","--top-p","0.8","--top-logprobs","3"]
    dry=result(binary,[*base,*greedy,"--preflight","--",prompt])[0]
    assert dry["type"]=="preflight" and not dry["payload_mapped"] and not dry["runtime_validated"]
    assert 0<dry["header_bytes"]<=dry["probe_prefix_bytes"]<dry["file_bytes"]
    expected=dry["profile"]["effective"]
    assert expected["vocabulary"]==vocab and expected["model_context"]==ctx
    assert expected["sampler_context"]==128 and expected["prompt_tokens"]==1
    assert expected["seed"] is None and expected["top_k"] is None and expected["top_p"] is None
    assert expected["candidate_upper_bound"]==1 and expected["top_logprobs_upper_bound"]==1
    assert expected["eos_token"]==eos and expected["eos_stop_active"]
    assert dry["profile"]["requested"]["top_k"]==5
    active=result(binary,[*base,*greedy,"--",prompt])
    assert active[0]["type"]=="config" and active[0]["profile"]==dry["profile"]
    assert active[0]["header_bound_to_mapping"] and active[0]["header_sha256"]==dry["header_sha256"]
    assert len(active[1]["top_logprobs"])==1 and active[-1]["generated_tokens"]==1
    stochastic=["--seed","42","--temperature","0.7","--top-k","4","--top-logprobs","8",
                "--repeat-penalty","1.1","--repeat-last-n","32","--ban-token",str(eos)]
    sdry=result(binary,[*base,*stochastic,"--preflight","--",prompt])[0]
    se=sdry["profile"]["effective"]
    assert se["seed"]==42 and se["top_k"]==4 and se["candidate_upper_bound"]==4
    assert se["top_logprobs_upper_bound"]==4 and se["penalties_active"] and se["history_window_upper_bound"]==1
    assert not se["eos_stop_active"] and se["ban_count"]==1
    sampled=result(binary,[*base,*stochastic,"--",prompt])
    assert sampled[0]["profile"]==sdry["profile"] and sampled[1]["id"]!=eos
    assert 1<=len(sampled[1]["top_logprobs"])<=4 and sampled[-1]["generated_tokens"]==1
    invalid=[
        ["--unknown","1"],["--seed","1","--seed","2"],["--temperature","nan"],
        ["--top-p","1.5"],["--top-k",str(vocab+1)],["--ban-token",str(vocab)],
        ["--bias","2:1","--ban-token","2"],["--bias","2:1","--bias","2:2"],
        ["--repeat-last-n","0","--presence-penalty","0.1"],["--repeat-last-n","129"],
        ["--stop-hex","ab","--stop-hex","ab"],["--stop-hex","x1"],["--deadline-ms","3600001"],
        ["--top-logprobs","21"],["--preflight","--preflight"]]
    missing=model.parent/"definitely-nonexistent-sampler-input.gguf"
    assert not missing.exists()
    for flags in invalid:
        p=cli(binary,["sample-ids",kind,missing,1,*flags,"--",prompt],2)
        assert not p.stdout and b"Invalid sampling arguments" in p.stderr
    p=cli(binary,["sample-ids",kind,missing,128,"--",prompt,prompt],2)
    assert not p.stdout and b"Invalid sampling arguments" in p.stderr
    p=cli(binary,["sample-ids",kind,missing,1,"--",vocab],2)
    assert not p.stdout and b"Invalid sampling arguments" in p.stderr
    p=cli(binary,["sample-ids","qwen",missing,1,"--",1],2)
    assert not p.stdout and b"Unsupported model kind" in p.stderr
    # Real file under the wrong family must be refused by header preflight.
    other="lfm" if kind=="tiny" else "tiny"
    p=cli(binary,["sample-ids",other,model,1,"--preflight","--",1],2)
    assert not p.stdout and b"preflight refused before mapping" in p.stderr
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"fake.gguf"
        with model.open("rb") as f:prefix=f.read(dry["header_bytes"])
        key=b"tokenizer.ggml.eos_token_id"
        start=struct.pack("<Q",len(key))+key
        assert prefix.count(start)==1
        pos=prefix.index(start)+len(start)
        code=struct.unpack_from("<I",prefix,pos)[0]
        assert code in (4,10)  # GGUF unsigned 32-bit or unsigned 64-bit.
        layout="<I" if code==4 else "<Q"
        assert struct.unpack_from(layout,prefix,pos+4)[0]==eos
        changed=bytearray(prefix);struct.pack_into(layout,changed,pos+4,eos+1)
        with path.open("wb") as f:f.write(changed);f.truncate(dry["file_bytes"])
        p=cli(binary,["sample-ids",kind,path,1,"--preflight","--",prompt],2)
        assert not p.stdout and b"preflight refused before mapping" in p.stderr
        # Valid-length descriptor with a missing graph role is refused
        # by the header-only copy of the actual graph admission.
        role=b"output_norm.weight" if kind=="tiny" else b"token_embd_norm.weight"
        desc=struct.pack("<Q",len(role))+role
        assert prefix.count(desc)==1
        changed=prefix.replace(desc,desc[:-1]+b"x")
        with path.open("wb") as f:f.write(changed);f.truncate(dry["file_bytes"])
        p=cli(binary,["sample-ids",kind,path,1,"--preflight","--",prompt],2)
        assert not p.stdout and b"preflight refused before mapping" in p.stderr
        # Syntactically malformed files fail before mapping; no config output.
        path.write_bytes(b"GGUF-invalid")
        p=cli(binary,["sample-ids",kind,path,1,"--",prompt],2)
        assert not p.stdout and b"preflight refused before mapping" in p.stderr
    return {"model":kind,"header_probe_bytes":dry["probe_prefix_bytes"],"header_bytes":dry["header_bytes"],
            "file_bytes":dry["file_bytes"],"greedy_token":active[1]["id"],"sampled_token":sampled[1]["id"],
            "preflight_runtime_profiles_equal":True,"negative_arguments_before_file_access":len(invalid)+3,
            "negative_model_headers_before_mapping":4,"real_runtime_cases":2,"preflight_cases":2}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True)
    p.add_argument("--tiny",type=Path);p.add_argument("--lfm",type=Path)
    a=p.parse_args();assert a.tiny or a.lfm
    print(json.dumps({"status":"passed","models":[check(a.altra.resolve(),k,m.resolve()) for k,m in (("tiny",a.tiny),("lfm",a.lfm)) if m]}))
