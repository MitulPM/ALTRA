#!/usr/bin/env python3
"""Actual opt-in private immutable context rebuild and budget pressure."""
import hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
M=1024*1024
def digest(b):return hashlib.sha256(b).hexdigest()
def fit(c):
    kv=((c+15)//16)*6*288*16*8
    scratch=16*M+(288*20+768*6+32000*3+c*4)*8
    return kv,kv+scratch,26671328+kv+scratch+256*M
def verify(binary,model):
    binary,model=map(lambda p:Path(p).resolve(strict=True),(binary,model))
    assert digest(model.read_bytes())==SHA
    def invoke(*a,ok=True):
        p=subprocess.run([str(binary),*map(str,a)],capture_output=True,timeout=120)
        assert (p.returncode==0)==ok,(a[:4],p.returncode,p.stdout[:300],p.stderr[-600:])
        if not ok:assert not p.stdout
        return p.stdout
    with tempfile.TemporaryDirectory(prefix="altra-shrink-") as td:
        d=Path(td).resolve();d.chmod(0o700)
        src=d/"input.ids";src.write_text(",".join(map(str,[1,306,1724]*13+[1])));src.chmod(0o600)
        old=d/"prior.altra-session"
        start=json.loads(invoke("private-session-start",old,model,SHA,src,3))
        prior=old.read_bytes();old_sha=digest(prior);assert old_sha==start["revision_sha256"]
        old_ids=list(map(int,prior.decode().splitlines()[6].split(",")))
        rows=[]
        for cap,keep in ((25,4),(17,2)):
            result=d/f"new-{cap}.altra-session"
            r=json.loads(invoke("private-session-shrink",old,old_sha,result,model,SHA,64,3,keep,fit(cap)[2]))
            assert r["effective_context"]==cap and r["requested_context"]==64 and r["keep_prefix_tokens"]==keep
            assert r["caller_host_ceiling_bytes"]==fit(cap)[2] and r["conservative_host_reserve_bytes"]==fit(cap)[2]
            assert r["runtime_workspace_reserved_bytes"]==fit(cap)[1]
            retain=cap-3;tail=retain-keep
            ids=old_ids[:keep]+old_ids[-tail:]
            assert r["retained_ids"]==ids and r["removed_middle_tokens"]==len(old_ids)-retain
            assert r["prefill_computed_tokens"]==retain and r["kv_reused_tokens"]==0
            exact=list(map(int,invoke("llama-run-ids",model,cap,3,"scalar",*ids).split()))
            assert r["output_ids"]==exact
            stored=result.read_bytes();fields=stored.decode().splitlines()
            assert fields[5]==old_sha and list(map(int,fields[6].split(",")))==ids+exact
            assert r["revision_sha256"]==digest(stored) and result.stat().st_mode&0o777==0o600
            assert r["actual_resident_kv_bytes"]==fit(len(ids)+len(exact))[0]
            assert r["old_revision_preserved"] and not r["sliding_window"] and not r["in_place_kv_shift"]
            assert old.read_bytes()==prior
            invoke("private-session-shrink",old,old_sha,result,model,SHA,64,3,keep,fit(cap)[2],ok=False)
            assert result.read_bytes()==stored
            rows.append(dict(capacity=cap,kept_prefix=keep,kept_tail=tail,removed_middle=r["removed_middle_tokens"],output_ids=exact,actual_resident_kv_bytes=r["actual_resident_kv_bytes"],pressure_bound=fit(cap)[2],revision_sha256=r["revision_sha256"]))
        missing=d/"refused.altra-session"
        cases=[(old,"0"*64,missing,model,SHA,64,3,4,fit(25)[2]),(old,old_sha,missing,model,SHA,64,3,4,1),(old,old_sha,missing,model,SHA,64,3,24,fit(25)[2]),(old,old_sha,missing,model,"0"*64,64,3,4,fit(25)[2]),(old,old_sha,missing,model,SHA,64,3,4,fit(64)[2]),(old,old_sha,old,model,SHA,64,3,4,fit(25)[2])]
        for a in cases:invoke("private-session-shrink",*a,ok=False);assert not missing.exists() and old.read_bytes()==prior
        # Original immutable revision remains usable in an ordinary new process.
        extra=d/"extra.ids";extra.write_text("306");extra.chmod(0o600)
        revived=d/"revived.altra-session"
        rr=json.loads(invoke("private-session-continue",old,old_sha,revived,model,SHA,extra,1))
        assert rr["previous_revision_sha256"]==old_sha and rr["recovered_history_tokens"]==len(old_ids) and old.read_bytes()==prior
    return dict(schema=1,binary_sha256=digest(binary.read_bytes()),model_sha256=SHA,actual_rebuilt=rows,old_revision_unchanged_and_resumable=True,refusals=len(cases)+2,kv_reuse_claimed=False,architecture_sliding_window_claimed=False)
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
