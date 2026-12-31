#!/usr/bin/env python3
"""Actual process startup refusal on a valid but wrong TinyStories GGUF.
No real full MoE execution asserted. Requires the ordinary pinned fixture."""
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"

def main():
    if len(sys.argv)!=3:raise SystemExit("usage: verify_moe_resident_refusal.py /absolute/altra /absolute/stories15M-q8_0.gguf")
    binary,model=(Path(v).resolve(strict=True) for v in sys.argv[1:])
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
    key=secrets.token_hex(32)
    cases=[(str(model),"0","1",key),(str(model),"0","1",None),
           (str(model),"65536","1",key),(str(model),"0","0",key)]
    for path,port,connections,token in cases:
        env={"PATH":"/usr/bin:/bin","LC_ALL":"C"}
        if token is not None:env["ALTRA_HTTP_TOKEN"]=token
        p=subprocess.run([str(binary),"serve-local-moe-compat",path,port,connections],
                         env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=45,check=False)
        assert p.returncode!=0 and b"HTTP ready at" not in p.stderr+p.stdout
        assert key.encode() not in p.stderr+p.stdout
    print("4 actual MoE startup refusal cases: wrong valid artifact, absent bearer, invalid port/connection cap; no listener readiness or token disclosure")
if __name__=="__main__":main()
