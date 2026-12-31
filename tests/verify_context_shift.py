#!/usr/bin/env python3
"""Real Tiny explicit eviction/re-prefill and independent ordinary oracle."""
import argparse, hashlib, json, pathlib, struct, subprocess
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('model',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.model.resolve();sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==sha
def run(*args,code=0):
 r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120)
 assert r.returncode==code,(args[:8],r.returncode,r.stderr[-1800:],r.stdout[-1000:]);return r
def receipt(r):return json.loads(next(line.split(b'ALTRA context-shift-state ',1)[1] for line in r.stderr.splitlines() if b'ALTRA context-shift-state ' in line))
def ids_sha(ids):return hashlib.sha256(b'ALTRA-CONTEXT-SHIFT-IDS-U64-LE-V1'+struct.pack('<Q',len(ids))+b''.join(struct.pack('<Q',x) for x in ids)).hexdigest()
base=['--model',m,'--sha256',sha,'--mode','scalar','--threads',1]
def one(ids):return int(run('generate',*base,'--context',128,'--max-tokens',1,'--ids',*ids).stdout.strip())
def snapshot(ids):return json.loads(run('debug-snapshot',m,sha,1,'scalar',*ids).stdout)['witness']
prompt=[1,9038,2501,306,471]
window,keep,drop,steps=6,1,2,12
options=['--context',window,'--max-tokens',steps,'--context-shift','true','--context-keep',keep,'--context-shift-drop',drop]
# No dependence on the new shift engine: reconstruct the precise retained
# history independently and ask ordinary unshifted CLI for each next ID.
history=prompt.copy();out=[];events=[]
for i in range(steps):
 token=one(history);out.append(token)
 if token==2 or i+1==steps:break
 if len(history)==window:
  prior=history.copy();s0=snapshot(prior);history=history[:keep]+history[keep+drop:];sr=snapshot(history)
  events.append({'type':'context_shift','after_output_count':len(out),'prior_positions':len(prior),'retained_positions':len(history),'anchored_prefix_tokens':keep,'evicted_tokens':drop,'replayed_tokens':len(history),'retained_positions_reset':True,'prior_ids_sha256':ids_sha(prior),'retained_ids_sha256':ids_sha(history),'prior_state_sha256':s0['prefill_state_sha256'],'prior_logits_sha256':s0['prefill_logits_sha256'],'replayed_state_sha256':sr['prefill_state_sha256'],'replayed_logits_sha256':sr['prefill_logits_sha256'],'anchor_preserved':True})
 history.append(token)
assert len(events)>=2,('not enough actual shifts',out)
r=run('generate',*base,*options,'--ids',*prompt);rr=receipt(r)
assert list(map(int,r.stdout.split()))==out and rr['events']==events,(out,rr['events'],events)
assert rr['window_tokens']==window and rr['anchored_prefix_tokens']==keep and rr['anchor_sha256']==ids_sha(prompt[:keep])
assert rr['evicted_tokens']==len(events)*drop and rr['replayed_tokens']==sum(e['replayed_tokens'] for e in events) and rr['final_context_positions']==len(history)
assert rr['final_context_ids_sha256']==ids_sha(history) and not rr['full_context_equivalence_claimed'] and rr['lossy_history_explicitly_authorized'] and rr['position_policy']=='recomputed-from-zero'
assert rr['actual_ready_lease_bytes']+256*1024*1024==rr['admitted_total_bytes'] and not rr['persistent_cache'] and not rr['fallback']
trace=run('generate',*base,*options,'--trace','true','--ids',*prompt)
stream=[json.loads(x) for x in trace.stdout.splitlines()]
assert stream[:-1]==events and stream[-1]['token_ids']==out and receipt(trace)==rr
# With enough window no eviction; exact ordinary output still preserved.
no_options=['--context',32,'--max-tokens',3,'--context-shift','true','--context-keep',1,'--context-shift-drop',2]
plain=run('generate',*base,'--context',32,'--max-tokens',3,'--ids',*prompt)
none=run('generate',*base,*no_options,'--ids',*prompt)
assert list(map(int,plain.stdout.split()))==list(map(int,none.stdout.split())) and receipt(none)['shift_count']==0
# Existing generation and disabled shift continue to reject a request that
# cannot fit the complete context, no implicit or silent history eviction.
assert not run('generate',*base,'--context',window,'--max-tokens',steps,'--ids',*prompt,code=2).stdout
assert not run('generate',*base,'--context',window,'--max-tokens',steps,'--context-shift','false','--ids',*prompt,code=2).stdout
cap=rr['admitted_total_bytes']
bad=run('generate',*base,*options,'--ram-limit',cap-1,'--ids',*prompt,code=2)
assert not bad.stdout and b'before-model-content-io' in bad.stderr
assert receipt(run('generate',*base,*options,'--ram-limit',cap,'--ids',*prompt))==rr
negative=[
 ['--context-shift','true'],
 ['--context-shift','true','--context-keep',1],
 ['--context-shift','true','--context-shift-drop',2],
 ['--context-shift','true','--context-keep',6,'--context-shift-drop',1],
 ['--context-shift','true','--context-keep',1,'--context-shift-drop',0],
 ['--context-shift','true','--context-keep',2,'--context-shift-drop',4],
 ['--context-shift','false','--context-keep',1],
 ['--context-keep',1],
 ['--context-shift','true','--context-keep',1,'--context-shift-drop',2,'--batch-size',2],
 ['--context-shift','true','--context-keep',1,'--context-shift-drop',2,'--spec-type','lookup','--draft-depth',2],
 ['--context-shift','true','--context-keep',1,'--context-shift-drop',2,'--strict','false','--kv-type-k','f16'],
 ['--context-shift','true','--context-keep',1,'--context-shift-drop',2,'--context-keep',0],
]
for n in negative:
 bad=run('generate',*base,'--context',window,'--max-tokens',steps,*n,'--ids',*prompt,code=2)
 assert not bad.stdout and b'ALTRA context-shift-state ' not in bad.stderr
bad=run('generate',*base,*options,'--deadline',1,'--trace','true','--ids',*prompt,code=124)
assert not bad.stdout and b'reason=deadline' in bad.stderr and b'ALTRA context-shift-state ' not in bad.stderr
assert digest(m)==sha
print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':sha,'actual_output_ids':out,'independent_ordinary_every_token_and_replay_state_exact':True,'actual_shift_receipt':rr,'trace_buffered_exact':True,'no_shift_parity':True,'disabled_context_overflow_refused':2,'invalid_controls_refused':len(negative),'cap_minus_one_precontent_refusal':True,'actual_deadline_exit':124,'source_unchanged':True,'full_context_quality_claimed':False}))
