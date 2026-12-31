#!/usr/bin/env python3
"""Exact publisher HF source conversion, independent full payload and raw CPU comparator.

No model data is copied into receipts. Native and comparator execution are sequential.
The source-backed tied BF16 path is explicitly experimental until this gate passes.
"""
import argparse,hashlib,json,math,mmap,os,secrets,socket,struct,subprocess,tempfile,time,urllib.request
from pathlib import Path
from verify_gguf_defensive_admission import parse,enc
from verify_dense_reference_score import identity, FLAGS, BASE

REV="7ae557604adf67be50417f59c2c2f167def9a775"
PINS={
 "config.json":(659,"18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45"),
 "tokenizer.json":(7031645,"c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539"),
 "tokenizer_config.json":(7305,"5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583"),
 "model.safetensors":(988097824,"fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe"),
}
ROLES={"model.embed_tokens.weight":("token_embd.weight",(151936,896)),
       "model.norm.weight":("output_norm.weight",(896,))}
for i in range(24):
 for source,target,shape in [
  ("input_layernorm.weight","attn_norm.weight",(896,)),("post_attention_layernorm.weight","ffn_norm.weight",(896,)),
  ("self_attn.q_proj.weight","attn_q.weight",(896,896)),("self_attn.k_proj.weight","attn_k.weight",(128,896)),("self_attn.v_proj.weight","attn_v.weight",(128,896)),
  ("self_attn.q_proj.bias","attn_q.bias",(896,)),("self_attn.k_proj.bias","attn_k.bias",(128,)),("self_attn.v_proj.bias","attn_v.bias",(128,)),
  ("self_attn.o_proj.weight","attn_output.weight",(896,896)),("mlp.gate_proj.weight","ffn_gate.weight",(4864,896)),("mlp.up_proj.weight","ffn_up.weight",(4864,896)),("mlp.down_proj.weight","ffn_down.weight",(896,4864))]:
  ROLES[f"model.layers.{i}.{source}"]=(f"blk.{i}.{target}",shape)
def sha(path):
 with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def source_identity(bundle):
 got={p.name:(p.stat().st_size,sha(p)) for p in bundle.iterdir()}
 assert got==PINS,(got,PINS)
 return got
