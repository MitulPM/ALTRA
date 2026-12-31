#!/usr/bin/env python3
"""Create isolated compiler source with separate exact v2 export set."""
import argparse,re,shutil
from pathlib import Path
from abi_v2_contract import API_V2

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("root",type=Path);p.add_argument("stage",type=Path);a=p.parse_args()
    root=a.root.resolve(strict=True);stage=a.stage.resolve(strict=True)
    if stage==root or any(stage.iterdir()):raise ValueError("Empty isolated stage required")
    shutil.copytree(root/"src",stage/"src")
    (stage/"src/c_abi.blood").unlink()
    module=stage/"src/c_abi_v2.blood";shutil.copyfile(root/"sdk/native-v2/c_abi_v2.blood",module)
    names=re.findall(r'@export\("([a-z0-9_]+)"\)',module.read_text())
    if set(names)!=API_V2 or len(names)!=len(API_V2):raise ValueError("ABI v2 export contract drift")
    old=(root/"package.blood").read_text()
    new,count=re.subn(r', "altra_abi_version_v1".*?"altra_gguf_preflight_v1"',', '+', '.join('"'+n+'"' for n in names),old)
    if count!=1:raise ValueError("v1 package contract changed: explicit review required")
    (stage/"package.blood").write_text(new,encoding="utf-8",newline="\n")
if __name__=="__main__":main()
