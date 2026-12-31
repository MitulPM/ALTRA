#!/usr/bin/env python3
"""Real Tiny CLI probes: actual grouped packed prefill, bit-exact state/logits."""
import argparse, hashlib, json, pathlib, subprocess
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('model',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.model.resolve();sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==sha
def run(*args,code=0):
 r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120)
 assert r.returncode==code,(args[:6],r.returncode,r.stderr[-1500:],r.stdout[-1500:]);return r
def receipt(r,which=b'ALTRA batch-state '):
 return json.loads(next(line.split(which,1)[1] for line in r.stderr.splitlines() if which in line))
base=['--model',m,'--sha256',sha,'--context',128,'--max-tokens',3,'--mode','scalar','--threads',1]
ids=[1,9038,2501,306,471,263,29892,727,471]
prompt=['--ids',*ids]
ordinary=run('generate',*base,*prompt).stdout
oracle=json.loads(run('debug-snapshot',m,sha,3,'scalar',*ids).stdout)['witness']
keys=['prefill_state_sha256','prefill_logits_sha256','final_state_sha256','final_logits_sha256','final_position']
results={}
for name,flags,logical,physical in [
 ('unit',['--batch-size',1,'--ubatch-size',1],[1]*9,[1]*9),
 ('tile-four',['--batch-size',8,'--ubatch-size',4],[8,1],[4,4,1]),
 ('tile-mixed',['--batch-size',5,'--ubatch-size',3],[5,4],[3,2,3,1]),
 ('implicit-ubatch',['--batch-size',16],[9],[9]),
 ('physical-one',['--batch-size',4,'--ubatch-size',1],[4,4,1],[1]*9)]:
 r=run('generate',*base,*flags,*prompt);rr=receipt(r);opt=receipt(r,b'ALTRA optimization-state ')
 assert list(map(int,r.stdout.split()))==list(map(int,ordinary.split())) and rr['logical_batches']==logical and rr['physical_microbatches']==physical
 assert opt['batch_size']==int(flags[1]) and opt['ubatch_size']==(int(flags[3]) if len(flags)==4 else int(flags[1]))
 assert rr['grouped_prefill_tokens']==sum(n for n in physical if n>1) and rr['complete_four_token_tile_groups_per_projection']==sum(n//4 for n in physical)
 assert all(rr[k]==oracle[k] for k in keys),(name,{k:(rr[k],oracle[k]) for k in keys if rr[k]!=oracle[k]})
 assert rr['prompt_tokens']==len(ids) and rr['no_truncation'] and rr['no_fallback'] and not rr['speed_claimed']
 assert rr['model_sha256']==sha and rr['actual_ready_lease_bytes']+256*1024*1024==rr['admitted_total_bytes']
 results[name]=rr
assert results['tile-four']['complete_four_token_tile_groups_per_projection']==2
cap=results['tile-four']['admitted_total_bytes']
assert cap>results['unit']['admitted_total_bytes']
assert results['tile-four']['batch_extra_workspace_bytes']==cap-results['unit']['admitted_total_bytes']
assert list(map(int,run('generate',*base,'--batch-size',8,'--ubatch-size',4,'--ram-limit',cap,*prompt).stdout.split()))==list(map(int,ordinary.split()))
bad=run('generate',*base,'--batch-size',8,'--ubatch-size',4,'--ram-limit',cap-1,*prompt,code=2)
assert not bad.stdout and b'before-model-content-io' in bad.stderr
for flags in [
 ['--batch-size',0],['--batch-size',17],['--ubatch-size',2],['--batch-size',2,'--ubatch-size',3],
 ['--batch-size',8,'--spec-type','lookup','--draft-depth',2],['--batch-size',4,'--strict','false','--kv-type-k','f16'],
 ['--batch-size',4,'--batch-size',2],['--batch-size',4,'--flash-attn','true'],['--batch-size',4,'--context-shift','true']]:
 assert not run('generate',*base,*flags,*prompt,code=2).stdout
bad=run('generate',*base,'--batch-size',4,'--deadline',1,*prompt,code=124)
assert not bad.stdout and b'reason=deadline' in bad.stderr and b'ALTRA batch-state ' not in bad.stderr
assert digest(m)==sha
print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':sha,'ordinary_output_ids':list(map(int,ordinary.split())),'independent_serial_snapshot_exact':True,'cases':results,'one_byte_under_cap_precontent_refused':True,'invalid_or_incompatible_refusals':9,'actual_deadline_exit':124,'model_unchanged':True,'speed_claimed':False}))
