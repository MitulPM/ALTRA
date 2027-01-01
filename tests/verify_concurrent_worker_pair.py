#!/usr/bin/env python3
"""Exact ordinary native local worker pair, kernel process observation and cancellation.
--allow-hidden-proc records a held observer on constrained local hosts, never a
hosted acceptance pass without actual two-child identity and overlap.
"""
import argparse, hashlib, json, os, subprocess, tempfile, time
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(a):
 assert sha(a.model)==SHA
 b=sha(a.binary);r=dict(schema=1,kind="actual-concurrent-local-worker-pair",binary_sha256=b,model_sha256=SHA,qualified=False,refusals=[])
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 def cmd(*x):return [str(a.binary),*map(str,x)]
 def cli(prompt):
  p=subprocess.run(cmd("generate","--model",a.model,"--sha256",SHA,"--max-tokens",8,"--context",128,"--threads",1,"--mode","scalar","--output","json","--ids",*prompt),capture_output=True,timeout=30)
  assert p.returncode==0,p.stderr[-500:]
  v=json.loads(p.stdout);return {k:v[k] for k in ("token_ids","finish_reason")}
 ids1=[1,9038,2501];ids2=[1,263,931,29892];steps=8
 expected=[cli(ids1),cli(ids2)]
 args=[str(a.model),SHA,b,30000,1024**3,0,steps,len(ids1),*ids1,len(ids2),*ids2]
 save()
 def observe(arguments):
  begin=time.monotonic();p=subprocess.Popen(cmd("local-worker-pair-concurrent",*arguments),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  seen=set();maximum=0;observed=set()
  try:
   while p.poll() is None:
    assert time.monotonic()-begin<35
    children=set()
    try:
     for tid in (Path("/proc")/str(p.pid)/"task").iterdir():
      try:children.update(int(i) for i in (tid/"children").read_text().split())
      except (FileNotFoundError,ProcessLookupError):pass
    except FileNotFoundError:pass
    observed.update(children)
    matching=set()
    for pid in children:
     try:assert os.path.samefile(f"/proc/{pid}/exe",a.binary);seen.add(pid);matching.add(pid)
     except (FileNotFoundError,ProcessLookupError):pass
    maximum=max(maximum,len(matching))
    time.sleep(.001)
   out,err=p.communicate(timeout=2)
  finally:
   if p.poll() is None:p.kill();p.wait()
  gone=all(not Path(f"/proc/{pid}").exists() for pid in observed)
  return p.returncode,out,err,dict(independent_exact_children=len(seen),independent_observed_children=len(observed),independent_max_concurrent=maximum,independent_children_exited=gone if observed else None,elapsed_ms=(time.monotonic()-begin)*1000)
 code,out,err,obs=observe(args)
 assert code==0,(code,err[-500:])
 v=json.loads(out);assert v["model_sha256"]==SHA and v["build_sha256"]==b and v["owned_children_completed"]==2 and v["simultaneous_admission_slots"]==2 and v["results"]==expected
 assert not v["persistent_pool"] and not v["network_fallback"] and not v["partial_publication"] and v["queued_requests_max"]==2
 r.update(actual_receipt=v,ordinary_results=expected,successful_process_observation=obs,actual_outputs_match=True)
 save()
 # Cancellation begins while the exact two owned requests are active (the
 # native command begins its cancel clock after the second successful spawn).
 cancelled=args.copy();cancelled[5]=15
 c,co,ce,cobs=observe(cancelled)
 assert c==2 and not co,(c,co[:200],ce[-500:])
 r.update(cancel_exit=c,cancel_published_bytes=len(co),cancel_process_observation=cobs);save()
 # New ordinary complete request succeeds after the cancelled pair.
 c,out,err,recovery=observe(args);assert c==0 and json.loads(out)["results"]==expected
 r.update(recovery_output_exact=True,recovery_process_observation=recovery);save()
 for title,index,value in [("wrong-model-pin",1,"0"*64),("wrong-build-pin",2,"0"*64),("deadline",3,1),("aggregate-cap-minus-one",4,v["admission_required_bytes_total"]-1),("late-cancel",5,30000),("output-bound",6,9),("first-count",7,9),("raw-ID",8,32000)]:
  altered=args.copy();altered[index]=value
  p=subprocess.run(cmd("local-worker-pair-concurrent",*altered),capture_output=True,timeout=35);assert p.returncode==2 and not p.stdout,(title,p.returncode,p.stdout[:100])
  r["refusals"].append(title)
 for title,altered in [("third-request",args+[1,1]),("missing-second",args[:-1])]:
  p=subprocess.run(cmd("local-worker-pair-concurrent",*altered),capture_output=True,timeout=35);assert p.returncode==2 and not p.stdout,(title,p.returncode,p.stdout[:100])
  r["refusals"].append(title)
 with tempfile.TemporaryDirectory(prefix="altra-worker-identity-") as td:
  td=Path(td).resolve();link=td/"alias.gguf";link.symlink_to(a.model.resolve());bad=td/"counterfeit.gguf"
  # Actual same-length sparse counterfeit, no full-size allocation needed.
  with bad.open("wb") as f:f.truncate(a.model.stat().st_size)
  for title,path in [("symlink-model",link),("same-size-counterfeit",bad)]:
   altered=args.copy();altered[0]=str(path)
   p=subprocess.run(cmd("local-worker-pair-concurrent",*altered),capture_output=True,timeout=35);assert p.returncode==2 and not p.stdout,(title,p.returncode,p.stdout[:100])
   r["refusals"].append(title)
 assert sha(a.model)==SHA and sha(a.binary)==b
 def proof(s):return s["independent_exact_children"]==2 and s["independent_observed_children"]==2 and s["independent_max_concurrent"]==2 and s["independent_children_exited"] is True
 good=proof(obs) and proof(cobs) and proof(recovery)
 r.update(qualified=good,local_output_and_cancel_refusal_passed=True,independent_process_and_active_cancellation_qualified=good,independent_observer_held=not good,model_and_binary_unchanged=True,remote_rpc_qualified=False,persistent_pool_qualified=False)
 save();print(json.dumps(r,sort_keys=True))
 if not good and not a.allow_hidden_proc:raise SystemExit("held: two live exact child identities, active cancellation and reaping not independently proved")
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for k in ("binary","model","output"):p.add_argument("--"+k,type=Path,required=True)
 p.add_argument("--allow-hidden-proc",action="store_true")
 run(p.parse_args())
