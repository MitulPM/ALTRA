#!/usr/bin/env python3
"""Exact publisher-header sparse counterexample, never maps genuine weights."""
import argparse,hashlib,json,tempfile,subprocess,time
from pathlib import Path
H="bc31552ccfe5b7851b9982a8ef7b8ec61a3d41c986b79bf8286d172157437dd1"
SHA="bd944e5f1b3ad9b70dd9d00010a517059e19265671076b8b0a4a58d9491842bc"
SIZE=242043056
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def stamp(p):
 s=p.stat()
 return dict(size=s.st_size,allocated_bytes=s.st_blocks*512,inode=s.st_ino,mtime_ns=s.st_mtime_ns)
def main(a):
 header=a.header.read_bytes();assert len(header)==15536 and hashlib.sha256(header).hexdigest()==H
 binary_sha=sha(a.binary)
 assert binary_sha==a.binary_sha
 r=dict(schema=1,kind="actual-native-t5-sparse-counterfeit",binary_sha256=binary_sha,official_model_sha256=SHA,official_header_sha256=H,qualified=False,cases=[])
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 save()
 with tempfile.TemporaryDirectory(prefix="t5-sparse-qualification-") as td:
  fake=Path(td)/"counterfeit.safetensors"
  with fake.open("wb") as f:f.write(header);f.truncate(SIZE)
  before=stamp(fake);assert before["size"]==SIZE and before["allocated_bytes"]<1024*1024
  counter_sha=sha(fake);assert counter_sha!=SHA
  r.update(sparse_stat_before=before,counterfeit_sha256=counter_sha)
  def cmd(*args):
   t=time.monotonic()
   p=subprocess.run([str(a.binary),*map(str,args)],capture_output=True,timeout=180)
   return p,round(time.monotonic()-t,6)
  # Independent native structural inspection authenticates geometry only; it must
  # not claim trusted weights or actual inference from header and sparse extent.
  p,seconds=cmd("inspect-safetensors",fake)
  assert p.returncode==0,(p.returncode,p.stderr[:500])
  g=json.loads(p.stdout);assert g["status"]=="structurally-verified" and g["tensor_count"]==132 and g["data_offset"]==15536 and g["payload_bytes"]==SIZE-15536 and not g["trusted_provenance"] and not g["generation_supported"]
  assert all(t["dtype"]=="F32" for t in g["tensors"])
  r["structural_inspection"]=dict(exit=p.returncode,seconds=seconds,tensor_count=g["tensor_count"],payload_bytes=g["payload_bytes"],trusted_provenance=False,generation_supported=False,stdout_sha256=hashlib.sha256(p.stdout).hexdigest())
  p,seconds=cmd("doctor","--json")
  if p.returncode==0:
   d=json.loads(p.stdout)
   # Record only non-sensitive memory capacity observations, not host IDs.
   h=d.get("host",{})
   if isinstance(h,dict):r["available_ram_upper_bound_bytes"]=h.get("available_ram_upper_bound_bytes")
  save()
  for mode,ids in (("generate",[1,1,71]),("score",[1,1,71,0])):
   p,seconds=cmd("t5-raw",fake,SHA,mode,*ids)
   r["cases"].append(dict(mode=mode,exit=p.returncode,seconds=seconds,stdout_bytes=len(p.stdout),stderr_bytes=len(p.stderr),stderr_sha256=hashlib.sha256(p.stderr).hexdigest()))
   save()
   assert p.returncode==2 and not p.stdout,(mode,p.returncode,p.stdout[:100],p.stderr[:100])
  assert stamp(fake)==before and sha(fake)==counter_sha
  r["sparse_source_unchanged"]=True
 assert sha(a.binary)==binary_sha and sha(a.header)==H
 r.update(qualified=True,full_model_loaded=False,full_inference_qualified=False,disposable_counterfeit_removed=True)
 save();print(json.dumps(r,sort_keys=True))
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for k in ("binary","header","output"):p.add_argument("--"+k,type=Path,required=True)
 p.add_argument("--binary-sha",required=True)
 main(p.parse_args())
