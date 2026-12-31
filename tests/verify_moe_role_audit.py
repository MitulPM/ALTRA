#!/usr/bin/env python3
"""Independent official MoE role/plane/row CPU oracle; no model copies."""
import argparse,hashlib,json,math,struct,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20"
SIZE=8868428480
def h(x):return hashlib.sha256(x).hexdigest()
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def roles():
    out={"token_embd.weight":("tied-embedding-output",(2048,65536),8),"token_embd_norm.weight":("output-normalization",(2048,),0)}
    for i in range(24):
        def add(name,role,dims,code):out[f"blk.{i}.{name}"]=(role,dims,code)
        for name in ("attn_norm.weight","ffn_norm.weight"):add(name,"layer-normalization",(2048,),0)
        if i in (2,6,10,14,18,21):
            for name in ("attn_q_norm.weight","attn_k_norm.weight"):add(name,"attention-head-normalization",(64,),0)
            for name,rows in (("attn_q.weight",2048),("attn_k.weight",512),("attn_v.weight",512),("attn_output.weight",2048)):add(name,"attention-projection",(2048,rows),8)
        else:
            add("shortconv.conv.weight","recurrent-convolution-taps",(3,2048),0)
            add("shortconv.in_proj.weight","recurrent-input-projection",(2048,6144),8)
            add("shortconv.out_proj.weight","recurrent-output-projection",(2048,2048),8)
        if i<2:
            for name in ("ffn_gate.weight","ffn_up.weight"):add(name,"dense-leading-feedforward-projection",(2048,7168),8)
            add("ffn_down.weight","dense-leading-feedforward-projection",(7168,2048),8)
        else:
            add("ffn_gate_inp.weight","expert-router-matrix",(2048,32),0)
            add("exp_probs_b.bias","expert-routing-score-bias",(32,),0)
            add("ffn_gate_exps.weight","expert-gate-projection",(2048,1792,32),8)
            add("ffn_down_exps.weight","expert-down-projection",(1792,2048,32),8)
            add("ffn_up_exps.weight","expert-up-projection",(2048,1792,32),8)
    assert len(out)==256
    return out
def decode(code,raw,cols):
    if code==0:
        a=struct.unpack(f"<{cols}f",raw)
    else:
        assert code==8 and len(raw)==cols//32*34
        a=[]
        for at in range(0,len(raw),34):
            scale=struct.unpack_from("<e",raw,at)[0]
            a.extend(scale*q for q in struct.unpack_from("<32b",raw,at+2))
    assert all(math.isfinite(x) for x in a)
    return struct.pack(f"<{cols}f",*(x if x else 0. for x in a))
def verify(binary,model,*,refusals_only=False):
    def cli(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=240)
        assert r.returncode==(0 if ok else 2),(args[:2],r.returncode,r.stderr[-1000:],r.stdout[:200])
        if not ok:assert not r.stdout
        return r.stdout
    with tempfile.TemporaryDirectory() as d:
        missing=Path(d)/"missing.gguf"
        cli("moe-role-audit",missing,"0"*64,ok=False)
        cli("moe-role-audit",missing,SHA,ok=False)
    if refusals_only:return dict(schema=1,binary_sha256=digest(binary),full_model_verified=False,refusals=2)
    assert model.stat().st_size==SIZE and digest(model)==SHA
    before=model.stat()
    with model.open("rb") as f:raw=f.read(16*1024*1024)
    _,ts,_,_,base,_=parse(raw);expected=roles();assert set(ts)==set(expected)
    obs=json.loads(cli("moe-role-audit",model,SHA))
    assert obs["model_sha256"]==SHA and obs["tensor_count"]==256 and obs["all_required_roles_validated"] and obs["source_unchanged"]
    assert obs["tied_embedding_output"] and obs["routed_layers"]==22 and obs["dense_leading_layers"]==2 and obs["attention_layers"]==6 and obs["recurrent_layers"]==18 and obs["experts_per_layer"]==32
    assert not obs["physical_backend_equivalence"] and not obs["inference_run"] and not obs["projector_claimed"]
    assert len(obs["tensor_rows"])==256
    count=planes=0; role_counts={};seen=set();evidence=hashlib.sha256()
    with model.open("rb") as f:
        for t in obs["tensor_rows"]:
            name=t["name"];assert name not in seen;seen.add(name)
            dims,code,rel=ts[name];role,edims,ecode=expected[name];assert dims==edims and code==ecode and t["role"]==role
            cols=dims[0];rows=dims[1] if len(dims)>=2 else 1;experts=dims[2] if len(dims)==3 else 1
            el,block=(1,4) if code==0 else (32,34);stride=cols//el*block;plane=stride*rows
            assert (t["type_code"],t["raw_rank"],t["logical_cols"],t["rows_per_expert"],t["expert_count"],t["block_elements"],t["block_bytes"],t["packed_row_bytes"],t["tensor_payload_bytes"])==(code,len(dims),cols,rows,experts,el,block,stride,plane*experts)
            assert [(r["expert"],r["row"]) for r in t["rows"]]==[(e,j) for e in range(experts) for j in ([0] if rows==1 else [0,rows-1])]
            role_counts[role]=role_counts.get(role,0)+1
            if experts>1:planes+=experts
            for r in t["rows"]:
                offset=base+rel+r["expert"]*plane
                assert r["selected_plane_offset"]==offset and r["plane_bytes"]==plane
                f.seek(offset+r["row"]*stride);packed=f.read(stride);assert len(packed)==stride
                checksum=h(decode(code,packed,cols))
                assert r["packed_sha256"]==h(packed) and r["dual_native_decoded_f32_sha256"]==checksum and r["scale_payload_roundtrip_exact"]
                evidence.update(bytes.fromhex(checksum));count+=1
    assert seen==set(expected) and planes==22*3*32==obs["actual_expert_plane_spans_validated"] and count==obs["actual_rows_decoded"]
    # Sparse structural negatives only; never accepted as complete model.
    with tempfile.TemporaryDirectory() as d:
        bad=Path(d)/"mutated.gguf";header=raw[:base]
        name=b"blk.2.ffn_gate_exps.weight";pos=header.index(name)+len(name)
        assert struct.unpack_from("<IQQQ",header,pos)==(3,2048,1792,32)
        axis=bytearray(header);struct.pack_into("<QQ",axis,pos+12,896,64)
        old=b"blk.2.exp_probs_b.bias";new=b"blk.2.exp_probs_x.bias";assert len(old)==len(new)
        for changed in (bytes(axis),header.replace(old,new,1)):
            assert changed!=header
            with bad.open("wb") as f:f.write(changed);f.truncate(SIZE)
            cli("inspect-gguf",bad)
            cli("moe-role-audit",bad,SHA,ok=False)
    assert (model.stat().st_ino,model.stat().st_size,model.stat().st_mtime_ns,model.stat().st_ctime_ns)==(before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns) and digest(model)==SHA
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=SHA,full_model_verified=True,actual_tensors=len(seen),role_counts=role_counts,actual_expert_plane_spans=planes,independent_decoded_row_checks=count,ordered_decoded_digest=evidence.hexdigest(),source_unchanged=True,structural_sparse_negative_controls=2,wrong_or_missing_pin_refusals=2,physical_backend_or_projector_claimed=False)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--model",type=Path);p.add_argument("--output",type=Path,required=True);p.add_argument("--refusals-only",action="store_true");a=p.parse_args();r=verify(a.binary.resolve(),a.model.resolve() if a.model else None,refusals_only=a.refusals_only);a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r,sort_keys=True))
