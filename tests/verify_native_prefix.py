#!/usr/bin/env python3
"""Actual pinned Tiny owner/session KV reuse with fresh state/logit bit parity."""
import hashlib,json,os,re,secrets,shutil,socket,struct,subprocess,sys,tempfile,time,urllib.error,urllib.request
from pathlib import Path
import verify_catalog_lifecycle as checker
TINY_SHA=checker.TINY_SHA
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-prefix-v1.json"
SPEC=json.loads(DOC.read_bytes());checker.SPEC=SPEC
B="/altra/v1/prefix/"
def audit():
    declared={(m.upper(),p) for p,ops in SPEC["paths"].items() for m in ops}
    actual=set(re.findall(r'"(GET|POST) (/[a-z0-9/-]+) HTTP/1\.1"=>\.',(DOC.parent.parent/"src/http_prefix.blood").read_text()))
    assert declared==actual=={("GET","/health"),("GET",B+"status"),*{("POST",B+x) for x in ("generate","evict","stop")}}
    try:import jsonschema
    except ImportError:pass
    else:
        for s in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(s)
    return len(declared)
def sid(n):return f"{n:064x}"
class Prefix:
    def __init__(self,binary,cat):
        self.keys={x:secrets.token_hex(32) for x in ("admin","a","b")};self.log=tempfile.TemporaryFile();self.validated=0
        self.child=subprocess.Popen([str(binary),"serve-local-prefix",str(cat),"tiny",TINY_SHA,"0","250"],env={**os.environ,"ALTRA_PREFIX_ADMIN_TOKEN":self.keys["admin"],"ALTRA_PREFIX_USER_A_TOKEN":self.keys["a"],"ALTRA_PREFIX_USER_B_TOKEN":self.keys["b"]},stdout=self.log,stderr=self.log)
        self.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        end=time.monotonic()+20
        while time.monotonic()<end:
            self.log.seek(0);m=re.search(rb"127.0.0.1:(\d+); bearer required",self.log.read())
            if m:self.port=int(m.group(1));self.url=f"http://127.0.0.1:{self.port}";break
            assert self.child.poll() is None
            time.sleep(.02)
        else:self.close();raise AssertionError("listener missing")
    def close(self):
        if self.child.poll() is None:self.child.terminate()
        try:self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
        self.log.seek(0);log=self.log.read();assert all(x.encode() not in log for x in self.keys.values());self.log.close()
    def req(self,path,body=None,role="a",origin=None):
        h={}
        if role in self.keys:h["Authorization"]="Bearer "+self.keys[role]
        if origin:h["Origin"]=origin
        data=None
        if body is not None:data=json.dumps(body,separators=(",",":")).encode();h["Content-Type"]="application/json"
        method="POST" if data is not None else "GET"
        req=urllib.request.Request(self.url+path,data=data,headers=h,method=method)
        try:
            with self.op.open(req,timeout=40) as r:code,row,headers=r.status,json.load(r),r.headers
        except urllib.error.HTTPError as e:code,row,headers=e.code,json.load(e),e.headers
        assert headers["Cache-Control"]=="no-store" and headers.get("Access-Control-Allow-Origin") is None
        assert all(k not in json.dumps(row)+str(headers) for k in self.keys.values())
        schema=SPEC["paths"][path][method.lower()]["responses"][str(code)]["content"]["application/json"]["schema"]
        assert checker.valid(row,schema),(path,code,row)
        self.validated+=1;return code,row
    def generate(self,session,ids,role="a",extra=None):
        body={"session_id":sid(session),"alias":"tiny","sha256":TINY_SHA,"input_ids":ids,"max_tokens":3}
        if extra:body.update(extra)
        return self.req(B+"generate",body,role)
    def status(self,role="a"):return self.req(B+"status",role=role)[1]
    def disconnect(self,session,ids,steps,delay,role="a"):
        data=json.dumps({"session_id":sid(session),"alias":"tiny","sha256":TINY_SHA,"input_ids":ids,"max_tokens":steps}).encode()
        c=socket.create_connection(("127.0.0.1",self.port),timeout=5)
        c.sendall((f"POST {B}generate HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nAuthorization: Bearer {self.keys[role]}\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\n\r\n").encode()+data)
        time.sleep(delay)
        c.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0));c.close()
    def cancellation_logs(self):
        self.log.seek(0)
        return [dict(x.split("=",1) for x in l.split()[3:]) for l in self.log.read().decode().splitlines() if l.startswith("ALTRA sync cancelled family=tiny-prefix ")]

