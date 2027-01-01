#!/usr/bin/env python3
"""Independent full actual exact Google T5-small F32 encoder/decoder graph."""
import argparse,hashlib,json,mmap,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
SHA="bd944e5f1b3ad9b70dd9d00010a517059e19265671076b8b0a4a58d9491842bc"
HEAD="bc31552ccfe5b7851b9982a8ef7b8ec61a3d41c986b79bf8286d172157437dd1"
REV="df1b051c49625cf57a3d0d8d3863ed4d13564fe4"
SIZE=242043056;VOCAB=32128;D=512;BOUND=.003
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def vector(x):return hashlib.sha256(np.asarray(x,dtype="<f4").tobytes()).hexdigest()
def decode(hexv,shape):
 x=np.frombuffer(bytes.fromhex(hexv),dtype="<f4").reshape(shape);assert np.isfinite(x).all();return x
class Oracle:
 def __init__(self,m):
  self.m=m;n=struct.unpack_from("<Q",m)[0];assert n==15528
  self.base=8+n;assert hashlib.sha256(m[:self.base]).hexdigest()==HEAD
  self.meta=json.loads(m[8:self.base]);assert self.meta.pop("__metadata__")=={"format":"pt"} and len(self.meta)==132
  assert all(v["dtype"]=="F32" for v in self.meta.values());self.used=set()
 def w(self,k):
  self.used.add(k);v=self.meta[k];a,b=v["data_offsets"];assert b-a==np.prod(v["shape"])*4
  return np.ndarray(v["shape"],dtype="<f4",buffer=self.m,offset=self.base+a)
 def norm(self,x,name):
  return x/np.sqrt(np.mean(x*x,axis=-1,keepdims=True)+np.float32(1e-6))*self.w(name)
 def attention(self,x,p,kind,source=None,bias=None,causal=False):
  z=self.norm(x,p+"layer_norm.weight")
  src=z if source is None else source
  q=(z@self.w(p+kind+".q.weight").T).reshape(-1,8,64)
  k=(src@self.w(p+kind+".k.weight").T).reshape(-1,8,64)
  v=(src@self.w(p+kind+".v.weight").T).reshape(-1,8,64)
  scores=np.einsum("qhd,khd->hqk",q,k)
  if bias is not None:
   rel=np.arange(len(k))[None,:]-np.arange(len(q))[:,None]
   if causal:
    bucket=np.maximum(-rel,0);assert bucket.max()<16
   else:
    assert np.abs(rel).max()<8;bucket=np.abs(rel)+16*(rel>0)
   scores+=self.w(bias)[bucket].transpose(2,0,1)
  if causal:scores=np.where(np.arange(len(k))[None,:]>np.arange(len(q))[:,None],np.float32(-1e30),scores)
  a=np.exp(scores-scores.max(-1,keepdims=True));a/=a.sum(-1,keepdims=True)
  y=np.einsum("hqk,khd->qhd",a,v).reshape(-1,D)
  return x+y@self.w(p+kind+".o.weight").T
 def ff(self,x,p):
  z=self.norm(x,p+"layer_norm.weight")
  up=np.maximum(z@self.w(p+"DenseReluDense.wi.weight").T,0)
  return x+up@self.w(p+"DenseReluDense.wo.weight").T
 def enc(self,ids):
  x=self.w("shared.weight")[ids].copy()
  for i in range(6):
   p=f"encoder.block.{i}.layer."
   x=self.attention(x,p+"0.","SelfAttention",bias="encoder.block.0.layer.0.SelfAttention.relative_attention_bias.weight")
   x=self.ff(x,p+"1.")
  return self.norm(x,"encoder.final_layer_norm.weight")
 def dec(self,enc,ids):
  x=self.w("shared.weight")[ids].copy()
  for i in range(6):
   p=f"decoder.block.{i}.layer."
   x=self.attention(x,p+"0.","SelfAttention",bias="decoder.block.0.layer.0.SelfAttention.relative_attention_bias.weight",causal=True)
   x=self.attention(x,p+"1.","EncDecAttention",source=enc)
   x=self.ff(x,p+"2.")
  x=self.norm(x,"decoder.final_layer_norm.weight")
  return (x[-1]*np.float32(D**-.5))@self.w("shared.weight").T
