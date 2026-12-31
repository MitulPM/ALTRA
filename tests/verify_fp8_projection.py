#!/usr/bin/env python3
"""Actual pinned official FP8 bounded source ranges / optional full artifact.

Independent exact integer/scale decode of complete selected F32 matrix.
No model inference, no generalized format or full source claim for ranges.
"""
import argparse,hashlib,json,mmap,os,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
PINS={"header-prefix.bin":(131072,"1ca46361687921d2fb459f7d9208b67ed8bd36fda39a2efd6c6a64b0dd3a97c8"),"config.json":(894,"06cfd761f687dc74c366a546949c2896b18854a647dac9ea6e43b849d57dbd47"),"k-weight-range.bin":(1048576,"e8a5c192d9022b50330c3f119358eccabee5897c2d61b04bea2fcc60c1242856"),"k-scale-range.bin":(128,"80343773949e81e372a2ec1b0db00d7507ef007551e2571fc7be9ac39188be28")}
MODEL="0ea0df1b2e16e0039d33f7381a47a157735963ac201e9dc4780be174a2283510"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def decode(cols,rows,w,s):
 raw=np.frombuffer(w,np.uint8);e=(raw>>3)&15;f=raw&7
 assert not np.any((raw&127)==127)
 scale=(np.frombuffer(s,"<u2").astype(np.uint32)<<16).view(np.float32).reshape(rows//128,cols//128)
 assert np.isfinite(scale).all() and (scale>0).all()
 # Independent numerical E4M3FN decode (not bit-construction).
 v=np.where(e==0,f.astype(np.float32)/512.0,(1+f.astype(np.float32)/8.0)*np.exp2(e.astype(np.int32)-7))
 v=np.where(raw&128,-v,v).astype(np.float32).reshape(rows,cols)
 return np.ascontiguousarray(v*np.repeat(np.repeat(scale,128,axis=0),128,axis=1),dtype="<f4")
def main():
 p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--source-dir",type=Path,required=True);p.add_argument("--full",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 b=a.binary.resolve();d=a.source_dir.resolve();paths={n:d/n for n in PINS}
 for n,p in paths.items():assert (p.stat().st_size,sha(p))==PINS[n]
 raw=paths["header-prefix.bin"].read_bytes();n=struct.unpack_from("<Q",raw)[0];assert n==59128
 h=json.loads(raw[8:8+n]);h.pop("__metadata__")
 assert len(h)==507
 r={"binary_sha256":sha(b),"publisher_revision":"e5be08033360965ceca7b0ffd72d521a51331ce0","publisher_lfs_sha256":MODEL,"range_pins":PINS,"full_source_verified":False,"generation_qualified":False}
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
 with tempfile.TemporaryDirectory(prefix="altra-fp8-proof-") as tmp:
  t=Path(tmp);partial=t/"sample.gguf";args=[paths[name] for name in PINS]
  # Explicit order: header prefix, config, packed, scales.
  inspect=json.loads(call("fp8-inspect",*args[:2]));assert inspect["tensor_roles"]==507 and inspect["quantized_projection_roles"]==196 and not inspect["full_source_verified"]
  packed=args[2].read_bytes();sc=args[3].read_bytes();expected=decode(1024,1024,packed,sc)
  receipt=json.loads(call("fp8-sample",*args,partial));assert not receipt["full_source_verified"] and not receipt["generation_qualified"]
  r["range_projection"]=check(partial,"blk.0.attn_k.weight",expected);assert r["range_projection"]["sha256"]==receipt["output_sha256"] and r["range_projection"]["fp32_sha256"]==receipt["float32_sha256"]
  r["header_roles"]=inspect["tensor_roles"];r["known_quantized_roles"]=196;save()
  call("fp8-sample",*args,partial,ok=False)
  bad=t/"bad";bad.write_bytes(bytes([packed[0]^1])+packed[1:]);refused=t/"no.gguf"
  call("fp8-sample",*args[:2],bad,args[3],refused,ok=False)
  call("fp8-inspect",bad,args[1],ok=False);call("llama-run-ids",partial,32,1,"scalar",9707,ok=False)
  assert not refused.exists() and sha(partial)==receipt["output_sha256"]
  # A private staged export must be read back, durable, and never replace
  # a preexisting destination or follow an alternate ancestor.
  assert (partial.stat().st_mode & 0o777)==0o600
  existing=t/"existing.gguf";existing.write_bytes(b"preserve exact previous file")
  call("fp8-sample",*args,existing,ok=False);assert existing.read_bytes()==b"preserve exact previous file"
  alias=t/"alias";alias.symlink_to(t,target_is_directory=True)
  call("fp8-sample",*args,alias/"alias-output.gguf",ok=False);assert not (t/"alias-output.gguf").exists()
  assert not list(t.glob("*.tmp*"))
  r["refusals"]=6;save()
  if a.full:
   full=a.full.resolve();assert full.stat().st_size==1062975744 and sha(full)==MODEL
   full_results=[]
   with full.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    assert mm[:8+n]==raw[:8+n]
    for path,role,cols,rows in [
      ("model.layers.0.self_attn.k_proj","blk.0.attn_k.weight",1024,1024),
      ("model.layers.27.mlp.down_proj","blk.27.ffn_down.weight",3072,1024)]:
     def get(key):
      x,y=h[f"{path}.{key}"]["data_offsets"];return mm[8+n+x:8+n+y]
     exp=decode(cols,rows,get("weight"),get("weight_scale_inv"))
     projection=t/"full.gguf"
     rec=json.loads(call("fp8-project",full,MODEL,args[1],role,projection));assert rec["full_source_verified"] and not rec["generation_qualified"]
     v=check(projection,role,exp);assert v["sha256"]==rec["sha256"];v["role"]=role;full_results.append(v);projection.unlink()
   assert sha(full)==MODEL;r["full_source_verified"]=True;r["full_source_projections"]=full_results;save()
  assert all((p.stat().st_size,sha(p))==PINS[n] for n,p in paths.items());r["originals_unchanged"]=True;save()
 print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
