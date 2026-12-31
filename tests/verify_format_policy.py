#!/usr/bin/env python3
"""Independent actual CLI negative and positive model-admission proof."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pickle
import subprocess
import tempfile

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--tiny", type=Path, required=True)
    a = ap.parse_args()
    binary, model = a.binary.resolve(), a.tiny.resolve()
    env = {**os.environ, "BLOOD_OFFLINE": "1"}
    def run(*args):
        return subprocess.run([str(binary), *map(str,args)], env=env, capture_output=True, timeout=30)
    p=run("format-policy")
    assert p.returncode==0
    policy=json.loads(p.stdout)
    assert policy["runtime"]=={"gguf":"validated-model-only"}
    assert set(policy["inspection_only"])=={"safetensors","split-gguf","big-endian-gguf"}
    assert policy["optional_adapters"]==[]
    assert all(policy[k] is False for k in ("requests_network","executes_artifact_code","implicit_conversion","implicit_external_engine"))
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        # No executable object is constructed; pickle bytes contain an inert string only.
        model_inputs={
            "foreign.onnx":b"\x08\x08\x12\x04ALTR",
            "foreign.mlx":b"MLX\x00\x01",
            "unsafe.pt":pickle.dumps({"weights":[1,2,3]},protocol=4),
            "unsafe.pkl":pickle.dumps({"note":"inert test"},protocol=4),
            "foreign.safetensors":(2).to_bytes(8,"little")+b"{}",
            "config.json":b'{"auto_map":{"AutoModel":"remote.Custom"},"trust_remote_code":true}',
            "disguised.gguf":pickle.dumps({"weights":[1,2,3]},protocol=4),
        }
        before={}
        for name,data in model_inputs.items():
            path=d/name;path.write_bytes(data)
            before[name]=hashlib.sha256(data).hexdigest()
            r=run("generate","--model",path,"--max-tokens",2,"--ids",1)
            assert r.returncode!=0 and not r.stdout, (name,r.returncode)
        for value in (d,"https://example.invalid/model.gguf","hf://Qwen/unknown"):
            r=run("generate","--model",value,"--max-tokens",2,"--ids",1)
            assert r.returncode!=0 and not r.stdout
        assert {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in d.iterdir()}==before
        for flag in ("--trust-remote-code","--convert","--engine"):
            r=run("generate","--model",model,flag,"--max-tokens",2,"--ids",1)
            assert r.returncode!=0 and not r.stdout
    assert run("generate","--model",model,"--max-tokens",2,"--ids",1).stdout==b"9038\n2501\n"
    print(json.dumps({"status":"passed","unsupported_inputs_refused":10,"unsupported_flags_refused":3,"artifacts_unchanged":True,"actual_gguf_tokens":[9038,2501],"optional_adapters_not_implemented":True}))
if __name__=="__main__":main()
