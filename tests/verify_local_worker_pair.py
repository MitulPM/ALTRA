#!/usr/bin/env python3
"""Actual Linux local inherited-pipe worker process pair, no remote peers."""
import argparse, hashlib, json, os, subprocess, time
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(a):
 assert sha(a.model)==SHA
 b=sha(a.binary);r=dict(schema=1,kind="actual-local-worker-pair",binary_sha256=b,model_sha256=SHA,qualified=False,refusals=[])
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 def cmd(*x):return [str(a.binary),*map(str,x)]
 def cli(prompt):
  p=subprocess.run(cmd("generate","--model",a.model,"--sha256",SHA,"--max-tokens",8,"--context",128,"--threads",1,"--mode","scalar","--output","json","--ids",*prompt),capture_output=True,timeout=30)
  assert p.returncode==0,p.stderr[-500:]
  v=json.loads(p.stdout);return {k:v[k] for k in ("token_ids","finish_reason")}
 ids1=[1,9038,2501];ids2=[1,263,931,29892];steps=8;cap=1024**3
 expected=[cli(ids1),cli(ids2)]
 args=[str(a.model),SHA,b,30000,cap,steps,len(ids1),*ids1,len(ids2),*ids2]
 save()
 begin=time.monotonic()
 p=subprocess.Popen(cmd("local-worker-pair",*args),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 seen=set();maximum=0
 try:
  while p.poll() is None:
   assert time.monotonic()-begin<35
   children=set()
   try:
    for tid in (Path("/proc")/str(p.pid)/"task").iterdir():
     try:children.update(int(i) for i in (tid/"children").read_text().split())
     except (FileNotFoundError,ProcessLookupError):pass
   except FileNotFoundError:pass
   maximum=max(maximum,len(children))
   for pid in children:
    try:assert os.path.samefile(f"/proc/{pid}/exe",a.binary);seen.add(pid)
    except (FileNotFoundError,ProcessLookupError):pass
   time.sleep(.001)
  out,err=p.communicate(timeout=2)
 finally:
  if p.poll() is None:p.kill();p.wait()
 assert p.returncode==0,(p.returncode,err[-500:])
 v=json.loads(out);assert v["model_sha256"]==SHA and v["build_sha256"]==b and v["owned_children_completed"]==2 and v["max_concurrent_children"]==1 and v["results"]==expected
 assert len(seen)==2 and maximum==1 and all(not Path(f"/proc/{pid}").exists() for pid in seen)
 assert not v["persistent_pool"] and not v["network_fallback"] and not v["partial_publication"]
 r.update(actual_completed_children=2,independent_observed_children=len(seen),independent_max_concurrent=maximum,independent_children_exited=True,native_results=v["results"],ordinary_results=expected,actual_receipt=v,elapsed_ms=(time.monotonic()-begin)*1000)
 save()
 for title,index,value in [("wrong-model-pin",1,"0"*64),("wrong-build-pin",2,"0"*64),("deadline",3,1),("admission-cap",4,1),("output bound",5,9),("first count",6,9),("invalid raw ID",7,32000)]:
  altered=args.copy();altered[index]=value
  p=subprocess.run(cmd("local-worker-pair",*altered),capture_output=True,timeout=35)
  assert p.returncode==2 and not p.stdout,(title,p.returncode,p.stdout[:100])
  r["refusals"].append(title);save()
 assert sha(a.model)==SHA and sha(a.binary)==b
 r.update(qualified=True,model_and_binary_unchanged=True,remote_rpc_qualified=False,concurrent_replica_qualified=False,active_request_cancel_qualified=False)
 save();print(json.dumps(r,sort_keys=True))
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for k in ("binary","model","output"):p.add_argument("--"+k,type=Path,required=True)
 run(p.parse_args())
