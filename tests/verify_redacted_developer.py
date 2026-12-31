#!/usr/bin/env python3
"""Actual local developer entry points, explicit redaction and no shell export."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--binary",type=Path,required=True);ap.add_argument("--tiny",type=Path,required=True)
    a=ap.parse_args();binary=a.binary.resolve()
    with tempfile.TemporaryDirectory(prefix="altra-secret-path-") as tmp:
        p=Path(tmp)/"private-customer-prompt.gguf";shutil.copyfile(a.tiny,p)
        env={**os.environ,"ALTRA_HTTP_TOKEN":"ALTRA-SECRET-NEVER-SHARE","BLOOD_OFFLINE":"1"}
        def run(*args,ok=True):
            r=subprocess.run([str(binary),*map(str,args)],env=env,capture_output=True,timeout=90)
            if ok: assert r.returncode==0,r.stderr.decode(errors="replace")
            return r
        inspect=json.loads(run("inspect-gguf",p).stdout)
        assert inspect["schema"]==1
        inf=json.loads(run("model-info",p).stdout)
        assert inf["schema"]==1
        row=json.loads(run("quant-row",p,"token_embd.weight",0).stdout)
        assert row["evidence"]=="actual-packed-row-execution"
        doctor=run("doctor","--json","--model",p)
        report=run("bench-redacted",p,2,5,1,306,1724)
        for data in (doctor.stdout,report.stdout):
            for secret in (str(p),tmp,"private-customer-prompt","ALTRA-SECRET-NEVER-SHARE","raw_stdout_hex","raw_stderr_hex","prompt_ids"):
                assert secret.encode() not in data,secret
        result=json.loads(report.stdout)
        assert result["kind"]=="redacted-local-benchmark" and result["accepted"]
        assert result["network_requests"] is False and result["external_comparator"] is False
        assert result["model_sha256"]==hashlib.sha256(p.read_bytes()).hexdigest()
        assert result["prompt_count"]==3 and result["repeats"]==5
        assert len([r for r in result["observations"] if r["phase"]=="measured"])==10
        assert all(set(r)=={"phase","pair","fast","status","duration_ns","committed_count"} for r in result["observations"])
        assert all(r["status"]=="success" and r["committed_count"]==2 for r in result["observations"])
        bad=run("bench-redacted",p,2,5,99999,ok=False)
        assert bad.returncode and not bad.stdout
        print(json.dumps({"status":"passed","developer_entrypoints":["inspect-gguf","model-info","quant-row","doctor --json","bench-redacted"],"exact_measured_pairs":5,"redaction_sentinels_absent":True,"invalid_ids_refused":True}))
if __name__=="__main__":main()
