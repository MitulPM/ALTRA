#!/usr/bin/env python3
"""Exact publisher AWQ whole source to GGUF, independent bounded tensor oracle
and pinned llama.cpp raw greedy reference on the same derived artifact."""
import argparse,hashlib,json,mmap,os,secrets,socket,struct,subprocess,tempfile,time,urllib.request
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse,enc
from verify_dense_reference_score import identity, FLAGS, BASE
from verify_hf_qwen_full import ROLES as BASE_ROLES
ROLES=dict(BASE_ROLES);ROLES["lm_head.weight"]=("output.weight",(151936,896))
from verify_awq_projection import decode
REV="db09cd27ead7fee40cdee309693cf83601b9c899"
PINS={"model.safetensors":(730652248,"c50d807b7bed7ff314308972e0f4bcf4e5a70bc60ad88fc7df53940831ed0c1b"),"config.json":(837,"bd20ae34a91eb38230b870d39f56677d1cda1e8b6688ad627e6efb6ca9f44090"),"tokenizer.json":(7031645,"c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539"),"tokenizer_config.json":(7305,"5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583")}
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def source_identity(d):
 got={k:((d/k).stat().st_size,sha(d/k)) for k in PINS};assert got==PINS;return got
def check(d,out):
 cfg=json.loads((d/"config.json").read_bytes());tok=json.loads((d/"tokenizer.json").read_bytes());tc=json.loads((d/"tokenizer_config.json").read_bytes())
 assert cfg["tie_word_embeddings"] and cfg["quantization_config"]["zero_point"] and cfg["quantization_config"]["version"]=="gemm"
 checked=0;observed=set()
 with (d/"model.safetensors").open("rb") as rf,out.open("rb") as of,mmap.mmap(rf.fileno(),0,access=mmap.ACCESS_READ) as raw,mmap.mmap(of.fileno(),0,access=mmap.ACCESS_READ) as gg:
  off=8+struct.unpack_from("<Q",raw)[0];h=json.loads(raw[8:off]);h.pop("__metadata__");assert len(h)==627
  md,ts,_,_,base,_=parse(gg);assert set(ts)=={v[0] for v in ROLES.values()}
  def get(name):
   observed.add(name);a,b=h[name]["data_offsets"];return raw[off+a:off+b]
  for name,(role,shape) in ROLES.items():
   dims,code,off2=ts[role];assert dims==tuple(reversed(shape));at=base+off2
   if name in ("model.embed_tokens.weight","lm_head.weight"):
    assert code==1 and h[name]["dtype"]=="F16" and h[name]["shape"]==list(shape)
    observed.add(name);start,end=h[name]["data_offsets"]
    for i in range(0,end-start,1024*1024):
     n=min(1024*1024,end-start-i)
     assert gg[at+i:at+i+n]==raw[off+start+i:off+start+i+n]
    checked+=int(np.prod(shape));continue
   assert code==0
   if len(shape)==1:
    assert h[name]["dtype"]=="F16" and h[name]["shape"]==list(shape)
    x=np.frombuffer(get(name),"<f2").astype("<f4")
   else:
    rows,cols=shape;p=name.removesuffix(".weight");x=decode(cols,rows,get(p+".qweight"),get(p+".qzeros"),get(p+".scales"))
   assert np.isfinite(x).all() and gg[at:at+x.nbytes]==x.tobytes(),role;checked+=x.size
  assert observed==set(h)
  pieces=[None]*cfg["vocab_size"]
  for s,i in tok["model"]["vocab"].items():pieces[i]=s
  for t in tok["added_tokens"]:pieces[t["id"]]=t["content"]
  for i in range(151665,len(pieces)):pieces[i]=f"[PAD{i}]"
  types=[1 if i<151643 else 5 if i>=151665 else 4 if i in (151657,151658) else 3 for i in range(len(pieces))]
  for k,t,v in [("tokenizer.ggml.tokens",9,(8,pieces)),("tokenizer.ggml.merges",9,(8,tok["model"]["merges"])),("tokenizer.ggml.token_type",9,(5,types)),("tokenizer.chat_template",8,tc["chat_template"])]:
   assert md[k][:2]==(t,enc(t,v)),k
  return {"native_tensor_roles":len(ts),"all_original_roles_covered":len(observed),"exact_values":checked,"tokenizer_arrays_and_verbatim_template":True,"embedding_and_explicit_lm_head_storage_preserved":True}
