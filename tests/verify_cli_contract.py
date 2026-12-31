#!/usr/bin/env python3
"""Validate the public contract against real native help/dispatch and model."""
import argparse
import json
from pathlib import Path
import re
import subprocess

SHA = "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
p=argparse.ArgumentParser()
p.add_argument("binary",type=Path)
p.add_argument("model",type=Path)
a=p.parse_args()
binary=a.binary.resolve()
model=str(a.model.resolve())

def run(*args, code=0):
    res=subprocess.run([binary,*args],capture_output=True,timeout=90)
    assert res.returncode==code,(args,res.returncode,res.stderr.decode(errors="replace"))
    return res.stdout

help_bytes=run("--help")
assert help_bytes==run("help")==run()
assert run("--version")==run("version")==run("-V")
assert run("-h")==help_bytes
assert run("completion","bash")==run("--completion","bash")
assert run("--capabilities")==run("capabilities")
doc=json.loads(run("cli-contract"))
assert doc["schema"]==1 and doc["cli_contract"]=="1.0"
assert doc["headless"] is True and doc["tui_required"] is False
records={r["verb"]:r for r in doc["commands"]}
assert len(records)==len(doc["commands"])
forms={}
for line in help_bytes.decode().splitlines():
    if line.startswith("  altra "):
        form=line[8:]
        forms.setdefault(form.split()[0],[]).append(form)
assert set(records)==set(forms)
for k, v in forms.items():
    assert records[k]["forms"]==v
# Detect undocumented native dispatch spellings. profiles-* is dispatched
# by its own registry; all other actual literal branches are in main.
root=Path(__file__).resolve().parents[1]
main=(root/"src/main.blood").read_text().split("pub fn main()",1)[1]
dispatch=set(re.findall(r'args\[0\]\s*==\s*"([^"]+)"',main))
user_cli=(root/"src/user_cli.blood").read_text()
dispatch.update(re.findall(r'k=="([^"]+)"',user_cli))
profiles=(root/"src/profile_registry.blood").read_text()
dispatch.update(re.findall(r'command\s*==\s*"(profiles-[^"]+)"',profiles))
aliases={alias for item in records.values() for alias in item["aliases"]}
assert dispatch==set(records)|aliases,(dispatch-set(records)-aliases,set(records)-dispatch)
assert records["lfm-graph"]["stability"]=="developer-experimental"
stable={k for k,v in records.items() if v["stability"]=="stable-v1"}
expected={"help","version","status","completion","cli-contract","operator-contract","operator-check","capabilities","support-matrix",
          "feature-flags","catalog-transport-status","catalog-official","model-info","inspect-gguf","verify-model","plan",
          "tokenizer-info","token-count-model","tokenize-model","detokenize","qwen-fim-inspect","qwen-fim","qwen-fim-score",
          "detokenize-stream","prompt-inspect","generate","generation-config-schema","generation-config-man","serve-local","doctor",
          "run","tokenize","chat","serve","check","list","pull","import","show","remove","ps","load","unload","pause","resume","drain","stop","cache-clear","restart-plan","convert","quantize","quantize-plan","quantize-mixed","quantize-mixed-plan","quant-tensor-proof","importance-measure","quantize-importance","monitor","auto-plan","catalog-fetch-gated","candidate-init","candidate-stage","candidate-promote","candidate-rollback","candidate-status"}
assert stable==expected
assert b"not qualified" in run("status")
for verb,args in {
    "capabilities":[], "support-matrix":[], "feature-flags":[], "catalog-official":[],
    "model-info":[model], "inspect-gguf":[model], "verify-model":[model,SHA],
    "plan":[model,"128"], "tokenizer-info":[model], "doctor":["--json"],
    "prompt-inspect":[model,"128","2","raw","Hello"],
}.items():
    result=json.loads(run(verb,*args))
    assert result["schema"]==1,verb
ids=run("tokenize-model",model,"Once upon").decode().splitlines()
assert ids and int(run("token-count-model",model,"Once upon"))==len(ids)
assert run("detokenize",model,*ids)
events=[json.loads(x) for x in run("detokenize-stream",model,*ids).splitlines()]
assert events[-1]["event"]=="done" and events[-1]["token_count"]==len(ids)
assert run("generate","--model",model,"--sha256",SHA,"--max-tokens","3","--mode","scalar","--ids","1","9038","2501")==b"263\n931\n29892\n"
for args in (("no-such-command",),("cli-contract","unexpected"),
             ("version","unexpected"),("help","unexpected"),
             ("status","unexpected"),("generate","--unknown-flag")):
    assert not run(*args,code=2)
print(json.dumps({"status":"passed","cli_contract":"1.0","inventory_forms":sum(map(len,forms.values())),
                  "commands":len(records),"stable_commands":len(stable),
                  "direct_runtime_stable_commands":21,
                  "ordinary_verb_verification":"tests/verify_user_cli.py",
                  "serve_local_verification":"tests/verify_python_sdk.py",
                  "dispatch_help_contract_equal":True,"invalid_cases":6}))
