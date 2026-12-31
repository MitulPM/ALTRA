#!/usr/bin/env python3
"""Hosted pinned official MoE actual peer-cancellation qualification; no model copy."""
import argparse,hashlib,http.client,json,os,re,secrets,select,socket,struct,subprocess,time
from pathlib import Path
SHA="3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20"
MODEL="lfm2-moe-pinned-q8"
def verify(binary,model):
    assert model.stat().st_size==8868428480
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
    key=secrets.token_hex(32);env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    p=subprocess.Popen([str(binary),"serve-local-moe-compat",str(model),"0","9"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        assert select.select([p.stderr],[],[],180)[0]
        line=p.stderr.readline().decode();m=re.search(r"http://127\.0\.0\.1:(\d+)",line);assert m,(line,p.poll());port=int(m.group(1))
        def req(path,body=None,status=200):
            c=http.client.HTTPConnection("127.0.0.1",port,timeout=60)
            h={"Authorization":"Bearer "+key}
            if body is not None:h["Content-Type"]="application/json"
            try:
                c.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),h)
                r=c.getresponse();raw=r.read();assert r.status==status,(path,r.status,status,raw)
                assert r.getheader("Content-Type")=="application/json" and r.getheader("Connection")=="close"
                return json.loads(raw)
            finally:c.close()
        api="/altra/v1/generate"
        assert req("/health")["status"]=="ready"
        assert req("/altra/v1/models")["models"][0]["sha256"]==SHA
        assert not req("/altra/v1/capabilities")["network_fallback"]
        assert req(api,{"input_ids":[65536],"max_tokens":1},400)=={"error":"invalid_request"}
        assert req(api,{"input_ids":[1]*65,"max_tokens":1},400)=={"error":"invalid_request"}
        expected={"schema":1,"model":MODEL,"sha256":SHA,"token_ids":[37009,535,835],"finish_reason":"length"}
        short={"input_ids":[1],"max_tokens":3}
        assert req(api,short)==expected
        # Complete authenticated actual long inference request, then TCP RST
        # while native graph is processing. No simulated bridge or fixture.
        raw=json.dumps({"input_ids":[1]*64,"max_tokens":16}).encode()
        s=socket.create_connection(("127.0.0.1",port),timeout=30)
        s.sendall((f"POST {api} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {key}\r\nContent-Type: application/json\r\nContent-Length: {len(raw)}\r\n\r\n").encode()+raw)
        time.sleep(.3)
        s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0));s.close()
        assert req("/health")["status"]=="ready"
        assert req(api,short)==expected
        out,err=p.communicate(timeout=30);assert p.returncode==0 and out==b"" and key.encode() not in err
        logs=[dict(w.split("=",1) for w in l.split()[3:]) for l in err.decode().splitlines() if l.startswith("ALTRA sync cancelled family=moe ")]
        assert len(logs)==1,logs
        l=logs[0];assert l["phase"]=="prefill" and 0<int(l["completed"])<64 and int(l["requested"])==64,l
        return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"model_sha256":SHA,"actual_exact_native_ids_before_and_after_cancel":expected["token_ids"],
            "real_full_request_disconnect":l,"next_request_ready_and_actual_generation":True,"strict_bounds_and_no_fallback":True,"completed_connections":9,
            "scope":"Official resident MoE reference CPU HTTP, token-boundary peer cancellation only; no GPU or hard interruption claim."}
    finally:
        if p.poll() is None:p.kill();p.wait()
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary",type=Path);p.add_argument("model",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args();r=json.dumps(verify(a.binary.resolve(),a.model.resolve()),indent=2)
    if a.output:a.output.write_text(r+"\n")
    print(r)
