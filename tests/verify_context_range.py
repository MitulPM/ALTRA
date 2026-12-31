#!/usr/bin/env python3
"""Independent complete geometry lattice and actual full-context page/cache certification."""
import hashlib,itertools,json,struct,subprocess,sys,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse,rewrite
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
M=1024*1024
def digest_file(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def shape(path):
    with path.open("rb") as f:md,*_=parse(f.read(16*M))
    arch=md["general.architecture"][1][8:].decode()
    def uint(name):
        typ,raw,*_=md[f"{arch}.{name}"]
        return struct.unpack("<I" if typ==4 else "<Q",raw)[0]
    h=uint("attention.head_count");emb=uint("embedding_length")
    return dict(embedding=emb,feed_forward=uint("feed_forward_length"),layers=uint("block_count"),heads=h,
                kv_heads=uint("attention.head_count_kv") if f"{arch}.attention.head_count_kv" in md else h,
                head_dim=emb//h,model_context=uint("context_length"),
                vocab=struct.unpack_from("<Q",md["tokenizer.ggml.tokens"][1],4)[0])
def plan(d,c,k,v):
    perpage=d["layers"]*d["kv_heads"]*d["head_dim"]*16
    pages=(c+15)//16
    f32=perpage*pages*8
    typed=perpage*pages*((4 if k=="f32" else 2)+(4 if v=="f32" else 2))
    scratch=16*M+(d["embedding"]*20+d["feed_forward"]*6+d["vocab"]*3+c*4)*8
    return [typed,f32,scratch,f32+scratch] if f32<=512*M and scratch<=128*M else None
def verify(binary,tiny,qwen=None):
    binary,tiny=map(lambda p:Path(p).resolve(strict=True),(binary,tiny))
    assert digest_file(tiny)==TINY
    tiny_shape=shape(tiny);raw=tiny.read_bytes();md,ts,_,_,base,_=parse(raw)
    lattice_rows=[];runs=[]
    def invoke(*args,ok=True,timeout=600):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=timeout)
        assert (r.returncode==0)==ok,(args[:7],r.returncode,r.stdout[:400],r.stderr[:600])
        if not ok:assert not r.stdout
        return r.stdout
    def lattice(model,sha,policy,k,v,d):
        r=json.loads(invoke("llama-context-range",model,sha,policy,k,v,"lattice"))
        assert r["model_sha256"]==sha and r["K_dtype"]==k and r["V_dtype"]==v
        assert all(r[key]==value for key,value in d.items())
        cap=min(8192,d["model_context"])
        assert r["geometry_context_limit"]==cap and r["engine_context_limit"]==8192
        expected=[plan(d,c,k,v) for c in range(1,cap+1)]
        assert r["capacities"]==expected and r["admitted_geometry_count"]==sum(v is not None for v in expected)
        assert not r["runtime_admitted"] and not r["weight_mapping"] and not r["physical_rss_measured"] and not r["actual_payload_allocated_bytes"]
        lattice_rows.append(dict(sha=sha,policy=policy,k=k,v=v,total=cap,admitted=r["admitted_geometry_count"],last_geometry=expected[-1]))
    def execute(model,sha,policy,k,v,d,cap,ids):
        assert len(ids)==cap
        r=json.loads(invoke("llama-context-range",model,sha,policy,k,v,"execute",*ids))
        assert r["model_sha256"]==sha and r["capacity"]==cap and r["model_context"]==d["model_context"]
        assert r["K_dtype"]==k and r["V_dtype"]==v and r["arithmetic"]==("q8zen4" if sha==QWEN else "scalar")
        expected=plan(d,cap,k,v)
        assert r["reserved_kv_payload_bytes"]==expected[0] and r["f32_reference_reserved_bytes"]==expected[1]
        assert r["workspace_reserved_bytes"]>=expected[3]+2*expected[1]+16*M
        perpos=[plan(d,c,k,v)[0] for c in range(1,cap+1)]
        assert r["actual_page_payload_bytes_by_position"]==perpos
        assert r["full_requested_context_executed"] and r["committed_positions"]==cap
        b=sorted({c for c in (1,15,16,17,31,32,33,63,64,65,127,128,129,255,256,257,511,512,513,cap-1,cap) if 1<=c<=cap})
        rows=r["cache_boundary_checks"];assert [x["position"] for x in rows]==b
        assert r["cache_boundary_count"]==len(b)
        for row in rows:
            pos=row["position"]
            assert row["copied_prefix_positions"]==pos-1
            assert row["actual_allocated_kv_payload_bytes"]==perpos[pos-1]
            assert row["cached_state_sha256"]==row["uninterrupted_state_sha256"]
            assert row["cached_logits_sha256"]==row["uninterrupted_logits_sha256"]
            assert all(len(row[key])==64 for key in ("prefix_sha256","cached_state_sha256","cached_logits_sha256"))
            # Adjacent observed checkpoints verify the copied actual prefix
            # corresponds to the prior observed uninterrupted state.
            if pos-1 in b:assert row["prefix_sha256"]==rows[b.index(pos-1)]["uninterrupted_state_sha256"]
        assert all(r[key] for key in ("changed_model_refused","changed_K_and_V_dtype_refused","changed_rope_refused","over_capacity_refused_without_mutation"))
        assert not r["semantic_long_context_quality_verified"]
        assert r["raw_cache_payload_exact"] and r["actual_live_pair_payload_bytes"]==2*perpos[-1]
        assert r["populated_prefix_invalidations"]==sum(pos>1 for pos in b)
        assert all(row["cached_raw_payload_sha256"]==row["uninterrupted_raw_payload_sha256"] and row["wrong_model_dtype_rope_refused_without_mutation"] for row in rows)
        if sys.platform.startswith("linux"):assert r["physical_rss_measured"] and r["observed_process_memory"]["after_clone_release"]["peak_rss_bytes"]>0
        assert rows[-1]["uninterrupted_state_sha256"]==r["last_state_sha256"] and rows[-1]["argmax"]==r["last_argmax"]
        runs.append(dict(sha=sha,policy=policy,k=k,v=v,actual_positions=cap,full_model_engine_context=cap==min(8192,d["model_context"]),cache_boundaries=b,
                         actual_allocated_kv_bytes=perpos[-1],reserved_kv_bytes=expected[0],all_boundary_state_plus_logits_bit_exact=True,last_argmax=r["last_argmax"]))
        return r
    for k,v in itertools.product(("f32","f16","bf16"),repeat=2):
        lattice(tiny,TINY,"original",k,v,tiny_shape)
    for cap,k,v in ((1,"f32","f32"),(17,"f32","f32"),(128,"f32","f32"),(128,"f16","f16"),(128,"bf16","bf16"),(128,"f16","bf16")):
        ids=([1,306,1724]*((cap+2)//3))[:cap]
        r=execute(tiny,TINY,"original",k,v,tiny_shape,cap,ids)
        if k==v=="f32":
            old=invoke("llama-run-ids",tiny,cap,1,"scalar",*ids)
            assert int(old.strip())==r["last_argmax"]
    with tempfile.TemporaryDirectory(prefix="altra-context-range-") as d:
        artifact=Path(d)/"linear.gguf"
        keys=["llama.context_length","llama.rope.scaling.type","llama.rope.scaling.factor","llama.rope.scaling.original_context_length"]
        for factor in (2,4):
            cap=128*factor
            body=rewrite(raw,[(keys[0],4,cap),(keys[1],8,"linear"),(keys[2],6,float(factor)),(keys[3],4,128)],drop=tuple(k for k in keys if k in md))
            artifact.write_bytes(body);sha=hashlib.sha256(body).hexdigest()
            _,tensors,_,_,newbase,_=parse(body)
            assert tensors==ts and body[newbase:]==raw[base:]
            dims=shape(artifact);policy=f"linear:{factor}"
            lattice(artifact,sha,policy,"f32","f32",dims)
            ids=([1,306,1724]*((cap+2)//3))[:cap]
            execute(artifact,sha,policy,"f32","f32",dims,cap,ids)
            artifact.unlink()
    qwen_full=False
    if qwen:
        qwen=Path(qwen).resolve(strict=True);assert digest_file(qwen)==QWEN
        d=shape(qwen);lattice(qwen,QWEN,"original","f32","f32",d)
        # Practical CPU witness: actual 33 graph tokens across two page
        # transitions; the remaining 8192-position graph is not claimed.
        execute(qwen,QWEN,"original","f32","f32",d,33,([9707,11,12]*11))
        invoke("llama-context-range","/nonexistent/",QWEN,"original","f16","bf16","lattice",ok=False)
        assert digest_file(qwen)==QWEN
    for args in (("/nonexistent/","0"*64,"original","f32","f32","lattice"),("/nonexistent/",TINY,"yarn","f32","f32","lattice"),("/nonexistent/",TINY,"original","q4","f32","lattice"),("/nonexistent/",TINY,"original","f32","f32","execute"),(tiny,TINY,"original","f32","f32","execute",32000)):
        invoke("llama-context-range",*args,ok=False)
    assert digest_file(tiny)==TINY
    return dict(schema=1,binary_sha256=digest_file(binary),geometry_lattice_rows=sum(x["total"] for x in lattice_rows),geometry_lattices=lattice_rows,
                actual_graph_positions=sum(x["actual_positions"] for x in runs),actual_cached_boundaries=sum(len(x["cache_boundaries"]) for x in runs),actual_graph_runs=runs,
                every_actual_position_payload_matches=True,all_cached_boundary_state_and_logits_bit_exact=True,changed_model_dtype_rope_refused=True,
                full_original_and_linear_Tiny_context_observed=True,full_Qwen_8192_graph_context_observed=qwen_full,Qwen_reduced_precision_not_admitted=True,
                broader_dtype_or_model_quality_claimed=False,physical_rss_measured=sys.platform.startswith("linux"),original_artifacts_unchanged=True)
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
