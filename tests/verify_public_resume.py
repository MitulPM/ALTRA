#!/usr/bin/env python3
"""Actual public pinned Tiny download interruption and resume; no credentials."""
import argparse, hashlib, json, os, pathlib, re, selectors, signal, subprocess, tempfile,time
CHUNK=4*1024*1024
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
SIZE=26671328
URL="https://huggingface.co/ggml-org/tiny-llamas/resolve/99dd1a73db5a37100bd4ae633f4cfce6560e1567/stories15M-q8_0.gguf"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--binary",type=pathlib.Path,required=True);parser.add_argument("--reference",type=pathlib.Path,required=True);parser.add_argument("--output",type=pathlib.Path,required=True);a=parser.parse_args()
    b=a.binary.resolve(strict=True);ref=a.reference.resolve(strict=True)
    assert ref.stat().st_size==SIZE and digest(ref)==SHA
    env={"PATH":"/usr/bin:/bin","LC_ALL":"C"}
    out={"binary_sha256":digest(b),"public_url":URL,"expected_sha256":SHA,"expected_bytes":SIZE,"credential_used":False,"status":"held"}
    try:
        with tempfile.TemporaryDirectory(prefix="altra-public-resume-",dir="/tmp") as td:
            dest=pathlib.Path(td)/"official.gguf";stage=pathlib.Path(str(dest)+".altra-download")
            cmd=[str(b),"catalog-fetch","stories15m-q8",str(dest),"allow-network"]
            def run_cmd(c,e=env):return subprocess.run(c,env=e,capture_output=True,timeout=180)
            for c,e in [(cmd[:-1]+["no-consent"],env),(cmd,{**env,"ALTRA_OFFLINE":"1"})]:
                p=run_cmd(c,e);assert p.returncode!=0 and not p.stdout and not dest.exists() and not stage.exists()
            child=subprocess.Popen(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            stderr=bytearray();seen=0;cancelled=False
            try:
                sel=selectors.DefaultSelector();sel.register(child.stderr,selectors.EVENT_READ)
                deadline=time.monotonic()+90
                while time.monotonic()<deadline and child.poll() is None:
                    if not sel.select(timeout=0.25):continue
                    line=child.stderr.readline()
                    if not line:break
                    stderr.extend(line)
                    m=re.search(rb"committed_bytes=(\d+) total_bytes=(\d+)",line)
                    if m:
                        seen=int(m[1]);assert int(m[2])==SIZE
                        if 0<seen<SIZE:
                            child.send_signal(signal.SIGINT);cancelled=True;break
                if not cancelled and child.poll() is None:child.send_signal(signal.SIGINT)
                stdout,tail=child.communicate(timeout=45);stderr.extend(tail)
            finally:
                if child.poll() is None:child.kill();child.wait()
            out.update(interrupt_observed=cancelled,interrupt_exit=child.returncode,first_progress_bytes=seen,
                       initial_transport_status=stderr.decode(errors="replace")[-600:])
            if not cancelled or child.returncode!=130:
                # Do not treat transport refusal, completion or early cancellation as resume evidence.
                return 2
            assert not stdout and not dest.exists()
            marker=(stage/"PROGRESS").read_text()
            m=re.fullmatch(r"ALTRA_DOWNLOAD_V1\nsource="+re.escape(URL)+r"\nsha256="+SHA+r"\nbytes="+str(SIZE)+r"\ncommitted=(\d+)\n",marker)
            assert m;committed=int(m[1]);assert seen<=committed<SIZE and committed%CHUNK==0
            part=stage/"PAYLOAD";assert part.stat().st_size==SIZE and part.stat().st_blocks*512>=SIZE
            with part.open("rb") as p,ref.open("rb") as r:
                prefix=p.read(committed);assert prefix==r.read(committed)
                out["exact_retained_prefix_sha256"]=hashlib.sha256(prefix).hexdigest()
            out["committed_before_resume"]=committed
            result=run_cmd(cmd)
            out["resume_exit"]=result.returncode
            if result.returncode!=0:
                out["resume_transport_status"]=result.stderr.decode(errors="replace")[-600:];return 2
            receipt=json.loads(result.stdout)
            assert receipt["published"] is True and receipt["resumed_from_bytes"]==committed and receipt["sha256"]==SHA and receipt["bytes"]==SIZE and receipt["gated_credentials_supported"] is False
            first=re.search(rb"committed_bytes=(\d+) total_bytes=(\d+)",result.stderr)
            assert first and int(first[1])==committed and int(first[2])==SIZE
            assert dest.stat().st_size==SIZE and digest(dest)==SHA and not part.exists()
            p=run_cmd(cmd);assert p.returncode!=0 and not p.stdout and digest(dest)==SHA
            assert digest(ref)==SHA
            out.update(status="pass",exact_resume_receipt=receipt,original_unchanged=True,offline_no_stage=True,no_authority_no_stage=True,no_overwrite=True)
            return 0
    finally:
        a.output.write_text(json.dumps(out,indent=2)+"\n")
        print(json.dumps(out,indent=2))
if __name__=="__main__":raise SystemExit(main())
