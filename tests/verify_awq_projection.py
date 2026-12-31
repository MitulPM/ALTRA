#!/usr/bin/env python3
"""Actual pinned official AWQ bounded source ranges / optional full artifact.

Independent exact integer/scale decode of complete selected F32 matrix.
No model inference, no generalized format or full source claim for ranges.
"""
import argparse,hashlib,json,mmap,os,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
PINS={"header-prefix.bin":(131072,"9cc1a670618cb041224ac61ccd3853c76dbec0a3bac96c848293013e9e1e9558"),"config.json":(837,"bd20ae34a91eb38230b870d39f56677d1cda1e8b6688ad627e6efb6ca9f44090"),"k-packed-range.bin":(57792,"f6dc5cc55d4236b4880c948d3b20cea935f4b8a1edd6df7ac12450a5f7be0114"),"k-scale-range.bin":(1792,"c1ba623cd0e6f3427610636813f6f86c375d8bf142a3080b5e32c6b13b5a1df8")}
MODEL="c50d807b7bed7ff314308972e0f4bcf4e5a70bc60ad88fc7df53940831ed0c1b"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def decode(cols,rows,q,z,s):
 q=np.frombuffer(q,"<u4").reshape(cols,rows//8)
 z=np.frombuffer(z,"<u4").reshape(cols//128,rows//8)
 s=np.frombuffer(s,"<f2").reshape(cols//128,rows).astype(np.float32)
 assert (s>0).all() and np.isfinite(s).all()
 # Independent unpack all nibbles, then explicit inverse permutation.
 order=[0,4,1,5,2,6,3,7];shifts=np.arange(0,32,4,dtype=np.uint32)
 def unpack(words):
  lanes=((words[:,:,None]>>shifts)&15).astype(np.int32)
  return lanes[:,:,order].reshape(words.shape[0],rows)
 iq=unpack(q);iz=unpack(z);groups=np.arange(cols)//128
 return np.ascontiguousarray(((iq-iz[groups,:]).astype(np.float32)*s[groups,:]).T,dtype="<f4")
def main():
 p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--source-dir",type=Path,required=True);p.add_argument("--full",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 b=a.binary.resolve();d=a.source_dir.resolve();paths={n:d/n for n in PINS}
 for n,p in paths.items():assert (p.stat().st_size,sha(p))==PINS[n]
 raw=paths["header-prefix.bin"].read_bytes();n=struct.unpack_from("<Q",raw)[0];assert n==68432
 h=json.loads(raw[8:8+n]);h.pop("__metadata__")
 assert len(h)==627
 r={"binary_sha256":sha(b),"publisher_revision":"db09cd27ead7fee40cdee309693cf83601b9c899","publisher_lfs_sha256":MODEL,"range_pins":PINS,"full_source_verified":False,"generation_qualified":False}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 def call(*args,ok=True):
  q=subprocess.run([b,*map(str,args)],capture_output=True,timeout=180)
  assert (q.returncode==0)==ok,(args[0],q.returncode,q.stderr[-1000:])
  if not ok:assert not q.stdout
  return q.stdout
 def check(path,role,expected):
  md,ts,_,_,base,_=parse(path.read_bytes());assert list(ts)==[role]
  dims,code,offset=ts[role];assert (dims,code)==(tuple(reversed(expected.shape)),0)
  data=path.read_bytes()[base+offset:base+offset+expected.nbytes]
  assert data==expected.tobytes()
  return {"sha256":sha(path),"fp32_sha256":hashlib.sha256(data).hexdigest(),"exact_values":expected.size,"shape":list(expected.shape)}
 with tempfile.TemporaryDirectory(prefix="altra-awq-proof-") as tmp:
  t=Path(tmp);partial=t/"sample.gguf";args=[paths[name] for name in PINS]
  # Explicit order: header prefix, config, packed, scales.
  inspect=json.loads(call("awq-inspect",*args[:2]));assert inspect["tensor_roles"]==627 and inspect["quantized_projection_roles"]==168 and not inspect["full_source_verified"]
  packed=args[2].read_bytes();sc=args[3].read_bytes();expected=decode(896,128,packed[:57344],packed[57344:],sc)
  receipt=json.loads(call("awq-sample",*args,partial));assert not receipt["full_source_verified"] and not receipt["generation_qualified"]
  r["range_projection"]=check(partial,"blk.0.attn_k.weight",expected);assert r["range_projection"]["sha256"]==receipt["output_sha256"] and r["range_projection"]["fp32_sha256"]==receipt["float32_sha256"]
  r["header_roles"]=inspect["tensor_roles"];r["known_quantized_roles"]=168;save()
  call("awq-sample",*args,partial,ok=False)
  bad=t/"bad";bad.write_bytes(bytes([packed[0]^1])+packed[1:]);refused=t/"no.gguf"
  call("awq-sample",*args[:2],bad,args[3],refused,ok=False)
  call("awq-inspect",bad,args[1],ok=False);call("llama-run-ids",partial,32,1,"scalar",9707,ok=False)
  assert not refused.exists() and sha(partial)==receipt["output_sha256"]
  # A private staged export must be read back, durable, and never replace
  # a preexisting destination or follow an alternate ancestor.
  assert (partial.stat().st_mode & 0o777)==0o600
  existing=t/"existing.gguf";existing.write_bytes(b"preserve exact previous file")
  call("awq-sample",*args,existing,ok=False);assert existing.read_bytes()==b"preserve exact previous file"
  alias=t/"alias";alias.symlink_to(t,target_is_directory=True)
  call("awq-sample",*args,alias/"alias-output.gguf",ok=False);assert not (t/"alias-output.gguf").exists()
  assert not list(t.glob("*.tmp*"))
  r["refusals"]=6;save()
  if a.full:
   full=a.full.resolve();assert full.stat().st_size==730652248 and sha(full)==MODEL
   full_results=[]
   with full.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    assert mm[:8+n]==raw[:8+n]
    for path,role,cols,rows in [
      ("model.layers.0.self_attn.k_proj","blk.0.attn_k.weight",896,128),
      ("model.layers.23.mlp.down_proj","blk.23.ffn_down.weight",4864,896)]:
     def get(key):
      x,y=h[f"{path}.{key}"]["data_offsets"];return mm[8+n+x:8+n+y]
     exp=decode(cols,rows,get("qweight"),get("qzeros"),get("scales"))
     projection=t/"full.gguf"
     rec=json.loads(call("awq-project",full,MODEL,args[1],role,projection));assert rec["full_source_verified"] and not rec["generation_qualified"]
     v=check(projection,role,exp);assert v["sha256"]==rec["sha256"];v["role"]=role;full_results.append(v);projection.unlink()
   assert sha(full)==MODEL;r["full_source_verified"]=True;r["full_source_projections"]=full_results;save()
  assert all((p.stat().st_size,sha(p))==PINS[n] for n,p in paths.items());r["originals_unchanged"]=True;save()
 print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
