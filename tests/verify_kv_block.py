#!/usr/bin/env python3
"""Actual Tiny Q8/Q4 KV payload, independent numeric oracle and parity gates."""
import hashlib,json,math,random,struct,subprocess,sys
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
Q8="kv-q8-block32";Q4="kv-q4-block32"
def f32(x):return struct.unpack("<f",struct.pack("<f",x))[0]
def bits(x):return struct.unpack("<I",struct.pack("<f",x))[0]
def encode(x,kind):
    limit=127 if kind==Q8 else 7
    packed=[];scales=[];decoded=[]
    for i in range(0,len(x),32):
        row=x[i:i+32];high=max(map(abs,row));d=f32(high/limit) if high else 1.
        scales.append(bits(d))
        codes=[]
        for v in row:
            q=f32(v/d);q=math.floor(q+.5) if q>=0 else math.ceil(q-.5);q=max(-limit,min(limit,q))
            codes.append(q+limit);decoded.append(bits(f32(q*d)))
        packed.extend(codes if kind==Q8 else [codes[i]|codes[i+1]<<4 for i in range(0,32,2)])
    return bytes(packed).hex(),scales,decoded
def plane(p,n):return n*4 if p=="f32" else n*2 if p in ("f16","bf16") else n+n//32*4 if p==Q8 else n//2+n//32*4
def reserve(c,k,v):
    n=((c+15)//16)*6*288*16
    return plane(k,n)+plane(v,n)
def verify(binary,model):
    binary,model=map(lambda x:Path(x).resolve(strict=True),(binary,model))
    assert hashlib.sha256(model.read_bytes()).hexdigest()==SHA
    def invoke(*a,ok=True):
        r=subprocess.run([str(binary),*map(str,a)],capture_output=True,timeout=240)
        assert (r.returncode==0)==ok,(a[:7],r.returncode,r.stdout[:300],r.stderr[-600:])
        if not ok:assert not r.stdout;return
        return json.loads(r.stdout)
    rng=random.Random(836)
    x=[0.]*32+[f32(rng.uniform(-4,7)) for _ in range(64)]+[f32(i/15) for i in range(-16,16)]
    codec=[]
    for kind in (Q8,Q4):
        r=invoke("kv-block-codec",kind,*map(bits,x))
        p,s,d=encode(x,kind)
        assert r["packed_hex"]==p and r["scale_f32_bits"]==s and r["decoded_f32_bits"]==d
        invoke("kv-block-codec",kind,0x7f800000,*([0]*31),ok=False)
        codec.append(dict(precision=kind,values=len(x),packed_bytes=len(bytes.fromhex(p)),scale_bytes=len(s)*4))
    runs=[]
    for k,v in ((Q8,Q8),(Q4,Q4),(Q8,Q4),(Q4,Q8),(Q8,"f32"),("f32",Q4)):
        prompt=[1,306,1724]*5+[306,1724]
        args=(model,SHA,33,3,k,v,*prompt)
        comp=invoke("llama-kv-block-compare",*args);gen=invoke("llama-kv-block-run",*args)
        for d in (comp,gen):
            assert d["reserved_kv_payload_bytes"]==reserve(33,k,v)
            assert d["allocated_kv_payload_bytes"]==reserve(d["committed_positions"],k,v)
        assert comp["changed_dtype_refused"] and comp["changed_model_identity_refused"] and comp["cached_continuation_exact_logits"]
        diverged=[z for z in comp["per_token"] if not z["same_argmax"]]
        exact=not diverged and gen["token_ids"]==comp["baseline_decode_ids"]
        runs.append(dict(k=k,v=v,exact_argmax_and_free_generation=exact,divergences=diverged,max_abs_logit_error=max(z["max_abs_logit_error"] for z in comp["per_token"]),actual_output=gen["token_ids"],baseline_output=comp["baseline_decode_ids"],actual_payload=comp["allocated_kv_payload_bytes"],f32_payload=comp["f32_reference_allocated_bytes"],copied_state_logits_exact=True))
    # Actual full original model context and actual native cache continuation
    # bit-equality, independent geometry at every position. Lossy quality
    # parity is separately measured above; no universal quality assertion.
    ranges=[]
    prompt=([1,306,1724]*43)[:128]
    for k,v in ((Q8,Q8),(Q4,Q4),(Q8,Q4)):
        r=invoke("llama-kv-block-range",model,SHA,128,1,k,v,*prompt)
        assert r["reserved_kv_payload_bytes"]==reserve(128,k,v)
        assert r["actual_page_payload_bytes_by_position"]==[reserve(c,k,v) for c in range(1,129)]
        assert r["committed_positions"]==128 and r["changed_model_refused"] and r["changed_K_and_V_dtype_refused"] and r["changed_rope_refused"] and r["over_capacity_refused_without_mutation"]
        for row in r["cache_boundary_checks"]:
            assert row["cached_state_sha256"]==row["uninterrupted_state_sha256"]
            assert row["cached_logits_sha256"]==row["uninterrupted_logits_sha256"]
            assert row["cached_raw_payload_sha256"]==row["uninterrupted_raw_payload_sha256"] and row["wrong_model_dtype_rope_refused_without_mutation"]
        ranges.append(dict(k=k,v=v,actual_graph_positions=128,actual_page_payload_bytes=reserve(128,k,v),f32_payload_bytes=reserve(128,"f32","f32"),actual_cache_boundary_count=r["cache_boundary_count"],cache_state_logits_exact=True,raw_payload_exact=r["raw_cache_payload_exact"],observed_process_memory=r["observed_process_memory"],physical_rss_measured=r["physical_rss_measured"]))
    # Existing ordinary and typed CLI cannot silently select this explicitly
    # experimental precision profile or an unqualified Qwen model.
    invoke("llama-kv-run-ids",model,SHA,16,1,Q8,Q4,1,ok=False)
    invoke("llama-kv-block-run","/no-model", "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e",16,1,Q8,Q4,1,ok=False)
    invoke("llama-kv-block-run",model,SHA,16,1,"f32","f32",1,ok=False)
    return dict(schema=1,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),model_sha256=SHA,independent_codecs=codec,actual_quality_runs=runs,actual_full_context_runs=ranges,quality_exact_runs=sum(x["exact_argmax_and_free_generation"] for x in runs),quality_failed_runs=sum(not x["exact_argmax_and_free_generation"] for x in runs),broader_quality_claimed=False,physical_rss_measured=all(x["physical_rss_measured"] for x in ranges))
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
