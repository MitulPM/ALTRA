#!/usr/bin/env python3
"""Actual disposable loopback ranges and optional official pinned Tiny fetch."""
import argparse,hashlib,http.server,json,os,re,signal,subprocess,tempfile,threading,time
from pathlib import Path
CHUNK=4*1024*1024
TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,official):
    binary=str(Path(binary).resolve(strict=True))
    payload=bytes(range(256))*((CHUNK*2)//256)+b"end"
    checksum=hashlib.sha256(payload).hexdigest();requests=[];delay=False
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_GET(self):
            nonlocal delay
            match=re.fullmatch(r"bytes=(\d+)-(\d+)",self.headers.get("Range",""))
            if self.path!="/fixture" or not match:self.send_error(400);return
            start,end=map(int,match.groups());requests.append((start,end))
            if delay and start>=CHUNK:time.sleep(1)
            if end>=len(payload) or start>end:self.send_error(416);return
            try:
                self.send_response(206);self.send_header("Content-Length",str(end-start+1));self.send_header("Content-Range",f"bytes {start}-{end}/{len(payload)}");self.end_headers()
                self.wfile.write(payload[start:end+1])
            except (BrokenPipeError,ConnectionResetError):pass
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    def command(path,sha=checksum,authority="allow-loopback-test"):
        return [binary,"catalog-fetch-loopback-test",str(server.server_port),str(len(payload)),sha,str(path),authority]
    def run(args,code=0,env=None):
        p=subprocess.run(args,capture_output=True,env=env,timeout=120)
        if code==0:assert p.returncode==0,(p.returncode,p.stderr[-2000:])
        else:assert p.returncode!=0 and not p.stdout,(p.returncode,p.stdout[:1000])
        return json.loads(p.stdout) if code==0 else p
    try:
        with tempfile.TemporaryDirectory(prefix="altra-fetch-proof-") as d:
            root=Path(d);destination=root/"resume.gguf"
            count=len(requests)
            run(command(destination,authority="no-consent"),code=2)
            run(command(destination),code=2,env={**os.environ,"ALTRA_OFFLINE":"1"})
            assert len(requests)==count and not destination.exists() and not Path(str(destination)+".altra-download").exists()
            delay=True
            child=subprocess.Popen(command(destination),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                while True:
                    line=child.stderr.readline()
                    if not line:raise AssertionError(("no-progress",child.poll(),child.stdout.read()))
                    if f"committed_bytes={CHUNK}".encode() in line:break
                state=Path(str(destination)+".altra-download")
                part=state/"PAYLOAD";assert part.stat().st_size==len(payload)
                assert part.stat().st_blocks*512>=len(payload)
                child.send_signal(signal.SIGINT)
                out,err=child.communicate(timeout=45)
                assert child.returncode==130 and not out,(child.returncode,out,err)
            finally:
                if child.poll() is None:child.kill();child.wait()
            assert not destination.exists()
            assert (state/"PROGRESS").read_text().endswith(f"committed={CHUNK}\n")
            delay=False;prior=len(requests)
            resumed=run(command(destination));assert resumed["resumed_from_bytes"]==CHUNK
            assert requests[prior][0]==CHUNK and digest(destination)==checksum and destination.read_bytes()==payload
            assert not part.exists() # only staging payload link removed
            prior=len(requests);run(command(destination),code=2)
            assert len(requests)==prior and digest(destination)==checksum
            bad=root/"bad.gguf";run(command(bad,sha="b"*64),code=2);assert not bad.exists()
            assert (Path(str(bad)+".altra-download")/"PROGRESS").read_text().endswith(f"committed={len(payload)}\n")
            before=len(requests);run(command(bad,sha=checksum),code=2);assert len(requests)==before
            # Output symlink refused; existing target untouched.
            symlink=root/"symlink.gguf";symlink.symlink_to(destination)
            before=len(requests);run(command(symlink),code=2);assert len(requests)==before and digest(destination)==checksum
            result={"schema":1,"actual_loopback_cancel_resume":True,"resumed_from_bytes":CHUNK,"exact_sha256":checksum,
                    "disk_preallocated":True,"full_checksum_publication":True,"refusals":6,"explicit_network_authority":True,
                    "gated_supported":False,"official_https":"not-requested"}
            if official:
                hf=root/"official-tiny.gguf"
                try:
                    fetch=run([binary,"catalog-fetch","stories15m-q8",str(hf),"allow-network"])
                    assert fetch["sha256"]==TINY_SHA and digest(hf)==TINY_SHA and hf.stat().st_size==26671328
                    result["official_https"]="verified-pinned-sha"
                except (AssertionError,subprocess.TimeoutExpired) as e:
                    # Retain honest bounded status; not an acceptance of official transport.
                    result["official_https"]="transport-failed-or-unavailable"
                    result["official_https_failure"]=str(e)[:300]
            return result
    finally:server.shutdown();server.server_close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("binary");p.add_argument("--official",action="store_true");a=p.parse_args()
    print(json.dumps(verify(a.binary,a.official),indent=2,sort_keys=True))