def check_payload(bundle,derived):
 cfg=json.loads((bundle/"config.json").read_bytes());assert cfg["tie_word_embeddings"] and cfg["torch_dtype"]=="bfloat16" and not cfg["use_sliding_window"]
 tok=json.loads((bundle/"tokenizer.json").read_bytes())
 tc=json.loads((bundle/"tokenizer_config.json").read_bytes())
 with (bundle/"model.safetensors").open("rb") as f,derived.open("rb") as g,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as raw,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ) as out:
  srcbase=8+struct.unpack_from("<Q",raw)[0];header=json.loads(raw[8:srcbase]);header.pop("__metadata__",None)
  assert set(header)==set(ROLES),sorted(set(header)^set(ROLES))
  md,ts,_,_,base,_=parse(out)
  assert set(ts)=={v[0] for v in ROLES.values()} and len(md)==30
  count=0;expanded=0;copy=0;layout=[]
  for name,(dest,shape) in ROLES.items():
   t=header[name];u,v=t["data_offsets"];dims,code,offset=ts[dest]
   assert t["dtype"]=="BF16" and tuple(t["shape"])==shape and v-u==2*math.prod(shape)
   layout.append((u,v))
   assert tuple(reversed(shape))==dims and code==(0 if len(shape)==1 else 30)
   start=base+offset
   for i in range(u,v,1024*1024):
    chunk=raw[srcbase+i:srcbase+min(v,i+1024*1024)]
    if code==0:
     # Independent BF16 word shift, byte-for-byte F32 exact expansion.
     ref=bytearray(2*len(chunk));ref[2::4]=chunk[::2];ref[3::4]=chunk[1::2]
     addr=start+2*(i-u);assert out[addr:addr+len(ref)]==ref,(name,i)
    else:
     addr=start+i-u;assert out[addr:addr+len(chunk)]==chunk,(name,i)
   count+=v-u
   if code==0:expanded+=1
   else:copy+=1
  layout.sort();assert layout[0][0]==0 and all(a[1]==b[0] for a,b in zip(layout,layout[1:])) and srcbase+layout[-1][1]==len(raw)
  assert count==len(raw)-srcbase and (copy,expanded)==(169,121)
  # Every exact token/merge/type wire value independently reconstructed from HF JSON.
  pieces=[None]*cfg["vocab_size"]
  for s,i in tok["model"]["vocab"].items():pieces[i]=s
  for t in tok["added_tokens"]:pieces[t["id"]]=t["content"]
  for i in range(151665,len(pieces)):pieces[i]=f"[PAD{i}]"
  assert all(x is not None for x in pieces)
  types=[1 if i<151643 else 5 if i>=151665 else 4 if i in (151657,151658) else 3 for i in range(len(pieces))]
  vals={"tokenizer.ggml.tokens":(9,(8,pieces)),"tokenizer.ggml.merges":(9,(8,tok["model"]["merges"])),
        "tokenizer.ggml.token_type":(9,(5,types)),"tokenizer.chat_template":(8,tc["chat_template"]),
        "general.architecture":(8,"qwen2"),"qwen2.block_count":(4,cfg["num_hidden_layers"]),
        "qwen2.embedding_length":(4,cfg["hidden_size"]),"qwen2.feed_forward_length":(4,cfg["intermediate_size"]),
        "qwen2.attention.head_count":(4,cfg["num_attention_heads"]),"qwen2.attention.head_count_kv":(4,cfg["num_key_value_heads"]),
        "qwen2.context_length":(4,cfg["max_position_embeddings"]),"qwen2.rope.freq_base":(6,cfg["rope_theta"]),
        "qwen2.attention.layer_norm_rms_epsilon":(6,cfg["rms_norm_eps"]),"tokenizer.ggml.bos_token_id":(4,cfg["bos_token_id"]),
        "tokenizer.ggml.eos_token_id":(4,cfg["eos_token_id"]),"tokenizer.ggml.padding_token_id":(4,151643),
        "tokenizer.ggml.add_bos_token":(7,False)}
  for k,(typ,value) in vals.items():assert md[k][:2]==(typ,enc(typ,value)),k
  return {"source_payload_bytes_exact":count,"matrix_copy_roles":copy,"lossless_fp32_vector_roles":expanded,
          "metadata_exact_fields":len(vals),"tied_output":True,"hf_normalization_equivalence":False}
