#!/usr/bin/env python3
"""Public registration cross-checked against genuine admitted role and generation receipts."""
import argparse,hashlib,json,mmap,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
TINY="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
DENSE="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
EXT="ggml-org/llama.cpp:b13368:143:PTQ1_0"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,tiny,qwen=None,dense=None):
    def call(*args,ok=True):
        r=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=180)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stderr[-600:])
        if not ok:assert not r.stdout
        return r
    doc=json.loads(call("operator-contract").stdout)
    assert doc["operator_contract_version"]==1 and doc["architecture_registry"]==json.loads(call("architecture-registry").stdout)
    assert not doc["runtime_admission"] and not doc["extension_loading"]
    assert doc==json.loads(call("operator-contract").stdout)
    assert {x["id"] for x in doc["backend_registration"] if x["status"]=="registered"}=={"cpu"}
    layouts={x["type_code"]:x for x in doc["formats"]};assert len(layouts)==32
    expected={0:(1,4),1:(1,2),2:(32,18),3:(32,20),6:(32,22),7:(32,24),8:(32,34),9:(32,36),10:(256,84),11:(256,110),12:(256,144),13:(256,176),14:(256,210),15:(256,292),16:(256,66),17:(256,74),18:(256,98),19:(256,50),20:(32,18),21:(256,110),22:(256,82),23:(256,136),29:(256,56),30:(1,2),34:(256,54),35:(256,66),39:(32,17),40:(64,36),41:(128,18),42:(64,18),43:(1,1),143:(128,28)}
    assert {k:(v["block_elements"],v["block_bytes"]) for k,v in layouts.items()}==expected
    assert all(x["layout_recognition_not_graph_admission"] for x in layouts.values())
    def key(x):return (x["graph"],x["backend"],x["mode"],x["operator"],x["type_code"],x["extension"])
    rows={key(x):x for x in doc["registrations"]};assert len(rows)==len(doc["registrations"])
    assert all(x["kernel_id"].startswith("cpu.") and x["kernel_id"].endswith(".v1") and x["runtime_validation_required"] for x in rows.values())
    assert not any(k[4] in (9,15) for k in rows)
    def check(g,m,op,c,e="-"):
        k=(g,"cpu",m,op,c,e);assert k in rows,k
        r=json.loads(call("operator-check",1,*k).stdout)
        assert key(r)==k and r["kernel_id"]==rows[k]["kernel_id"] and r["condition"]==rows[k]["condition"] and not r["runtime_admission"]
        return r["kernel_id"]
    for g,m,op,c,wanted in [
        ("tiny-reference","scalar","output",8,"cpu.matvec.q8-f32-reference.v1"),("tiny-reference","fast","output",8,"cpu.matvec.q8-f32-simd.v1"),("tiny-reference","q8a","output",8,"cpu.matvec.q8-activation-block.v1"),
        ("llama-decoder","scalar","ffn-down",12,"cpu.matvec.gguf-f32-reference.v1"),("llama-decoder","scalar","ffn-down",16,"cpu.matvec.packed-block-f32-reference.v1"),
        ("qwen2-decoder","q8zen4","qkv-bias",0,"cpu.bias.f32-add.v1"),("qwen3-decoder","q8zen4","head-qk-normalization",0,"cpu.rms.f32-product-f64-sum.v1"),
        ("lfm-dense","fused","feedforward-projection",8,"cpu.matvec.q8-f32-pair.v1"),("lfm-dense","compat","recurrent-projection",8,"cpu.matvec.q8-activation-lanes.v1"),
        ("lfm-moe-streamed","moe-compat","expert-projection",8,"cpu.matvec.streamed-q8-activation-lanes.v1"),("lfm-moe-streamed","moe-compat","expert-merge",0,"cpu.moe.selected-weighted-reduction-f32.v1"),
        ("llama-decoder","scalar","kv-storage",1,"cpu.kv.paged-f16-tiny-only.v1"),("llama-decoder","scalar","rope-linear",0,"cpu.rope.linear-2-or-4-f32.v1")]:
        assert check(g,m,op,c)==wanted
    assert check("llama-decoder","scalar","ffn-down",143,EXT)=="cpu.matvec.packed-block-f32-reference.v1"
    invalid=[
        (2,"tiny-reference","cpu","scalar","output",8,"-"),
        (1,"tiny-reference","opencl","scalar","output",8,"-"),
        (1,"unknown","cpu","scalar","output",8,"-"),
        (1,"tiny-reference","cpu","q8zen4","output",8,"-"),
        (1,"llama-decoder","cpu","scalar","ffn-down",143,"-"),
        (1,"llama-decoder","cpu","scalar","ffn-down",143,"other:143"),
        (1,"llama-decoder","cpu","scalar","output",143,EXT),
        (1,"llama-decoder","cpu","q8a","ffn-down",12,"-"),
        (1,"qwen2-decoder","cpu","q8zen4","ffn-down",12,"-"),
        (1,"qwen2-decoder","cpu","q8zen4","head-qk-normalization",0,"-"),
        (1,"qwen3-decoder","cpu","q8zen4","qkv-bias",0,"-"),
        (1,"lfm-dense","cpu","compat","expert-merge",0,"-"),
        (1,"llama-decoder","cpu","scalar","output",9,"-"),
        (1,"llama-decoder","cpu","scalar","output",15,"-"),
        (1,"llama-decoder","cpu","scalar","output",8,EXT),
        (1,"llama-decoder","cpu","scalar","normalization",8,"-"),
        (1,"qwen2-decoder","cpu","q8zen4","kv-storage",1,"-"),
        (1,"llama-decoder","cpu","fast","rope-linear",0,"-"),
    ]
    for args in invalid:call("operator-check",*args,ok=False)
    def storage_ops(name):
        if name=="token_embd.weight":return "embedding"
        if name=="output.weight":return "output"
        if name.endswith((".attn_q_norm.weight",".attn_k_norm.weight")):return "head-qk-normalization"
        if name.endswith("_norm.weight"):return "normalization"
        if name.endswith(".bias"):return "qkv-bias"
        if ".shortconv.conv.weight" in name:return "shortconv"
        if ".shortconv." in name:return "recurrent-projection"
        if ".attn_" in name:return "attention-projection"
        if name.endswith(".ffn_down.weight"):return "ffn-down"
        if ".ffn_" in name:return "feedforward-projection"
        raise AssertionError(name)
    results=[]
    def actual(path,expected_sha,graph,mode,prompt,role_audit=False,generic=False):
        assert sha(path)==expected_sha
        if generic:r=call("llama-run-ids",path,17,1,mode,prompt)
        else:r=call("generate","--model",path,"--sha256",expected_sha,"--mode",mode,"--context",17,"--max-tokens",1,"--ids",prompt)
        ids=list(map(int,r.stdout.split()));assert len(ids)==1
        receipt=json.loads(next(x[len("ALTRA precision-state "):] for x in r.stderr.decode().splitlines() if x.startswith("ALTRA precision-state ")))
        assert receipt["operator_contract_version"]==1 and receipt["graph"]==graph and receipt["effective_mode"]==mode and receipt["backend"]=="cpu"
        with path.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
            _,ts,_,_,_,_=parse(mm)
        cells=set()
        for name,(dims,c,offset) in ts.items():
            op=storage_ops(name);ext=EXT if c==143 else "-"
            assert (graph,"cpu",mode,op,c,ext) in rows,(graph,op,c,name)
            cells.add((op,c,ext))
        for op,c,ext in cells:check(graph,mode,op,c,ext)
        assert receipt["weight_storage"]["tensor_count"]==len(ts)
        if role_audit:
            audit=json.loads(call("llama-role-audit",path,expected_sha,16).stdout)
            assert audit["all_required_roles_validated"] and audit["tensor_count"]==len(ts)
            for row in audit["tensors"]:
                name=row["name"];_,code,_=ts[name]
                assert row["type_code"]==code and (row["block_elements"],row["block_bytes"])==expected[code]
        assert sha(path)==expected_sha
        results.append({"graph":graph,"mode":mode,"actual_tensor_count":len(ts),"registered_tensor_combinations":len(cells),"actual_native_ids":ids,"actual_role_audit":role_audit})
    actual(tiny,TINY,"tiny-reference","scalar",1)
    actual(tiny,TINY,"tiny-reference","q8a",1)
    with tempfile.TemporaryDirectory(prefix="altra-operator-contract-") as tmp:
        derived=Path(tmp)/"mixed.gguf";call("requantize-gguf",tiny,derived,TINY,2,"allow-lossy","all-linear")
        actual(derived,sha(derived),"llama-decoder","scalar",1,role_audit=True,generic=True)
    if qwen:actual(qwen,QWEN,"qwen2-decoder","q8zen4",9707,role_audit=True,generic=True)
    if dense:actual(dense,DENSE,"lfm-dense","compat",124894)
    return {"schema":1,"binary_sha256":sha(binary),"registration_count":len(rows),"formats":len(layouts),"actual_native_receipts":results,"refusals":len(invalid),"runtime_admission_claim":False,"physical_gpu_claim":False,"dynamic_plugin_claim":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);p.add_argument("--qwen",type=Path);p.add_argument("--dense",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args();r=verify(a.altra.resolve(),a.tiny.resolve(),a.qwen.resolve() if a.qwen else None,a.dense.resolve() if a.dense else None);a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r,indent=2))