def verify(binary,tiny):
    routes=audit();binary,tiny=map(lambda p:Path(p).resolve(strict=True),(binary,tiny))
    with tempfile.TemporaryDirectory(prefix="altra-prefix-") as d:
        root=Path(d);cat=root/"catalog";checker.call(binary,"catalog-init",cat)
        disposable=root/"tiny.gguf";shutil.copyfile(tiny,disposable)
        checker.call(binary,"catalog-add-reference",cat,"tiny",disposable,TINY_SHA)
        before={str(p.relative_to(cat)):hashlib.sha256(p.read_bytes()).hexdigest() for p in cat.rglob("*") if p.is_file()}
        p=Prefix(binary,cat)
        try:
            assert p.generate(1,[1],role="none")[0]==401
            assert p.generate(1,[1],role="admin")[0]==403
            assert p.req(B+"evict",{},"admin")[0]==403
            assert p.req(B+"status",role="a",origin="https://foreign.invalid")[0]==403
            assert p.status()["cached_prefix_tokens"]==p.status("b")["cached_prefix_tokens"]==0
            assert p.status("admin")["cached_prefix_tokens"] is None
            first=p.generate(1,[1,306])[1]
            assert (first["prefill_reused_tokens"],first["prefill_computed_tokens"])==(0,2)
            again=p.generate(1,[1,306])[1]
            assert (again["prefill_reused_tokens"],again["prefill_computed_tokens"])==(2,0)
            assert again["token_ids"]==first["token_ids"] and again["prefill_state_sha256"]==first["prefill_state_sha256"]
            extended=p.generate(1,[1,306,1724])[1]
            assert (extended["prefill_reused_tokens"],extended["prefill_computed_tokens"])==(2,1)
            # Same opaque session ID and full sequence, different owner, must
            # compute fresh; exact full K/V + next logits digest and IDs match.
            fresh=p.generate(1,[1,306,1724],"b")[1]
            assert (fresh["prefill_reused_tokens"],fresh["prefill_computed_tokens"])==(0,3)
            assert fresh["scope_sha256"]!=extended["scope_sha256"]
            assert fresh["prefill_state_sha256"]==extended["prefill_state_sha256"] and fresh["token_ids"]==extended["token_ids"]
            b_hit=p.generate(1,[1,306,1724],"b")[1]
            assert b_hit["prefill_reused_tokens"]==3 and b_hit["prefill_computed_tokens"]==0
            new_session=p.generate(2,[1,306,1724])[1]
            assert new_session["scope_sha256"]!=extended["scope_sha256"] and new_session["prefill_reused_tokens"]==0
            assert new_session["prefill_state_sha256"]==fresh["prefill_state_sha256"] and new_session["token_ids"]==fresh["token_ids"]
            # Shorter or divergent prefix cannot use stored state.
            divergent=p.generate(2,[1,306,17])[1]
            assert divergent["prefill_reused_tokens"]==0 and divergent["prefill_computed_tokens"]==3
            shorter=p.generate(2,[1,306])[1]
            assert shorter["prefill_reused_tokens"]==0 and shorter["prefill_state_sha256"]==first["prefill_state_sha256"]
            # Strict unsupported identities and incomplete request don't mutate cache.
            old=p.status()
            assert p.generate(2,[1,306],extra={"alias":"different"})[0]==400
            assert p.generate(2,[1,306],extra={"sha256":"0"*64})[0]==400
            for field in ("template","tokenizer","adapter","mode"):
                assert p.generate(2,[1,306],extra={field:"changed"})[0]==400
            c=socket.create_connection(("127.0.0.1",p.port),timeout=5)
            c.sendall(f"POST {B}generate HTTP/1.1\r\nHost: 127.0.0.1:{p.port}\r\nAuthorization: Bearer {p.keys['a']}\r\nContent-Type: application/json\r\nContent-Length: 200\r\n\r\n{{".encode());c.close()
            assert p.status()==old
            # Actual admitted full request, not a partial HTTP submission.
            # Abort a divergent 64-ID prefill and a decode using the old
            # accepted warm prefix. Neither candidate may commit any state.
            old_b=p.status("b")
            p.disconnect(99,[1]*64,16,.04)
            assert p.status()==old and p.status("b")==old_b
            p.disconnect(2,[1,306],16,.07)
            assert p.status()==old and p.status("b")==old_b
            cancellation=p.cancellation_logs()
            assert len(cancellation)==2,cancellation
            assert cancellation[0]["phase"]=="prefill" and int(cancellation[0]["completed"])<64
            assert cancellation[1]["phase"]=="decode" and int(cancellation[1]["completed"])<16
            accepted=p.generate(2,[1,306])[1]
            assert accepted["prefill_reused_tokens"]==2 and accepted["prefill_computed_tokens"]==0
            assert accepted["prefill_state_sha256"]==shorter["prefill_state_sha256"] and accepted["token_ids"]==shorter["token_ids"]
            assert p.status("b")==old_b
            assert p.req(B+"evict",{})[1]["removed_payload_bytes"]==old["retained_payload_bytes"]
            assert p.status()["cached_prefix_tokens"]==p.status()["retained_payload_bytes"]==0
            assert p.status("b")["cached_prefix_tokens"]==3
            assert p.generate(1,[1,306,1724],"b")[1]["prefill_reused_tokens"]==3
            after=p.generate(2,[1,306])[1];assert after["prefill_reused_tokens"]==0 and after["prefill_state_sha256"]==first["prefill_state_sha256"]
            assert p.req(B+"stop",{},"admin")[0]==200 and p.child.wait(timeout=5)==0
        finally:p.close()
        # Stale same-size source replacement invalidates cache, no output.
        u=Prefix(binary,cat)
        try:
            assert u.generate(3,[1])[0]==200
            replacement=root/"replacement";shutil.copyfile(disposable,replacement)
            with replacement.open("r+b") as f:f.write(b"BAD!")
            os.replace(replacement,disposable)
            assert u.generate(3,[1])==(503,{"error":"model_unavailable"})
            assert u.child.wait(timeout=5)==2
        finally:u.close()
        assert before=={str(x.relative_to(cat)):hashlib.sha256(x.read_bytes()).hexdigest() for x in cat.rglob("*") if x.is_file()}
    return {"schema":1,"routes":routes,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"model_sha256":TINY_SHA,"actual_identical_prefix_reuse":[2,0],"actual_extended_prefix_reuse":[2,1],"other_owner_fresh_computation":[0,3],"actual_extended_output_ids":extended["token_ids"],"fresh_vs_reused_native_kv_logits_sha256":extended["prefill_state_sha256"],"exact_state_and_output_parity":True,"owner_session_scope_isolated":True,"divergent_and_shorter_prefix_refused":True,"unsupported_template_tokenizer_adapter_mode_refused":True,"wrong_model_alias_and_digest_refused":True,"owner_eviction_releases_actual_payload_and_other_owner_unaffected":True,"incomplete_submit_no_cache_change":True,"actual_prefill_and_decode_disconnect_no_cache_or_metrics_commit":True,"native_cancellation_logs":cancellation,"prior_owner_prefix_after_cancel_exact_reuse":True,"same_size_stale_source_invalidated_and_refused":True,"no_persisted_raw_history_or_keys":True,"wire_validated_responses":p.validated+u.validated}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
