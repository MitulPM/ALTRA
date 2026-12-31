#!/usr/bin/env python3
"""Actual pinned official GPTQ bounded source ranges / optional full artifact.

Independent exact integer/scale decode of complete selected F32 matrix.
No model inference, no generalized format or full source claim for ranges.
"""
import argparse,hashlib,json,mmap,os,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
PINS={"header-prefix.bin":(131072,"95fd18968ab5a15dcf5a25c8dc50fab4c8590a4d1cb7dfe89c049b3fa99c499d"),"config.json":(1258,"91e75496c27fe4281b892ef56467a7153b1e7c285651081466ff1e3c8fa431a5"),"k-packed-range.bin":(61376,"1d6d48b480e85f8b4e1d8928599426bc6224d74d51c10749368ad897722b423b"),"k-scale-range.bin":(1792,"f432eba4caa0a322b2a8a80000a9ecee1410a133b33de892dbbdd2f4eded7cc4")}
MODEL="44a35e86a46fe9735e3d8bc85a3c015a6d5d51dbf9917f907b18593dbe8bac3a"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def decode(cols,rows,g,q,z,s):
 g=np.frombuffer(g,"<i4");q=np.frombuffer(q,"<u4").reshape(cols//8,rows);z=np.frombuffer(z,"<u4")
 s=np.frombuffer(s,"<f2").reshape(cols//128,rows).astype(np.float32)
 assert np.array_equal(g,np.arange(cols)//128) and np.all(z==0x77777777) and (s>0).all() and np.isfinite(s).all()
 words=q[np.arange(cols)//8,:];shifts=(np.arange(cols,dtype=np.uint32)%8*4)[:,None]
 v=((words>>shifts)&15).astype(np.int32)-8
 return np.ascontiguousarray((v.astype(np.float32)*s[g,:]).T,dtype="<f4")
def main():
 p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--source-dir",type=Path,required=True);p.add_argument("--full",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 b=a.binary.resolve();d=a.source_dir.resolve();paths={n:d/n for n in PINS}
 for n,p in paths.items():assert (p.stat().st_size,sha(p))==PINS[n]
 raw=paths["header-prefix.bin"].read_bytes();n=struct.unpack_from("<Q",raw)[0];assert n==86048
 h=json.loads(raw[8:8+n]);h.pop("__metadata__")
 assert len(h)==794
 r={"binary_sha256":sha(b),"publisher_revision":"c1da1a1c02295e216f275064b3df494628284359","publisher_lfs_sha256":MODEL,"range_pins":PINS,"full_source_verified":False,"generation_qualified":False}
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
 with tempfile.TemporaryDirectory(prefix="altra-gptq-proof-") as tmp:
  t=Path(tmp);partial=t/"sample.gguf";args=[paths[name] for name in PINS]
  # Explicit order: header prefix, config, packed, scales.
  inspect=json.loads(call("gptq-inspect",*args[:2]));assert inspect["tensor_roles"]==794 and inspect["quantized_projection_roles"]==168 and not inspect["full_source_verified"]
  packed=args[2].read_bytes();sc=args[3].read_bytes();expected=decode(896,128,packed[:3584],packed[3584:60928],packed[60928:],sc)
  receipt=json.loads(call("gptq-sample",*args,partial));assert not receipt["full_source_verified"] and not receipt["generation_qualified"]
  r["range_projection"]=check(partial,"blk.0.attn_k.weight",expected);assert r["range_projection"]["sha256"]==receipt["output_sha256"] and r["range_projection"]["fp32_sha256"]==receipt["float32_sha256"]
  r["header_roles"]=inspect["tensor_roles"];r["known_quantized_roles"]=168;save()
  call("gptq-sample",*args,partial,ok=False)
  bad=t/"bad";bad.write_bytes(bytes([packed[0]^1])+packed[1:]);refused=t/"no.gguf"
  call("gptq-sample",*args[:2],bad,args[3],refused,ok=False)
  call("gptq-inspect",bad,args[1],ok=False);call("llama-run-ids",partial,32,1,"scalar",9707,ok=False)
  assert not refused.exists() and sha(partial)==receipt["output_sha256"]
  # A private staged export must be read back, durable, and never replace
  # a preexisting destination or follow an alternate ancestor.
  assert (partial.stat().st_mode & 0o777)==0o600
  existing=t/"existing.gguf";existing.write_bytes(b"preserve exact previous file")
  call("gptq-sample",*args,existing,ok=False);assert existing.read_bytes()==b"preserve exact previous file"
  alias=t/"alias";alias.symlink_to(t,target_is_directory=True)
  call("gptq-sample",*args,alias/"alias-output.gguf",ok=False);assert not (t/"alias-output.gguf").exists()
  assert not list(t.glob("*.tmp*"))
  r["refusals"]=6;save()
  if a.full:
   full=a.full.resolve();assert full.stat().st_size==459383592 and sha(full)==MODEL
   full_results=[]
   with full.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    assert mm[:8+n]==raw[:8+n]
    for path,role,cols,rows in [
      ("model.layers.0.self_attn.k_proj","blk.0.attn_k.weight",896,128),
      ("model.layers.23.mlp.down_proj","blk.23.ffn_down.weight",4864,896)]:
     def get(key):
      x,y=h[f"{path}.{key}"]["data_offsets"];return mm[8+n+x:8+n+y]
     exp=decode(cols,rows,get("g_idx"),get("qweight"),get("qzeros"),get("scales"))
     projection=t/"full.gguf"
     rec=json.loads(call("gptq-project",full,MODEL,args[1],role,projection));assert rec["full_source_verified"] and not rec["generation_qualified"]
     v=check(projection,role,exp);assert v["sha256"]==rec["sha256"];v["role"]=role;full_results.append(v);projection.unlink()
   assert sha(full)==MODEL;r["full_source_verified"]=True;r["full_source_projections"]=full_results;save()
  assert all((p.stat().st_size,sha(p))==PINS[n] for n,p in paths.items());r["originals_unchanged"]=True;save()
 print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
