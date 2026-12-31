#!/usr/bin/env python3
"""Actual optional local mTLS relay with disposable CA, exact native ALTRA."""
import argparse,hashlib,http.client,json,os,re,secrets,select,socket,ssl,struct,subprocess,sys,tempfile,time
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
MODEL="tinystories-llama-reference"
ROOT=Path(__file__).resolve().parents[1]
PROXY=ROOT/"scripts/altra_tls_proxy.py"
def certificates(root):
    # No persistent certs or external CA/network. Two disposable CAs.
    def run(*args):
        subprocess.run(["openssl",*args],cwd=root,check=True,capture_output=True,timeout=20)
    for name in ("trusted","untrusted"):
        run("req","-x509","-newkey","rsa:2048","-nodes","-days","1","-sha256",
            "-subj",f"/CN=ALTRA disposable {name} CA","-keyout",f"{name}.key","-out",f"{name}.crt","-addext","basicConstraints=critical,CA:TRUE","-addext","keyUsage=critical,keyCertSign,cRLSign")
    def leaf(name,ca,server=False):
        run("req","-newkey","rsa:2048","-nodes","-subj",f"/CN={name}","-keyout",f"{name}.key","-out",f"{name}.csr")
        ext="basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage="+("serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n" if server else "clientAuth\n")
        (root/f"{name}.ext").write_text(ext)
        run("x509","-req","-in",f"{name}.csr","-CA",f"{ca}.crt","-CAkey",f"{ca}.key","-CAcreateserial","-days","1","-sha256","-extfile",f"{name}.ext","-out",f"{name}.crt")
        (root/f"{name}.key").chmod(0o600)
    leaf("server","trusted",True);leaf("client","trusted");leaf("other","untrusted")
