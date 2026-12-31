#!/usr/bin/env python3
"""Actual full Tiny typed range, real Qwen extension and raw KV/invalidation proof."""
import argparse, hashlib, itertools, json, pathlib, subprocess, tempfile, threading, time, shutil
from verify_context_range import shape, plan, TINY, QWEN
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('tiny',type=pathlib.Path);p.add_argument('qwen',type=pathlib.Path);p.add_argument('--raw-dir',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();tiny=a.tiny.resolve();qwen=a.qwen.resolve()
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(tiny)==TINY and digest(qwen)==QWEN
if a.raw_dir:a.raw_dir.mkdir(parents=True,exist_ok=True)
def invoke(*args,ok=True):
 r=subprocess.Popen([str(b),*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 obs={'external_peak_rss_bytes':0,'external_rss_samples':0}
 done=threading.Event()
 def watcher():
  while not done.is_set():
   try:
    lines=pathlib.Path(f'/proc/{r.pid}/status').read_text().splitlines()
    vals={parts[0]:int(parts[1])*1024 for line in lines if (parts:=line.split()) and parts[0] in ('VmRSS:','VmHWM:') and len(parts)==3 and parts[2]=='kB'}
    if vals:
     obs['external_peak_rss_bytes']=max(obs['external_peak_rss_bytes'],vals.get('VmRSS:',0),vals.get('VmHWM:',0));obs['external_rss_samples']+=1
   except (FileNotFoundError,PermissionError,ProcessLookupError):pass
   done.wait(.01)
 t=threading.Thread(target=watcher,daemon=True);t.start()
 try:out,err=r.communicate(timeout=600)
 except subprocess.TimeoutExpired:r.kill();r.communicate();raise
 finally:done.set();t.join()
 assert (r.returncode==0)==ok,(args[:7],r.returncode,out[:400],err[-1400:])
 if not ok:assert not out
 return out,obs
def verify(model,sha,k,v,cap,ids):
 dims=shape(model);out,mem=invoke('llama-context-range',model,sha,'original',k,v,'execute',*ids)
 r=json.loads(out)
 if a.raw_dir:(a.raw_dir/f'{model.stem}-{k}-{v}-{cap}.json').write_text(json.dumps(r,indent=2))
 exp=plan(dims,cap,k,v);perpos=[plan(dims,c,k,v)[0] for c in range(1,cap+1)]
 assert r['capacity']==cap and r['committed_positions']==cap and r['full_requested_context_executed']
 assert r['model_sha256']==sha and r['K_dtype']==k and r['V_dtype']==v
 assert r['reserved_kv_payload_bytes']==exp[0] and r['f32_reference_reserved_bytes']==exp[1]
 assert r['actual_page_payload_bytes_by_position']==perpos and r['actual_live_pair_payload_bytes']==2*perpos[-1]
 assert r['actual_ready_lease_bytes']==model.stat().st_size+r['workspace_reserved_bytes']
 assert r['workspace_reserved_bytes']>=exp[3]+2*exp[1]+16*1024*1024
 rows=r['cache_boundary_checks'];positions=[x['position'] for x in rows]
 expected=sorted({n for n in (1,15,16,17,31,32,33,63,64,65,127,128,129,255,256,257,511,512,513,cap-1,cap) if 1<=n<=cap})
 assert positions==expected and r['cache_boundary_count']==len(expected)
 assert r['populated_prefix_invalidations']==sum(n>1 for n in expected)
 assert r['raw_cache_payload_exact'] and all(r[x] for x in ['changed_model_refused','changed_K_and_V_dtype_refused','changed_rope_refused','over_capacity_refused_without_mutation'])
 for row in rows:
  n=row['position'];assert row['copied_prefix_positions']==n-1 and row['actual_allocated_kv_payload_bytes']==perpos[n-1]
  assert row['wrong_model_dtype_rope_refused_without_mutation'] and row['populated_prefix_invalidation']==(n>1)
  for key in ('state','logits','raw_payload'):
   assert row[f'cached_{key}_sha256']==row[f'uninterrupted_{key}_sha256'] and len(row[f'cached_{key}_sha256'])==64
  if n-1 in positions:
   prior=rows[positions.index(n-1)]
   assert row['raw_prefix_payload_sha256']==prior['uninterrupted_raw_payload_sha256'] and row['prefix_sha256']==prior['uninterrupted_state_sha256']
 assert rows[-1]['uninterrupted_raw_payload_sha256']==r['last_raw_payload_sha256']
 assert r['physical_rss_measured'] and not r['semantic_long_context_quality_verified']
 mm=r['observed_process_memory'];assert mm['scope']=='whole-process-not-KV-attribution'
 for key in ('before_KV','both_final_caches','after_clone_release'):
  assert mm[key]['rss_bytes']>0 and mm[key]['peak_rss_bytes']>=mm[key]['rss_bytes']
 assert mm['before_KV']['monotonic_ns']<=mm['both_final_caches']['monotonic_ns']<=mm['after_clone_release']['monotonic_ns']
 assert mem['external_rss_samples']>0 and mem['external_peak_rss_bytes']>0
 return dict(sha=sha,layout=[k,v],actual_graph_positions=cap,full_engine_context=cap==min(8192,dims['model_context']),raw_payload_sha256=r['last_raw_payload_sha256'],last_argmax=r['last_argmax'],actual_KV_payload=exp[0],actual_two_live_payloads=r['actual_live_pair_payload_bytes'],cache_boundary_count=len(rows),populated_invalidations=r['populated_prefix_invalidations'],all_exact=True,observed_process_memory=mm,external_observation=mem)
results=[]
for k,v in itertools.product(('f32','f16','bf16'),repeat=2):
 ids=([1,306,1724,9038,471]*26)[:128]
 r=verify(tiny,TINY,k,v,128,ids);results.append(r)
 print(f'actual Tiny {k}/{v} full128 passed, {r["cache_boundary_count"]} cache checks',file=__import__('sys').stderr,flush=True)
# Actual Qwen at four page transitions. Full 8192 graph is not claimed.
qcap=65
r=verify(qwen,QWEN,'f32','f32',qcap,([9707,11,12]*22)[:qcap]);results.append(r)
print('actual Qwen 65 positions passed',file=__import__('sys').stderr,flush=True)
with tempfile.TemporaryDirectory(prefix='altra-cache-change-') as td:
 changed=pathlib.Path(td)/'different.gguf'
 shutil.copyfile(tiny,changed)
 with changed.open('r+b') as f:
  f.seek(-1,2);raw=f.read(1);f.seek(-1,2);f.write(bytes([raw[0]^1]))
 new_sha=digest(changed);assert new_sha!=TINY and changed.stat().st_size==tiny.stat().st_size
 invoke('llama-context-range',changed,TINY,'original','f32','f32','execute',1,ok=False)
 invoke('llama-context-range',changed,new_sha,'original','f32','f32','execute',1,ok=False)
 assert digest(changed)==new_sha
assert digest(tiny)==TINY and digest(qwen)==QWEN
assert len({x['raw_payload_sha256'] for x in results[:-1]})==9
print(json.dumps(dict(status='passed',binary_sha256=digest(b),actual_runs=results,all_nine_Tiny_full_context_layouts=True,actual_Tiny_context_positions=sum(x['actual_graph_positions'] for x in results[:-1]),actual_Qwen_context_positions=qcap,all_raw_cache_payloads_exact=True,populated_invalidations=sum(x['populated_invalidations'] for x in results),actual_cache_boundaries=sum(x['cache_boundary_count'] for x in results),actual_changed_model_artifact_refused=True,physical_process_RSS_observed=True,physical_KV_only_RSS_attribution=False,full_Qwen_8192_graph_observed=False,dense_recurrent_full_range_observed=False,original_artifacts_unchanged=True,semantic_quality_claimed=False)))