def main(a):
 assert a.model.stat().st_size==SIZE and sha(a.model)==SHA
 r=dict(schema=1,binary_sha256=sha(a.binary),model_sha256=SHA,revision=REV,numerical_bound=BOUND,cases=[],refusals=[],qualified=False)
 def save():a.output.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
 def run(model,*args,ok=True):
  p=subprocess.run([str(a.binary),"t5-raw",str(model),*map(str,args)],capture_output=True,timeout=240)
  if ok:assert p.returncode==0,(p.returncode,p.stderr.decode(errors="replace")[-1000:]);return json.loads(p.stdout)
  assert p.returncode==2 and not p.stdout,(p.returncode,p.stdout[:60],p.stderr[:60])
  r["refusals"].append(list(map(str,args[:4])));save()
 save()
 run(a.model,"0"*64,"generate",1,1,1,ok=False)
 run(a.model,SHA,"generate",0,1,ok=False)
 run(a.model,SHA,"generate",9,1,*range(1,10),ok=False)
 run(a.model,SHA,"generate",1,5,1,ok=False)
 run(a.model,SHA,"score",1,2,2,1,8,ok=False)
 run(a.model,SHA,"generate",1,1,32128,ok=False)
 with tempfile.TemporaryDirectory() as td:
  fake=Path(td)/"counterfeit.safetensors"
  with a.model.open("rb") as src,fake.open("wb") as dst:
   dst.write(src.read(15536));dst.truncate(SIZE)
  before=sha(fake)
  run(fake,SHA,"generate",1,1,2,ok=False)
  assert sha(fake)==before
 with a.model.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
  o=Oracle(m);scores=[]
  for source in [[71,82,1],[137,23,71,1],[117,8,11,19,47,71,82,1]]:
   enc=o.enc(source)
   n=run(a.model,SHA,"generate",len(source),3,*source)
   assert n["role_count"]==132 and n["inactive_cross_bias_roles"]==1 and n["shared_tied_output"] and n["source_snapshot_verified"]
   nh=decode(n["encoder_hidden_f32le_hex"],enc.shape)
   entry=dict(source=source,encoder_hidden_max_abs=float(np.max(np.abs(nh-enc))),encoder_hidden_sha256=vector(nh),independent_encoder_sha256=vector(enc),positions=[])
   r["cases"].append(entry);ids=[0];actual=[]
   for p in n["predictions"]:
    v=decode(p["logits_f32le_hex"],(VOCAB,));w=o.dec(enc,ids);err=float(np.max(np.abs(v-w)));i=int(np.argmax(v));j=int(np.argmax(w))
    assert i==p["greedy_id"] and len(ids)==p["decoder_tokens"]
    entry["positions"].append(dict(decoder_ids=ids.copy(),native_greedy=i,independent_greedy=j,max_abs=err,native_sha256=vector(v),independent_sha256=vector(w),qualified=i==j and err<BOUND))
    ids.append(i);actual.append(i)
   assert actual==n["generated_or_scored_ids"] and (len(actual)==3 or actual[-1]==1)
   forced=[0,71]
   n=run(a.model,SHA,"score",len(source),len(forced),*source,*forced)
   v=decode(n["predictions"][0]["logits_f32le_hex"],(VOCAB,));w=o.dec(enc,forced);err=float(np.max(np.abs(v-w)))
   assert n["predictions"][0]["decoder_tokens"]==2 and n["generated_or_scored_ids"]==[int(np.argmax(v))]
   entry["forced"]=dict(decoder_ids=forced,native_greedy=int(np.argmax(v)),independent_greedy=int(np.argmax(w)),native_sha256=vector(v),independent_sha256=vector(w),max_abs=err,qualified=err<BOUND and int(np.argmax(v))==int(np.argmax(w)))
   scores.append(v);save()
  inactive="decoder.block.0.layer.1.EncDecAttention.relative_attention_bias.weight"
  assert set(o.meta)-o.used=={inactive} and len(o.used)==131
  r["active_graph_roles"]=len(o.used);r["inactive_validated_role"]=inactive
  r["cross_attention_source_change_max_abs"]=float(np.max(np.abs(scores[0]-scores[1])))
  r["cross_attention_source_change_verified"]=r["cross_attention_source_change_max_abs"]>BOUND and r["cases"][0]["forced"]["native_sha256"]!=r["cases"][1]["forced"]["native_sha256"]
 assert sha(a.model)==SHA;r["source_unchanged"]=True
 r["aligned_logits"]=VOCAB*sum(len(x["positions"])+1 for x in r["cases"])
 r["qualified"]=r["cross_attention_source_change_verified"] and all(x["encoder_hidden_max_abs"]<BOUND and all(p["qualified"] for p in x["positions"]) and x["forced"]["qualified"] for x in r["cases"])
 save();print(json.dumps(r,sort_keys=True));return 0 if r["qualified"] else 2
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for k in ("binary","model","output"):p.add_argument("--"+k,type=Path,required=True)
 raise SystemExit(main(p.parse_args()))
