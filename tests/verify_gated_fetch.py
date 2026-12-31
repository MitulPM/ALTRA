#!/usr/bin/env python3
"""Native authorized gated transport proof with disposable loopback-only bearer.

No real HF token, model access, network provider, or gated asset is requested.
Synthetic data is explicitly not a model and never enters the engine graph.
"""
import argparse, hashlib, http.server, json, os, re, secrets, signal
from pathlib import Path
import subprocess, tempfile, threading, time
CHUNK=4*1024*1024

def verify(binary):
    binary=str(Path(binary).resolve(strict=True))
    token="hf_"+secrets.token_hex(24)
    wrong_token="hf_"+secrets.token_hex(24)
    signed="signature="+secrets.token_hex(16)
    payload=bytes(range(256))*((CHUNK*2)//256)+b"end"
    digest=hashlib.sha256(payload).hexdigest()
    initial_requests=[];cdn_requests=[];evil_requests=[]
    mode="direct";delay=False
    block=threading.Event();arrived=threading.Event();hold=False
    class Base(http.server.BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def send_payload(self,start,end,malformed=False):
            if start>end or end>=len(payload):self.send_error(416);return
            try:
                self.send_response(206)
                self.send_header("Content-Length",str(end-start+1))
                self.send_header("Content-Range",f"bytes {start+int(malformed)}-{end}/{len(payload)}")
                self.end_headers();self.wfile.write(payload[start:end+1])
            except (BrokenPipeError,ConnectionResetError):pass
        def interval(self):
            m=re.fullmatch(r"bytes=(\d+)-(\d+)",self.headers.get("Range",""))
            return tuple(map(int,m.groups())) if m else None
    class Initial(Base):
        def do_GET(self):
            auth=self.headers.get("Authorization","")=="Bearer "+token
            interval=self.interval()
            initial_requests.append((auth,interval))
            if not auth:self.send_error(403);return
            if self.path!="/fixture" or interval is None:self.send_error(400);return
            if hold and mode=="direct":arrived.set();block.wait(10)
            if mode=="direct" or mode=="bad-range":
                if delay and interval[0]>=CHUNK:time.sleep(1.2)
                self.send_payload(*interval,malformed=mode=="bad-range");return
            if mode=="redirect":loc=f"http://127.0.0.1:{cdn.server_port}/object?{signed}"
            elif mode=="evil":loc=f"http://127.0.0.1:{evil.server_port}/object?{signed}"
            elif mode=="same-origin":loc=f"http://127.0.0.1:{server.server_port}/object?{signed}"
            elif mode=="reflect":loc=f"http://127.0.0.1:{cdn.server_port}/object?token={token}"
            else:self.send_error(400);return
            self.send_response(302);self.send_header("Location",loc);self.send_header("Content-Length","0");self.end_headers()
    class CDN(Base):
        def do_GET(self):
            auth_present="Authorization" in self.headers
            interval=self.interval()
            cdn_requests.append((auth_present,interval))
            if self.path!="/object?"+signed or auth_present or interval is None:self.send_error(403);return
            if hold:arrived.set();block.wait(10)
            self.send_payload(*interval)
    class Evil(Base):
        def do_GET(self):evil_requests.append(True);self.send_error(400)
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Initial)
    cdn=http.server.ThreadingHTTPServer(("127.0.0.1",0),CDN)
    evil=http.server.ThreadingHTTPServer(("127.0.0.1",0),Evil)
    for s in (server,cdn,evil):threading.Thread(target=s.serve_forever,daemon=True).start()
    env={**os.environ,"ALTRA_HF_TOKEN":token};env.pop("ALTRA_OFFLINE",None)
    # These must never affect gated execution; an adversarial proxy or
    # certificate override cannot intercept an explicitly authorized request.
    env.update({"HTTP_PROXY":"http://127.0.0.1:1","HTTPS_PROXY":"http://127.0.0.1:1",
                "ALL_PROXY":"http://127.0.0.1:1","CURL_CA_BUNDLE":"/nonexistent/evil"})
    clean={k:v for k,v in env.items() if k!="ALTRA_HF_TOKEN"}
    def no_leak(*parts):
        for p in parts:
            assert token.encode() not in p and wrong_token.encode() not in p and signed.encode() not in p,"credential or signed redirect leaked"
    def command(path,sha=digest,authority="allow-loopback-auth-test"):
        return [binary,"catalog-fetch-gated-loopback-test",str(server.server_port),str(cdn.server_port),str(len(payload)),sha,str(path),authority]
    def run(args,ok=True,environment=None):
        proc=subprocess.run(args,capture_output=True,env=environment if environment is not None else env,timeout=120)
        no_leak(proc.stdout,proc.stderr)
        if ok:assert proc.returncode==0,("gated transfer refused",proc.returncode);return json.loads(proc.stdout)
        assert proc.returncode==2 and not proc.stdout,("unexpected refusal result",proc.returncode)
    def descendants(pid):
        # /proc/<pid>/task is hidden by some sandbox profiles. Read only
        # parent PID metadata, then restrict argv/env inspection to verified
        # descendants of this freshly spawned native ALTRA test process.
        by_parent={}
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():continue
            try:
                status=(entry/"status").read_text()
                parent=int(next(line.split(":",1)[1] for line in status.splitlines() if line.startswith("PPid:")))
            except (OSError,StopIteration,ValueError):continue
            by_parent.setdefault(parent,[]).append(int(entry.name))
        todo=[pid];seen=set()
        while todo:
            p=todo.pop()
            if p in seen:continue
            seen.add(p);todo.extend(by_parent.get(p,[]))
        return seen-{pid}
    def inspect_child(proc):
        # Server holds response: curl is definitely alive and request has
        # traversed stdin config. Neither child argv nor env may hold token
        # or signed redirect; auth is not passed through shell or file.
        found=False
        for _ in range(20):
            for p in descendants(proc.pid):
                try:
                    cmd=Path(f"/proc/{p}/cmdline").read_bytes();e=Path(f"/proc/{p}/environ").read_bytes()
                except OSError:continue
                try:running_curl=os.path.samefile(f"/proc/{p}/exe","/usr/bin/curl")
                except OSError:running_curl=False
                if running_curl:
                    no_leak(cmd,e);assert b"--config\0-\0" in cmd and b"ALTRA_HF_TOKEN=" not in e
                    assert b"--location" not in cmd and b"HTTP_PROXY=" not in e and b"CURL_CA_BUNDLE=" not in e
                    found=True
            if found:break
            time.sleep(.05)
        assert found,"could not inspect actual curl child"
    refusals=[]
    try:
        with tempfile.TemporaryDirectory(prefix="altra-gated-fetch-") as work:
            d=Path(work);dest=d/"auth.gguf"
            # Pre-network authority/token/path validation, exact official
            # command refused offline; no real provider call.
            valid=[binary,"catalog-fetch-gated","org/model","a"*40,"model.gguf",str(len(payload)),digest,str(d/"provider.gguf"),"allow-gated-network"]
            for label,args,ev in [
                ("missing-token",command(dest),clean),("invalid-token",command(dest),{**clean,"ALTRA_HF_TOKEN":token+"\nheader=x"}),
                ("no-authority",command(dest,authority="no"),env),("offline",command(dest),{**env,"ALTRA_OFFLINE":"1"}),
                ("provider-offline",valid,{**env,"ALTRA_OFFLINE":"1"}),("provider-no-authority",valid[:-1]+["no"],env),
                ("provider-url-injection",valid[:2]+["https://evil.invalid/model"]+valid[3:],env),
                ("provider-unpinned-revision",valid[:3]+["main"]+valid[4:],env),
                ("provider-pickle",valid[:4]+["model.pkl"]+valid[5:],env),
                ("provider-path-traversal",valid[:4]+["../model.gguf"]+valid[5:],env)]:
                before=(len(initial_requests),len(cdn_requests));run(args,ok=False,environment=ev)
                assert (len(initial_requests),len(cdn_requests))==before and not dest.exists() and not Path(str(dest)+".altra-download").exists()
                refusals.append(label)
            # Valid-format wrong token is rejected by actual authenticating server.
            bad=d/"no-access.gguf";run(command(bad),ok=False,environment={**env,"ALTRA_HF_TOKEN":wrong_token})
            assert not bad.exists() and initial_requests[-1][0] is False;refusals.append("upstream-access-denied")
            # Real credential delivery checked at live child process level.
            hold=True;arrived.clear();block.clear()
            proc=subprocess.Popen(command(dest),env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                assert arrived.wait(10);inspect_child(proc);hold=False;block.set()
                out,err=proc.communicate(timeout=90);no_leak(out,err);assert proc.returncode==0
                direct=json.loads(out);assert direct["published"] and direct["gated_credentials_supported"] and direct["credential_transport"]=="stdin-config"
            finally:
                block.set()
                if proc.poll() is None:proc.kill();proc.wait()
            assert hashlib.sha256(dest.read_bytes()).hexdigest()==digest
            # Actual signed redirect URL passed via stdin only; second server
            # receives no Authorization. Both initial and CDN body exact.
            mode="redirect";hold=True;arrived.clear();block.clear();redirected=d/"redirect.gguf"
            proc=subprocess.Popen(command(redirected),env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                assert arrived.wait(10);inspect_child(proc);hold=False;block.set()
                out,err=proc.communicate(timeout=90);no_leak(out,err);assert proc.returncode==0
                rr=json.loads(out);assert rr["provider_qualification"]=="synthetic-loopback-only"
            finally:
                block.set()
                if proc.poll() is None:proc.kill();proc.wait()
            assert hashlib.sha256(redirected.read_bytes()).hexdigest()==digest and all(not a for a,_ in cdn_requests)
            for m in ("evil","same-origin","reflect","bad-range"):
                mode=m;target=d/(m+".gguf");before=len(cdn_requests)
                run(command(target),ok=False);assert not target.exists()
                assert not evil_requests and len(cdn_requests)==before
                refusals.append("redirect-or-range-"+m)
            # Explicit cancellable/resumable committed prefix with fresh
            # owner token required on every invocation.
            mode="direct";delay=True;resume=d/"resume.gguf"
            proc=subprocess.Popen(command(resume),env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                while True:
                    line=proc.stderr.readline();no_leak(line)
                    assert line,"no committed prefix"
                    if f"committed_bytes={CHUNK}".encode() in line:break
                proc.send_signal(signal.SIGINT)
                out,err=proc.communicate(timeout=45);no_leak(out,err);assert proc.returncode==130 and not out
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
            state=Path(str(resume)+".altra-download");progress=state/"PROGRESS"
            assert progress.read_text().endswith(f"committed={CHUNK}\n")
            assert (state/"PAYLOAD").stat().st_size==len(payload) and (state/"PAYLOAD").stat().st_blocks*512>=len(payload)
            before=len(initial_requests);run(command(resume),ok=False,environment=clean)
            assert len(initial_requests)==before and not resume.exists()
            delay=False;rr=run(command(resume));assert rr["resumed_from_bytes"]==CHUNK and initial_requests[before][1][0]==CHUNK
            assert hashlib.sha256(resume.read_bytes()).hexdigest()==digest;refusals.append("resume-no-token")
            before=len(initial_requests);run(command(resume),ok=False);assert len(initial_requests)==before;refusals.append("no-overwrite")
            bad=d/"checksum.gguf";run(command(bad,sha="0"*64),ok=False);assert not bad.exists();refusals.append("wrong-checksum")
            unrelated=d/"unrelated.gguf";stage=Path(str(unrelated)+".altra-download");stage.mkdir(mode=0o700);(stage/"user-file").write_text("keep")
            run(command(unrelated),ok=False);assert sorted(p.name for p in stage.iterdir())==["user-file"];refusals.append("unrelated-stage-no-lock")
            for p in d.rglob("*"):
                if p.is_file():no_leak(p.read_bytes())
            return {"schema":1,"passed":True,"synthetic_only":True,"real_gated_provider_access":False,"actual_auth_header_seen":True,
                    "actual_live_curl_argv_env_redacted":True,"redirect_signed_url_not_argv_env_or_logs":True,"credential_not_forwarded":True,
                    "direct_and_redirect_sha256":digest,"durable_resume_bytes":CHUNK,"refusals":refusals,"offline_validation":True,
                    "strict_origin_parser_native_test":True,"model_weights_downloaded":False}
    finally:
        block.set()
        for s in (server,cdn,evil):s.shutdown();s.server_close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary");a=p.parse_args()
    print(json.dumps(verify(a.binary),indent=2))
