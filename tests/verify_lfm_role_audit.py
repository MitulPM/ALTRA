#!/usr/bin/env python3
"""Actual official LFM role geometry + independently decoded bounded rows."""
import ctypes,hashlib,json,math,struct,subprocess,sys,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
from verify_whole_model_quantization import decoder,FORMATS
SHA="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
def h(b):return hashlib.sha256(b).hexdigest()
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def expected_roles():
    rows={"token_embd.weight":("tied-embedding-output",(2048,128000),8),"token_embd_norm.weight":("output-normalization",(2048,),0)}
    for l in range(30):
        prefix=f"blk.{l}."
        def add(name,role,dims,code):rows[prefix+name]=(role,dims,code)
        for name in ("attn_norm.weight","ffn_norm.weight"):add(name,"layer-normalization",(2048,),0)
        for name in ("ffn_gate.weight","ffn_up.weight"):add(name,"feedforward-projection",(2048,10752),8)
        add("ffn_down.weight","feedforward-projection",(10752,2048),8)
        if l in (2,5,9,13,17,21,24,27):
            for name in ("attn_q_norm.weight","attn_k_norm.weight"):add(name,"attention-head-normalization",(64,),0)
            for name,cols in (("attn_q.weight",2048),("attn_k.weight",512),("attn_v.weight",512),("attn_output.weight",2048)):add(name,"attention-projection",(2048,cols),8)
        else:
            add("shortconv.conv.weight","recurrent-convolution-taps",(3,2048),0)
            add("shortconv.in_proj.weight","recurrent-input-projection",(2048,6144),8)
            add("shortconv.out_proj.weight","recurrent-output-projection",(2048,2048),8)
    return rows
def verify(binary,model,libpath):
    assert digest(model)==SHA
    with model.open("rb") as f:raw=f.read(16*1024*1024)
    md,ts,_,_,base,_=parse(raw);header=raw[:base]
    expected=expected_roles();assert set(ts)==set(expected) and len(ts)==266
    def call(*a,ok=True):
        r=subprocess.run([str(binary),*map(str,a)],capture_output=True,timeout=180)
        assert (r.returncode==0)==ok,(a[:3],r.returncode,r.stdout[:300],r.stderr[-800:])
        if not ok:assert not r.stdout
        return r.stdout
    d=json.loads(call("lfm-role-audit",model,SHA))
    assert d["model_sha256"]==SHA and d["tensor_count"]==266 and d["all_required_roles_validated"]
    assert d["tied_embedding_output"] and d["attention_layers"]==8 and d["recurrent_layers"]==22
    assert not d["physical_backend_equivalence"] and not d["inference_run"]
    lib=ctypes.CDLL(str(libpath));count=0;roles={}
    with model.open("rb") as f:
        for t in d["tensor_rows"]:
            name=t["name"];dims,code,rel=ts[name];role,e_dims,e_code=expected[name]
            assert dims==e_dims and code==e_code and t["role"]==role
            el,size,_=FORMATS[code];cols=dims[0];rows=math.prod(dims)//cols;stride=cols//el*size
            assert t["type_code"]==code and t["raw_rank"]==len(dims) and t["logical_cols"]==cols and t["logical_rows"]==rows
            assert t["block_elements"]==el and t["block_bytes"]==size and t["packed_row_bytes"]==stride and t["tensor_payload_bytes"]==stride*rows
            assert [x["row"] for x in t["rows"]]==([0] if rows==1 else [0,rows-1])
            roles[role]=roles.get(role,0)+1
            for rec in t["rows"]:
                f.seek(base+rel+rec["row"]*stride);packed=f.read(stride);assert len(packed)==stride
                value=decoder(lib,code,(cols,),packed).astype("<f4",copy=False);value[value==0]=0
                checksum=h(value.tobytes())
                assert rec["packed_sha256"]==h(packed) and rec["decoded_f32_sha256"]==rec["alternate_cpu_decoder_sha256"]==checksum and rec["scale_payload_roundtrip_exact"]
                count+=1
    assert len({t["name"] for t in d["tensor_rows"]})==266
    # Structurally valid sparse header-only negatives; they are NOT actual
    # complete weight artifacts. Role/shape guard rejects before mapping.
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)/"mutated.gguf"
        mutations=[]
        a=b"blk.0.shortconv.conv.weight";b=b"blk.0.shortconv.faux.weight";assert len(a)==len(b)
        mutations.append(header.replace(a,b,1))
        a=b"blk.2.attn_q_norm.weight";b=b"blk.2.attn_x_norm.weight";assert len(a)==len(b)
        mutations.append(header.replace(a,b,1))
        name=b"blk.0.shortconv.conv.weight";pos=header.index(name)+len(name)
        assert struct.unpack_from("<IQQ",header,pos)==(2,3,2048)
        changed=bytearray(header);struct.pack_into("<QQ",changed,pos+4,2048,3);mutations.append(bytes(changed))
        kvkey="lfm2.attention.head_count_kv"
        kvcode,kvraw,kvstart,kvend=md[kvkey]
        assert kvcode==9 and struct.unpack_from("<IQ",kvraw)==(5,30)
        kvs=list(struct.unpack_from("<30i",kvraw,12))
        assert [i for i,n in enumerate(kvs) if n==8]==[2,5,9,13,17,21,24,27] and all(n in (0,8) for n in kvs)
        # Preserve total attention count but move the actual cache role,
        # and independently test an unsupported KV width and negative value.
        for changes in ({0:8,2:0},{2:4},{2:-1}):
            data=bytearray(header);at=kvend-len(kvraw)+12
            for layer,value in changes.items():struct.pack_into("<i",data,at+4*layer,value)
            mutations.append(bytes(data))
        for data in mutations:
            assert data!=header
            with target.open("wb") as f:f.write(data);f.truncate(model.stat().st_size)
            call("inspect-gguf",target)
            # A header-only classifier is independent of the official digest;
            # prove the semantic recipe, not just a sparse-file hash mismatch.
            check=subprocess.run([str(binary),"architecture-check",str(target),"128"],capture_output=True,timeout=30)
            assert check.returncode==2 and not json.loads(check.stdout)["additional_header_preflight_passed"]
            call("lfm-role-audit",target,SHA,ok=False)
        target.unlink()
    call("lfm-role-audit",model,"0"*64,ok=False)
    assert digest(model)==SHA
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=SHA,reference_library_sha256=digest(libpath),actual_tensors=266,roles=roles,actual_independent_packed_decoded_rows=count,dual_native_cpu_decoders_exact=True,scale_payload_repack_exact=True,structural_sparse_negative_controls=len(mutations),wrong_pin_refused=True,original_model_unchanged=True,physical_gpu_moe_projector_claimed=False)
if __name__=="__main__":print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
