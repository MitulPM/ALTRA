#!/usr/bin/env python3
"""Independent IEEE codec oracle plus actual native per-token typed graph quality/cache gates."""
import hashlib,itertools,json,math,random,struct,subprocess,sys
from pathlib import Path
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
def fbits(x):return struct.unpack("<I",struct.pack("<f",x))[0]
def fvalue(x):return struct.unpack("<f",struct.pack("<I",x))[0]
def oracle(bits,dtype):
    x=fvalue(bits)
    if dtype=="f16":
        packed=struct.pack("<e",x)
        return struct.unpack("<H",packed)[0],fbits(struct.unpack("<e",packed)[0])
    high,low=bits>>16,bits&0xffff
    # Independent integer round to nearest ties-to-even.
    quotient=high + (low>0x8000 or (low==0x8000 and high%2==1))
    return quotient,quotient<<16

def verify(binary,tiny,qwen=None):
    binary,tiny=map(lambda p:Path(p).resolve(strict=True),(binary,tiny))
    def call(*args,ok=True,timeout=180):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=timeout)
        assert (p.returncode==0)==ok,(args[:4],p.returncode,p.stdout[:500],p.stderr[:1500])
        return json.loads(p.stdout) if ok else None
    rng=random.Random(7231)
    data=[0.,-0.,1.,-2.,0.33333334,65504.,-65504.,2**-25,-2**-25,2**-24,3*2**-25,2**-14,1+2**-11,1+3*2**-11,1+2**-8,1+3*2**-8]
    data += [rng.uniform(-100,100) for _ in range(96)]
    inputs=[fbits(x) for x in data]
    codec={}
    for dtype in ("f16","bf16"):
        r=call("kv-precision-codec",dtype,*inputs)
        for bits,row in zip(inputs,r["rows"],strict=True):
            expected,decoded=oracle(bits,dtype)
            assert row=={"input_f32_bits":bits,"encoded_u16":expected,"decoded_f32_bits":decoded},(dtype,bits,row,expected,decoded)
        call("kv-precision-codec",dtype,0x7f800000,ok=False)
        call("kv-precision-codec",dtype,0x7fc00000,ok=False)
        codec[dtype]=len(inputs)
    call("kv-precision-codec","f16",fbits(65536),ok=False)
    call("kv-precision-codec","bf16",0x7f7fffff,ok=False)
    rows=[]
    def run(model,sha,context,ids,steps,kt,vt,shape,tag):
        args=(model,sha,context,steps,kt,vt,*ids)
        c=call("llama-kv-compare",*args)
        g=call("llama-kv-run-ids",*args)
        # Independent bytes from architecture metadata and 16-token page shape.
        width=shape["kv_heads"]*shape["head_dim"]
        perpage=shape["layers"]*width*16*(4 if kt=="f32" else 2)+(shape["layers"]*width*16*(4 if vt=="f32" else 2))
        expected_reserved=((context+15)//16)*perpage
        for r in (c,g):
            assert r["model_sha256"]==sha and r["k_precision"]==kt and r["v_precision"]==vt
            assert r["reserved_kv_payload_bytes"]==expected_reserved
            assert r["allocated_kv_payload_bytes"]==((r["committed_positions"]+15)//16)*perpage
            assert r["pages"]==(r["committed_positions"]+15)//16
            assert r["f32_reference_reserved_bytes"]==((context+15)//16)*shape["layers"]*width*16*8
            assert r["causal_attention"] and not r["recurrence_supported"]
        if tag=="tiny-full-context":assert c["committed_positions"]==g["committed_positions"]==128
        assert c["changed_dtype_refused"]
        if len(c["baseline_decode_ids"])>1:
            assert c["cached_continuation_exact_logits"] is True and c["changed_model_identity_refused"] is True
        p=[r for r in c["per_token"] if r["phase"]=="prefill"]
        d=[r for r in c["per_token"] if r["phase"]=="decode"]
        assert len(p)==len(ids) and len(d)==len(c["baseline_decode_ids"])
        assert all(math.isfinite(r["max_abs_logit_error"]) and r["max_abs_logit_error"]>=0 for r in p+d)
        pm=all(r["same_argmax"] for r in p);dm=all(r["same_argmax"] for r in d)
        assert c["prefill_argmax_gate_passed"]==pm and c["decode_argmax_gate_passed"]==dm and c["all_argmax_gate_passed"]==(pm and dm)
        assert all(r["same_argmax"]==(r["f32_argmax"]==r["typed_argmax"]) for r in p+d)
        assert c["baseline_decode_ids"]==[r["f32_argmax"] for r in d]
        assert c["typed_teacher_forced_argmax_ids"]==[r["typed_argmax"] for r in d]
        free=g["token_ids"]==c["baseline_decode_ids"]
        if dm:assert free,"free-running typed differed despite all decode decisions matching"
        if kt==vt=="f32":
            assert pm and dm and free and all(r["max_abs_logit_error"]==0 for r in p+d)
        rows.append({"scenario":tag,"model_sha256":sha,"k":kt,"v":vt,"context":context,"prompt_tokens":len(ids),"decode_tokens":len(d),"prefill_argmax_exact":pm,"decode_argmax_exact":dm,"free_running_ids_exact":free,
            "max_abs_logit_error":max(r["max_abs_logit_error"] for r in p+d),"divergences":[r for r in p+d if not r["same_argmax"]],
            "typed_allocated_kv_bytes":c["allocated_kv_payload_bytes"],"f32_allocated_kv_bytes":c["f32_reference_allocated_bytes"],"typed_reserved_kv_bytes":expected_reserved,
            "actual_output_ids":g["token_ids"],"cache_continuation_exact":c["cached_continuation_exact_logits"],"dtype_change_refused":c["changed_dtype_refused"],"model_change_refused":c["changed_model_identity_refused"]})
    shape=call("llama-model-probe",tiny,128)
    # Ordinary default F32 command and explicit typed-F32 graph must preserve
    # the independently frozen tiny reference output.
    old=subprocess.run([str(binary),"llama-run-ids",str(tiny),"128","3","scalar","1"],capture_output=True,text=True,timeout=180)
    assert old.returncode==0 and [int(x) for x in old.stdout.split()]==[9038,2501,263],(old.stdout,old.stderr[:1000])
    baseline=call("llama-kv-run-ids",tiny,TINY,128,3,"f32","f32",1)
    assert baseline["token_ids"]==[9038,2501,263]
    # Cross actual page boundary, all independently selected type combinations.
    for k,v in itertools.product(("f32","f16","bf16"),repeat=2):
        run(tiny,TINY,33,[1,306,1724]*5+[306,1724],3,k,v,shape,"tiny-cross-page")
    # Full supported Tiny context (last actual committed position 128).
    for k,v in (("f16","f16"),("bf16","bf16"),("f16","bf16")):
        run(tiny,TINY,128,[1,306,1724]*42+[306,1724],1,k,v,shape,"tiny-full-context")
    run(tiny,TINY,1,[1],1,"f16","bf16",shape,"tiny-one-position")
    if qwen:
        qwen=Path(qwen).resolve(strict=True)
        qshape=call("llama-model-probe",qwen,17)
        run(qwen,QWEN,17,[9707],3,"f16","bf16",qshape,"qwen-bounded-mixed")
    call("llama-kv-run-ids",tiny,"0"*64,16,3,"f16","bf16",1,ok=False)
    call("llama-kv-run-ids",tiny,TINY,16,3,"q4","bf16",1,ok=False)
    failures=[r for r in rows if not (r["prefill_argmax_exact"] and r["decode_argmax_exact"] and r["free_running_ids_exact"])]
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"codec_oracle_rows":codec,"actual_native_graph_scenarios":rows,"quality_gate_exact_all_cases":not failures,"quality_gate_failed_cases":len(failures),"divergences_preserved":True,"ordinary_default_f32_frozen_tiny_output_exact":True,"actual_compressed_paged_storage":True,"independent_kv_payload_arithmetic":True,"physical_rss_or_gpu_claimed":False,"recurrence_or_general_masks_claimed":False}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))
