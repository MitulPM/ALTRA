#!/usr/bin/env python3
"""Exact AllenAI OLMo2 official Q4_K_M: native scalar graph + pinned reference.
Independent NumPy streams one actual tensor at a time, using full-width Q/K
RMS and post-attention/post-FFN RMS. Strict held comparison on mismatch."""
import argparse,ctypes as C,hashlib,json,mmap,secrets,socket,subprocess,tempfile,time,urllib.request
from pathlib import Path
import numpy as np
from verify_dense_reference_score import identity,FLAGS,BASE
from verify_gguf_defensive_admission import parse
from verify_whole_model_quantization import decoder,read
SHA="ba60879f11e0beeea54027ba1ccb9cd1485aa0d822f563cc611b48a53e227c0d";SIZE=935513728
HEAD="8e521e782158446561a307b580b9459e288914bf0ada83f7d762f7f2efc63f6b"
REF="7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def independent(model,lib,ids,steps=1):
 with model.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
  md,ts,_,_,base,_=parse(m);assert base==3550848 and hashlib.sha256(m[:base]).hexdigest()==HEAD and len(ts)==179
  assert "output.weight" in ts and "token_embd.weight" in ts
  def W(n):
   dims,c,_=ts[n];return decoder(lib,c,dims,read(m,ts,base,n))
  K=np.zeros((16,128,16,128),np.float32);V=K.copy();pos=0
  def norm(x,w):return x/np.sqrt(np.mean(x*x)+np.float32(1e-6))*w
  def rotate(z):
   y=z.reshape(16,128).copy();theta=np.float32(pos)/np.power(np.float32(500000.0),np.arange(64,dtype=np.float32)/64)
   a=y[:,:64].copy();b=y[:,64:].copy();c=np.cos(theta);s=np.sin(theta);y[:,:64]=a*c-b*s;y[:,64:]=a*s+b*c;return y
  def embed(tok):
   dims,c,off=ts["token_embd.weight"];assert c==12 and dims==(2048,100352);stride=2048//256*144
   return decoder(lib,c,(2048,),m[base+off+tok*stride:base+off+(tok+1)*stride])
  def forward(tok,need_logits):
   nonlocal pos
   x=embed(tok)
   for layer in range(16):
    p=f"blk.{layer}."
    q=rotate(norm(W(p+"attn_q.weight")@x,W(p+"attn_q_norm.weight")))
    K[layer,pos]=rotate(norm(W(p+"attn_k.weight")@x,W(p+"attn_k_norm.weight")))
    V[layer,pos]=(W(p+"attn_v.weight")@x).reshape(16,128)
    k=K[layer,:pos+1];v=V[layer,:pos+1]
    score=np.einsum("hd,thd->th",q,k)/np.sqrt(np.float32(128));a=np.exp(score-score.max(0));a/=a.sum(0)
    y=np.einsum("th,thd->hd",a,v).reshape(2048)
    x+=norm(W(p+"attn_output.weight")@y,W(p+"post_attention_norm.weight"))
    g=W(p+"ffn_gate.weight")@x;u=W(p+"ffn_up.weight")@x
    x+=norm(W(p+"ffn_down.weight")@(g/(1+np.exp(-g))*u),W(p+"post_ffw_norm.weight"))
   pos+=1
   if need_logits:return W("output.weight")@norm(x,W("output_norm.weight"))
  logits=None
  for idx,tok in enumerate(ids):logits=forward(tok,idx==len(ids)-1)
  assert np.isfinite(logits).all()
  return logits,[int(np.argmax(logits))]
def main():
 p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--model",type=Path,required=True);p.add_argument("--reference-library",type=Path,required=True);p.add_argument("--server",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 assert a.model.stat().st_size==SIZE and sha(a.model)==SHA and sha(a.reference_library)==REF
 r={"binary_sha256":sha(a.binary),"source_sha256":SHA,"official_revision":"d4cd762e4f991e42421f5340290afeff8c5ff146","header_sha256":HEAD,"reference":identity(a.server),"reference_library_sha256":REF,"cases":[],"qualified":False}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 save()
 def call(*args,ok=True):
  q=subprocess.run([a.binary,*map(str,args)],capture_output=True,timeout=420);assert (q.returncode==0)==ok,(args[0],q.returncode,q.stderr[-1000:],q.stdout[-500:])
  if not ok:assert q.returncode>0 and not q.stdout,(q.returncode,q.stderr[-1000:])
  return q.stdout
 probe=json.loads(call("llama-model-probe",a.model,128));r["native_probe"]=probe;save()
 # Fixed raw IDs independent of unqualified Granite tokenizer.
 prompts=[[100257,9707],[16,488]]
 for ids in prompts:
  result=[int(x) for x in call("llama-run-ids",a.model,128,1,"scalar",*ids).splitlines()];assert result and len(result)==1
  r["cases"].append({"input_ids":ids,"native_ids":result});save()
 call("llama-run-ids",a.model,128,1,"q8a",9707,ok=False);call("llama-run-ids",a.model,128,1,"scalar",100352,ok=False)
 with tempfile.TemporaryDirectory(prefix="altra-olmo2-refusals-") as td:
  # Publisher-header-only sparse negative specimen: preserve structure, no model weights; exact SHA must refuse even with correct header.
  f=Path(td)/"header-only.gguf"
  with a.model.open("rb") as src,f.open("wb") as out:out.write(src.read(3550848));out.truncate(SIZE)
  call("llama-run-ids",f,128,1,"scalar",9707,ok=False)
 r["refusals"]=3;save()
 lib=C.CDLL(str(a.reference_library))
 for row in r["cases"]:
  logits,ids=independent(a.model,lib,row["input_ids"]);actual=np.array([float(x.split()[1]) for x in call("llama-score-ids",a.model,128,"scalar",*row["input_ids"]).splitlines()],np.float32)
  assert len(actual)==100352 and np.isfinite(actual).all()
  row["independent_ids"]=ids;row["max_abs_logit_error"]=float(np.max(np.abs(actual-logits)));row["independent_match"]=ids==row["native_ids"] and row["max_abs_logit_error"]<0.003;save()
 with tempfile.TemporaryFile() as log:
  sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
  proc=subprocess.Popen([a.server,"-m",a.model,"--host","127.0.0.1","--port",str(port),"--api-key",key,*FLAGS],stdout=log,stderr=log)
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
  def req(path,data=None):
   q=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if data is None else json.dumps(data).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
   with opener.open(q,timeout=420) as f:return json.load(f)
  try:
   for _ in range(180):
    if proc.poll() is not None:log.seek(0);raise RuntimeError(log.read()[-3000:].decode(errors="replace"))
    try:
     if req("/health").get("status")=="ok":break
    except OSError:time.sleep(1)
   else:raise RuntimeError("comparator startup timeout")
   for row in r["cases"]:
    row["reference_ids"]=req("/completion",{**BASE,"prompt":row["input_ids"],"n_predict":1})["tokens"]
    row["reference_exact"]=row["native_ids"]==row["reference_ids"];save()
  finally:
   proc.terminate()
   try:proc.wait(timeout=15)
   except subprocess.TimeoutExpired:proc.kill();proc.wait()
 assert sha(a.model)==SHA;r["source_unchanged"]=True
 r["qualified"]=all(row["independent_match"] and row["reference_exact"] for row in r["cases"]);save()
 print(json.dumps(r,sort_keys=True));return 0 if r["qualified"] else 2
if __name__=="__main__":raise SystemExit(main())