def verify(binary,model):
    assert hashlib.sha256(model.read_bytes()).hexdigest()==SHA
    openssl=subprocess.check_output(["openssl","version"],text=True).strip()
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    with tempfile.TemporaryDirectory(prefix="altra-disposable-mtls-") as d:
        root=Path(d);certificates(root)
        engine=subprocess.Popen([str(binary),"serve-local",str(model),"0","9"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        relay=None
        try:
            assert select.select([engine.stderr],[],[],30)[0]
            line=engine.stderr.readline().decode();m=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert m,(line,engine.poll());up=int(m.group(1))
            common=[sys.executable,str(PROXY),"--listen-port","0","--upstream-port",str(up),"--server-cert",str(root/"server.crt"),"--server-key",str(root/"server.key"),"--client-ca",str(root/"trusted.crt"),"--max-connections","15"]
            # Refuse world-readable key and any attempt to configure nonloopback.
            (root/"server.key").chmod(0o644)
            assert subprocess.run(common,capture_output=True,timeout=10).returncode==2
            (root/"server.key").chmod(0o600)
            assert subprocess.run(common+["--bind","0.0.0.0"],capture_output=True,timeout=10).returncode==2
            (root/"alias.key").symlink_to(root/"server.key")
            alias=common.copy();alias[alias.index("--server-key")+1]=str(root/"alias.key")
            assert subprocess.run(alias,capture_output=True,timeout=10).returncode==2
            relay=subprocess.Popen(common,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            assert select.select([relay.stdout],[],[],15)[0];ready=json.loads(relay.stdout.readline())
            assert ready["listen_host"]==ready["upstream_host"]=="127.0.0.1" and ready["upstream_port"]==up
            assert ready["tls"]=="1.3" and ready["client_certificate_required"] and ready["native_bearer_preserved"]
            port=ready["listen_port"]
            # Independent OS-bound socket check, not just reported metadata.
            listening=Path("/proc/net/tcp").read_text().splitlines()[1:]
            for n in (up,port):
                addresses=[r.split()[1] for r in listening if r.split()[1].endswith(f":{n:04X}") and r.split()[3]=="0A"]
                assert addresses==[f"0100007F:{n:04X}"],addresses
            def context(client="client",ca="trusted",tls12=False):
                ctx=ssl.create_default_context(cafile=str(root/f"{ca}.crt"))
                assert ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED
                ctx.minimum_version=ctx.maximum_version=ssl.TLSVersion.TLSv1_2 if tls12 else ssl.TLSVersion.TLSv1_3
                if client:ctx.load_cert_chain(str(root/f"{client}.crt"),str(root/f"{client}.key"))
                ctx.set_alpn_protocols(["http/1.1"])
                return ctx
            def request(path,body=None,status=200,*,token=key,ctx=None,host=None,extra=None):
                c=http.client.HTTPSConnection("127.0.0.1",port,context=ctx or context(),timeout=25)
                h={"Host":host or f"127.0.0.1:{up}"}
                if token:h["Authorization"]="Bearer "+token
                if body is not None:h["Content-Type"]="application/json"
                if extra:h.update(extra)
                try:
                    c.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),h)
                    r=c.getresponse();data=r.read();assert r.status==status,(r.status,status,data)
                    assert r.getheader("Cache-Control")=="no-store"
                    return json.loads(data)
                finally:c.close()
            def refused(ctx,hostname="127.0.0.1"):
                raw=socket.create_connection(("127.0.0.1",port),timeout=10)
                try:
                    with ctx.wrap_socket(raw,server_hostname=hostname) as s:
                        s.sendall(f"GET /health HTTP/1.1\r\nHost: 127.0.0.1:{up}\r\nAuthorization: Bearer {key}\r\n\r\n".encode())
                        data=s.recv(1024)
                        assert not data,data
                except (ssl.SSLError,ConnectionResetError,BrokenPipeError,EOFError):
                    pass
                finally:raw.close()
            refused(context(client=None));refused(context(client="other"))
            refused(context(ca="untrusted"));refused(context(),hostname="not-local.invalid")
            refused(context(tls12=True))
            # Raw plaintext is never accepted or forwarded by the TLS port.
            s=socket.create_connection(("127.0.0.1",port),timeout=10)
            try:
                s.sendall(f"GET /health HTTP/1.1\r\nHost: 127.0.0.1:{up}\r\nAuthorization: Bearer {key}\r\n\r\n".encode())
                try:data=s.recv(1024)
                except ConnectionResetError:data=b""
                assert not data.startswith(b"HTTP/"),data
            finally:s.close()
            # Successful mutual TLS alone is insufficient: native bearer and
            # host/origin controls remain in authority.
            assert request("/health")["status"]=="ready"
            assert request("/health",status=401,token=None)=={"error":"unauthorized"}
            assert request("/health",status=401,token="0"*64)=={"error":"unauthorized"}
            assert request("/health",status=400,host="foreign.invalid")=={"error":"invalid_request"}
            assert request("/health",status=403,extra={"Origin":"https://foreign.invalid"})=={"error":"forbidden_origin"}
            expected=json.loads(subprocess.check_output([str(binary),"generate","--model",str(model),"--max-tokens","3","--output","json","--ids","1","9038"],text=True,stderr=subprocess.DEVNULL))["token_ids"]
            observed=request("/altra/v1/generate",{"input_ids":[1,9038],"max_tokens":3})
            assert observed["model"]==MODEL and observed["sha256"]==SHA and observed["token_ids"]==expected
            # Genuine SSE passes through unchanged and arrives before native
            # graph completion, not buffered by the TLS relay.
            c=http.client.HTTPSConnection("127.0.0.1",port,context=context(),timeout=30)
            h={"Host":f"127.0.0.1:{up}","Authorization":"Bearer "+key,"Content-Type":"application/json"}
            payload={"model":MODEL,"prompt":[1,9038],"max_tokens":3,"stream":True}
            try:
                c.request("POST","/v1/completions",json.dumps(payload),h)
                r=c.getresponse();assert r.status==200 and r.getheader("Content-Type").startswith("text/event-stream")
                parts=[];first=None;done=None;finish=None
                while True:
                    row=r.readline()
                    if not row:break
                    assert row.startswith(b"data: ") and r.readline()==b"\n",row
                    if row.strip()==b"data: [DONE]":done=time.monotonic_ns();continue
                    obj=json.loads(row[6:]);choice=obj["choices"][0]
                    if choice["text"]:
                        if first is None:first=time.monotonic_ns()
                        parts.append(choice["text"])
                    if choice["finish_reason"] is not None:finish=choice["finish_reason"]
                assert first and done>first and finish=="length" and parts
            finally:c.close()
            # TLS client disappears mid-stream: the relay must close the
            # ordinary native connection, not retain a detached inference.
            raw=json.dumps(dict(payload,max_tokens=16)).encode()
            with context().wrap_socket(socket.create_connection(("127.0.0.1",port),timeout=10),server_hostname="127.0.0.1") as cut:
                cut.sendall((f"POST /v1/completions HTTP/1.1\r\nHost: 127.0.0.1:{up}\r\nAuthorization: Bearer {key}\r\nContent-Type: application/json\r\nContent-Length: {len(raw)}\r\n\r\n").encode()+raw)
                f=cut.makefile("rb")
                try:
                    assert f.readline().startswith(b"HTTP/1.1 200 ")
                    while f.readline()!=b"\r\n":pass
                    row=f.readline();assert row.startswith(b"data: ")
                    assert json.loads(row[6:])["choices"][0]["text"]
                    cut.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0))
                finally:f.close()
            assert request("/health")["status"]=="ready"
            tail,err=relay.communicate(timeout=20);assert relay.returncode==0,(tail,err)
            stopped=json.loads(tail);assert stopped["accepted"]==15 and 8<=stopped["completed_tunnels"]<=9,stopped
            out,native_err=engine.communicate(timeout=20);assert engine.returncode==0 and out==b""
            assert key.encode() not in err+native_err+tail
            records=[dict(w.split("=",1) for w in l.split()[2:]) for l in native_err.decode().splitlines() if l.startswith("ALTRA SSE ")]
            assert len(records)==2 and records[0]["complete"]=="true"
            assert records[1]["complete"]=="false" and 0<int(records[1]["generated"])<16 and records[1]["result"] in {"peer-unavailable","write-refused","finish-write-refused"},records
            assert 0<int(records[0]["first_data_written_ns"])<int(records[0]["last_generated_ns"])
            return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"model_sha256":SHA,
                    "python_version":sys.version.split()[0],"python_ssl":ssl.OPENSSL_VERSION,"openssl_cli":openssl,
                    "both_listeners_os_confirmed_loopback":True,"tls13_mutual_certificate_verified":True,
                    "absent_or_untrusted_client_cert_refused_before_backend":True,"untrusted_server_and_wrong_hostname_refused":True,
                    "legacy_tls_and_plaintext_refused":True,"nonloopback_and_insecure_key_configuration_refused":True,
                    "native_bearer_host_origin_remain_enforced":True,"actual_native_generation_ids":expected,
                    "actual_sse_client_first_text_to_done_ns":done-first,"native_first_write_before_last_generated_ns":int(records[0]["last_generated_ns"])-int(records[0]["first_data_written_ns"]),
                    "relay_connections":stopped,"actual_native_cancel_after_tls_peer_disconnect":records[1],"next_request_ready_after_tls_disconnect":True,"no_forwarded_failed_handshake":True,"no_certificates_or_keys_retained":True,
                    "scope":"Opt-in loopback-only TLS relay using system OpenSSL; no nonloopback/public binding or external exposure; no custom crypto."}
        finally:
            if relay is not None and relay.poll() is None:relay.kill();relay.wait()
            if engine.poll() is None:engine.kill();engine.wait()
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("binary",type=Path);parser.add_argument("tiny",type=Path)
    args=parser.parse_args();print(json.dumps(verify(args.binary.resolve(),args.tiny.resolve()),sort_keys=True))