def main():
 p=argparse.ArgumentParser();p.add_argument("--bin",type=Path,required=True);p.add_argument("--bundle",type=Path,required=True);p.add_argument("--server",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 a.bin=a.bin.resolve();a.bundle=a.bundle.resolve();r={"binary_sha256":sha(a.bin),"publisher_revision":REV,"sources":source_identity(a.bundle),"comparison":identity(a.server),"scope":"pinned exact BF16 HF source, CPU scalar raw IDs only","cases":[],"qualified":False}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 def call(*args,ok=True,timeout=480):
  q=subprocess.run([a.bin,*map(str,args)],capture_output=True,timeout=timeout)
  assert (q.returncode==0)==ok,(args,q.returncode,q.stderr[-1000:],q.stdout[-1000:])
  if not ok:assert not q.stdout
  return q.stdout
 with tempfile.TemporaryDirectory(prefix="altra-hf-full-") as temp:
  d=Path(temp);manifest=d/"manifest.json";derived=d/"model.gguf";cap=2*1024**3
  data={"schema":1,"artifacts":[{"file":k,"bytes":v[0],"sha256":v[1]} for k,v in sorted(PINS.items())]}
  manifest.write_text(json.dumps(data,separators=(",",":")));msha=sha(manifest)
  # Negative cheap preflight cases: no default unindexed weakening, wrong pin,
  # destination already present, manifest identifying a nonpublisher source.
  call("inspect-hf-import",a.bundle,manifest,msha,cap,ok=False)
  call("convert-qwen-hf-full",a.bundle,manifest,"0"*64,derived,cap,cap,ok=False)
  derived.write_bytes(b"untouched");call("convert-qwen-hf-full",a.bundle,manifest,msha,derived,cap,cap,ok=False);assert derived.read_bytes()==b"untouched";derived.unlink()
  bad=d/"bad.json";bad_data=json.loads(manifest.read_bytes());next(x for x in bad_data["artifacts"] if x["file"]=="model.safetensors")["sha256"]="0"*64
  bad.write_text(json.dumps(bad_data));call("convert-qwen-hf-full",a.bundle,bad,sha(bad),derived,cap,cap,ok=False);assert not derived.exists()
  receipt=json.loads(call("convert-qwen-hf-full",a.bundle,manifest,msha,derived,cap,cap,timeout=900));r["native_conversion"]=receipt
  h=sha(derived);assert h==receipt["sha256"] and derived.stat().st_size==receipt["bytes"]
  assert receipt["publisher_source_sha256"]==PINS["model.safetensors"][1] and receipt["source_unchanged"] and receipt["tensor_count"]==290 and receipt["tied_output"] and receipt["native_tokenizer_arrays_verified"] and not receipt["generation_qualified"]
  r["independent_payload"]=check_payload(a.bundle,derived);r["derived_sha256"]=h
  # Default native Qwen path must not admit this derived BF16 artifact.
  call("llama-run-ids",derived,128,1,"scalar",9707,ok=False)
  call("qwen-hf-run-ids",a.bundle,manifest,msha,derived,"x",128,1,9707,ok=False)
  call("qwen-hf-run-ids",a.bundle,manifest,msha,derived,h,129,1,9707,ok=False)
  call("qwen-hf-run-ids",a.bundle,manifest,msha,derived,h,128,1,151936,ok=False)
  r["refusals"]=8;save()
  prompts=[[9707],[785,6722,315,9625,374],[16,488,220,16,284]]
  for ids in prompts:
   actual=[int(x) for x in call("qwen-hf-run-ids",a.bundle,manifest,msha,derived,h,128,2,*ids,timeout=900).splitlines()]
   assert actual and len(actual)<=2 and all(0<=x<151936 for x in actual)
   r["cases"].append({"ids":ids,"native_ids":actual})
   save()
  with tempfile.TemporaryFile() as log:
   sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
   proc=subprocess.Popen([a.server,"-m",derived,"--host","127.0.0.1","--port",str(port),"--api-key",key,*FLAGS],stdout=log,stderr=log)
   opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
   def query(path,payload=None):
    req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if payload is None else json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    with opener.open(req,timeout=180) as f:return json.load(f)
   try:
    for _ in range(180):
     if proc.poll() is not None:log.seek(0);raise RuntimeError(log.read()[-4000:].decode(errors="replace"))
     try:
      if query("/health").get("status")=="ok":break
     except OSError:time.sleep(1)
    else:raise RuntimeError("comparator startup timeout")
    for row in r["cases"]:
     want=query("/completion",{**BASE,"prompt":row["ids"],"n_predict":2})["tokens"]
     row["reference_ids"]=want;row["exact"]=row["native_ids"]==want;save()
   finally:
    proc.terminate()
    try:proc.wait(timeout=15)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
  assert sha(derived)==h and source_identity(a.bundle)==PINS
  r["source_unchanged"]=True;r["qualified"]=all(x["exact"] for x in r["cases"]);save()
 print(json.dumps(r,sort_keys=True))
 return 0 if r["qualified"] else 2
if __name__=="__main__":raise SystemExit(main())
