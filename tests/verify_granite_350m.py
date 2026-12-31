#!/usr/bin/env python3
"""Exact IBM Granite Nano 350M official Q8: actual scalar graph + pinned
reference. Independent NumPy uses real decoded weights, all four Granite
multipliers, and grouped KV. Strict held comparison on mismatch."""
import argparse,ctypes as C,hashlib,json,mmap,secrets,socket,subprocess,tempfile,time,urllib.request
from pathlib import Path
import numpy as np
from verify_dense_reference_score import identity,FLAGS,BASE
from verify_gguf_defensive_admission import parse
from verify_whole_model_quantization import decoder,read
SHA="9595dafb4ed15aa02512c8ea26188744192a6f09530eae0a2747bd3ada96cd36";SIZE=378138016
HEAD="a42a5b7c4fe8961fce3f8da7b4f177dfc2fb56dd7f564dd16da47958d60def62"
REF="7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def load(model,lib):
 with model.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
  md,ts,_,_,base,_=parse(m);assert base==3562912 and hashlib.sha256(m[:base]).hexdigest()==HEAD and len(ts)==254
  assert "output.weight" not in ts
  W={n:decoder(lib,c,dims,read(m,ts,base,n)) for n,(dims,c,_) in ts.items()}
  return W
def independent(W,ids,steps=2):
 K=np.zeros((28,128,4,64),np.float32);V=K.copy();pos=0
 def norm(x,w):return x/np.sqrt(np.mean(x*x)+np.float32(1e-5))*w
 def rotate(z,heads):
  y=z.reshape(heads,64).copy();theta=np.float32(pos)/np.power(np.float32(10000000.0),np.arange(32,dtype=np.float32)/32)
  a=y[:,::2].copy();b=y[:,1::2].copy();c=np.cos(theta);s=np.sin(theta);y[:,::2]=a*c-b*s;y[:,1::2]=a*s+b*c;return y
 def forward(tok):
  nonlocal pos
  x=W["token_embd.weight"][tok].copy()*np.float32(12.0)
  for layer in range(28):
   p=f"blk.{layer}.";z=norm(x,W[p+"attn_norm.weight"])
   q=rotate(W[p+"attn_q.weight"]@z,16);K[layer,pos]=rotate(W[p+"attn_k.weight"]@z,4);V[layer,pos]=(W[p+"attn_v.weight"]@z).reshape(4,64)
   k=np.repeat(K[layer,:pos+1],4,axis=1);v=np.repeat(V[layer,:pos+1],4,axis=1)
   score=np.einsum("hd,thd->th",q,k)*np.float32(.015625);a=np.exp(score-score.max(0));a/=a.sum(0)
   y=np.einsum("th,thd->hd",a,v).reshape(1024)
   x+=np.float32(.263)*(W[p+"attn_output.weight"]@y)
   z=norm(x,W[p+"ffn_norm.weight"]);g=W[p+"ffn_gate.weight"]@z;u=W[p+"ffn_up.weight"]@z
   x+=np.float32(.263)*(W[p+"ffn_down.weight"]@(g/(1+np.exp(-g))*u))
  pos+=1
  return (W["token_embd.weight"]@norm(x,W["output_norm.weight"]))*np.float32(.25)
 logits=None
 for tok in ids:logits=forward(tok)
 original=logits.copy();answer=[]
 for _ in range(steps):
  t=int(np.argmax(logits));answer.append(t)
  if t==100257:break
  logits=forward(t)
 assert np.isfinite(original).all()
 return original,answer
def main():
 p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--model",type=Path,required=True);p.add_argument("--reference-library",type=Path,required=True);p.add_argument("--server",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 assert a.model.stat().st_size==SIZE and sha(a.model)==SHA and sha(a.reference_library)==REF
 r={"binary_sha256":sha(a.binary),"source_sha256":SHA,"official_revision":"e9eb7109c8415b16669bb0a2207c151babc4d18a","header_sha256":HEAD,"reference":identity(a.server),"reference_library_sha256":REF,"cases":[],"qualified":False}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 save()
 def call(*args,ok=True):
  q=subprocess.run([a.binary,*map(str,args)],capture_output=True,timeout=180);assert (q.returncode==0)==ok,(args[0],q.returncode,q.stderr[-1000:],q.stdout[-500:])
  if not ok:assert q.returncode>0 and not q.stdout,(q.returncode,q.stderr[-1000:])
  return q.stdout
 probe=json.loads(call("llama-model-probe",a.model,128));r["native_probe"]=probe;save()
 # Fixed raw IDs independent of unqualified Granite tokenizer.
 prompts=[[100257,9707],[785,6722,315,9625,374],[16,488,220,16,284]]
 for ids in prompts:
  result=[int(x) for x in call("llama-run-ids",a.model,128,2,"scalar",*ids).splitlines()];assert result and len(result)<=2
  r["cases"].append({"input_ids":ids,"native_ids":result});save()
 call("llama-run-ids",a.model,128,1,"q8a",9707,ok=False);call("llama-run-ids",a.model,128,1,"scalar",100352,ok=False)
 with tempfile.TemporaryDirectory(prefix="altra-granite-refusals-") as td:
  # Publisher-header-only sparse negative specimen: preserve structure, no model weights; exact SHA must refuse even with correct header.
  f=Path(td)/"header-only.gguf"
  with a.model.open("rb") as src,f.open("wb") as out:out.write(src.read(3562912));out.truncate(SIZE)
  call("llama-run-ids",f,128,1,"scalar",9707,ok=False)
 r["refusals"]=3;save()
 lib=C.CDLL(str(a.reference_library));W=load(a.model,lib)
 for row in r["cases"]:
  logits,ids=independent(W,row["input_ids"]);actual=np.array([float(x.split()[1]) for x in call("llama-score-ids",a.model,128,"scalar",*row["input_ids"]).splitlines()],np.float32)
  assert len(actual)==100352 and np.isfinite(actual).all()
  row["independent_ids"]=ids;row["max_abs_logit_error"]=float(np.max(np.abs(actual-logits)));row["independent_match"]=ids==row["native_ids"] and row["max_abs_logit_error"]<0.003;save()
 del W
 with tempfile.TemporaryFile() as log:
  sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
  proc=subprocess.Popen([a.server,"-m",a.model,"--host","127.0.0.1","--port",str(port),"--api-key",key,*FLAGS],stdout=log,stderr=log)
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
  def req(path,data=None):
   q=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if data is None else json.dumps(data).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
   with opener.open(q,timeout=180) as f:return json.load(f)
  try:
   for _ in range(180):
    if proc.poll() is not None:log.seek(0);raise RuntimeError(log.read()[-3000:].decode(errors="replace"))
    try:
     if req("/health").get("status")=="ok":break
    except OSError:time.sleep(1)
   else:raise RuntimeError("comparator startup timeout")
   for row in r["cases"]:
    row["reference_ids"]=req("/completion",{**BASE,"prompt":row["input_ids"],"n_predict":2})["tokens"]
    row["reference_exact"]=row["native_ids"]==row["reference_ids"];save()
  finally:
   proc.terminate()
   try:proc.wait(timeout=15)
   except subprocess.TimeoutExpired:proc.kill();proc.wait()
 assert sha(a.model)==SHA;r["source_unchanged"]=True
 r["qualified"]=all(row["independent_match"] and row["reference_exact"] for row in r["cases"]);save()
 print(json.dumps(r,sort_keys=True));return 0 if r["qualified"] else 2
if __name__=="__main__":raise SystemExit(main())