def main():
 p=argparse.ArgumentParser();p.add_argument("--bin",type=Path,required=True);p.add_argument("--bundle",type=Path,required=True);p.add_argument("--server",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 a.bin=a.bin.resolve();a.bundle=a.bundle.resolve();r={"binary_sha256":sha(a.bin),"publisher_revision":REV,"source_pins":source_identity(a.bundle),"reference":identity(a.server),"qualification":"hold","cases":[]}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 save()
 def call(*args,ok=True,timeout=900):
  q=subprocess.run([a.bin,*map(str,args)],capture_output=True,timeout=timeout)
  assert (q.returncode==0)==ok,(args[0],q.returncode,q.stderr[-1000:],q.stdout[-1000:])
  if not ok:assert not q.stdout
  return q.stdout
 src=a.bundle/"model.safetensors";base=[src,PINS["model.safetensors"][1],a.bundle/"config.json",a.bundle/"tokenizer.json",a.bundle/"tokenizer_config.json"]
 with tempfile.TemporaryDirectory(prefix="altra-awq-full-") as tmp:
  d=Path(tmp);out=d/"converted.gguf"
  call("awq-convert-full",src,"0"*64,*base[2:],out,2*1024**3,ok=False);assert not out.exists()
  call("awq-convert-full",*base,out,1024,ok=False);assert not out.exists()
  r["native"]=json.loads(call("awq-convert-full",*base,out,2*1024**3,timeout=1200));h=sha(out);assert r["native"]["sha256"]==h and not r["native"]["generation_qualified"]
  r["payload"]=check(a.bundle,out);r["derived_sha256"]=h;save()
  call("awq-convert-full",*base,out,2*1024**3,ok=False)
  call("llama-run-ids",out,128,1,"scalar",9707,ok=False)
  call("awq-run-ids",*base,out,"x",128,1,9707,ok=False)
  call("awq-run-ids",*base,out,h,129,1,9707,ok=False)
  r["refusals"]=6;save()
  for ids in [[9707],[785,6722,315,9625,374],[16,488,220,16,284]]:
   got=[int(x) for x in call("awq-run-ids",*base,out,h,128,2,*ids,timeout=1200).splitlines()]
   assert got and len(got)<=2 and all(0<=v<151936 for v in got)
   r["cases"].append({"ids":ids,"native_ids":got});save()
  with tempfile.TemporaryFile() as log:
   sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
   proc=subprocess.Popen([a.server,"-m",out,"--host","127.0.0.1","--port",str(port),"--api-key",key,*FLAGS],stdout=log,stderr=log)
   opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
   def get(path,data=None):
    req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if data is None else json.dumps(data).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    with opener.open(req,timeout=180) as f:return json.load(f)
   try:
    for _ in range(180):
     if proc.poll() is not None:log.seek(0);raise RuntimeError(log.read()[-3000:].decode(errors="replace"))
     try:
      if get("/health").get("status")=="ok":break
     except OSError:time.sleep(1)
    else:raise RuntimeError("comparator timeout")
    for row in r["cases"]:
     row["reference_ids"]=get("/completion",{**BASE,"prompt":row["ids"],"n_predict":2})["tokens"]
     row["exact"]=row["reference_ids"]==row["native_ids"];save()
   finally:
    proc.terminate()
    try:proc.wait(timeout=15)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
  assert source_identity(a.bundle)==PINS and sha(out)==h
  r["source_unchanged"]=True;r["qualification"]="pass" if all(x["exact"] for x in r["cases"]) else "hold";save()
 print(json.dumps(r,sort_keys=True))
 return 0 if r["qualification"]=="pass" else 2
if __name__=="__main__":raise SystemExit(main())
