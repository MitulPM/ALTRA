#!/usr/bin/env python3
"""Dense LFM actual recurrent-range proof; no default or semantic quality claim."""
import argparse, hashlib, json, pathlib, subprocess, threading, time
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('model',type=pathlib.Path);p.add_argument('--full-oracle',action='store_true');a=p.parse_args()
b=a.binary.resolve();m=a.model.resolve();sha='1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9'
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==sha and m.stat().st_size==2874779648
def run(*args,code=0):
 r=subprocess.Popen([str(b),*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 obs={'external_peak_rss_bytes':0,'external_rss_samples':0}
 done=threading.Event()
 def watcher():
  while not done.is_set():
   try:
    for line in pathlib.Path(f'/proc/{r.pid}/status').read_text().splitlines():
     z=line.split()
     if len(z)==3 and z[0] in ('VmRSS:','VmHWM:') and z[2]=='kB':
      obs['external_peak_rss_bytes']=max(obs['external_peak_rss_bytes'],int(z[1])*1024);obs['external_rss_samples']+=1
   except (FileNotFoundError,PermissionError,ProcessLookupError):pass
   done.wait(.05)
 th=threading.Thread(target=watcher,daemon=True);th.start();start=time.monotonic()
 try:out,err=r.communicate(timeout=700)
 except subprocess.TimeoutExpired:r.kill();r.communicate();raise
 finally:done.set();th.join()
 obs['elapsed_seconds']=time.monotonic()-start
 assert r.returncode==code,(args[:6],r.returncode,out[:400],err[-1800:])
 if code:assert not out
 return out,err,obs
ids=([124894]+[72,585,22,358,1278,2217,1]*19)[:128]
assert len(ids)==128
kv=lambda pos:((pos+15)//16)*8*512*16*8
conv=30*2*2048*4;scratch=30*2048*4;state=kv(128)+conv+scratch
workspace=256*1024**2+2*state+16*1024**2
total=m.stat().st_size+workspace+256*1024**2
args=['lfm-context-range',m,sha,total,600000,*ids]
raw,_,mem=run(*args);r=json.loads(raw)
assert r['kind']=='pinned-dense-recurrent-context-range' and r['artifact_sha256']==sha and r['arithmetic']=='compat-zen4-long'
assert r['capacity']==128 and r['actual_graph_positions']==128 and r['full_bounded_serial_context_executed']
assert r['actual_KV_page_payload_by_position']==[kv(i) for i in range(1,129)]
assert r['reserved_KV_payload_bytes']==kv(128) and r['actual_recurrent_payload_bytes']==conv and r['actual_transient_conv_scratch_bytes']==scratch
assert r['actual_state_payload_bytes']==state and r['actual_two_live_state_payload_bytes']==2*state
assert r['workspace_reserved_bytes']==workspace and r['actual_ready_lease_bytes']==m.stat().st_size+workspace and r['admitted_total_bytes']==total
rows=r['cache_checks'];positions=[1,15,16,17,31,32,33,63,64,65,127,128]
assert [x['position'] for x in rows]==positions and r['cache_boundary_count']==len(positions) and r['populated_invalidations']==len(positions)-1
for row in rows:
 n=row['position'];assert row['prefix_position']==n-1 and row['wrong_model_dtype_arithmetic_refused_without_mutation'] and row['populated_prefix']==(n>1)
 for key in ('authoritative','logits','raw_KV','recurrent'):
  assert row[f'cached_{key}_sha256']==row[f'uninterrupted_{key}_sha256'] and len(row[f'cached_{key}_sha256'])==64
 if n-1 in positions:
  prior=rows[positions.index(n-1)]
  for key in ('authoritative','raw_KV','recurrent'):
   assert row[f'prefix_{key}_sha256']==prior[f'uninterrupted_{key}_sha256']
assert len({row['uninterrupted_recurrent_sha256'] for row in rows})>1
for key in ('authoritative','logits','raw_KV','recurrent'):assert r[f'last_{key}_sha256']==rows[-1][f'uninterrupted_{key}_sha256']
assert r['over_capacity_and_shrink_refused_without_mutation'] and r['state_hash_excludes_transient_conv_scratch'] and not r['fallback']
assert not r['broader_LFM_or_ordinary_default_quality_claimed']
memory=r['observed_process_memory'];assert memory['scope']=='whole-process-not-KV-attribution'
for k in ('before_state','both_final_states','after_clone_release'):
 assert memory[k]['rss_bytes']>0 and memory[k]['peak_rss_bytes']>=memory[k]['rss_bytes']
assert memory['before_state']['monotonic_ns']<=memory['both_final_states']['monotonic_ns']<=memory['after_clone_release']['monotonic_ns']
assert mem['external_rss_samples']>0 and mem['external_peak_rss_bytes']>0
print(f'actual dense full128 range: {mem["elapsed_seconds"]:.2f}s, {len(positions)} raw/recurrence/logit cache boundaries',file=__import__('sys').stderr,flush=True)
# Existing unchanged serial route independently re-prefills actual 17 tokens
# across page boundary by default. Optional full128 oracle is more costly.
oracles=[]
for n in ([17,128] if a.full_oracle else [17]):
 o,_,omem=run('lfm-run-ids-zen4',m,sha,1,'json',*ids[:n]);o=json.loads(o)
 row=rows[positions.index(n)]
 assert o['first_logits_f32le_sha256']==row['uninterrupted_logits_sha256']
 assert hashlib.sha256(bytes.fromhex(o['first_logits_f32le_hex'])).hexdigest()==o['first_logits_f32le_sha256']
 assert o['generated_ids']==[row['argmax']]
 oracles.append({'positions':n,'sha256':o['first_logits_f32le_sha256'],'generated_id':o['generated_ids'][0],'whole_process_observation':omem})
# Pre-content budget and invalid profile refusal; no copy of large model.
_,err,_=run('lfm-context-range',m,sha,total-1,600000,*ids,code=2);assert b'before-model-content-io' in err
for wrong in [('0'*64,total,600000,1),(sha,total,600000,128000),(sha,total,0,1),(sha,total,600000,*([1]*129))]:
 run('lfm-context-range',m,*wrong,code=2)
_,err,_=run('lfm-context-range',m,sha,total,1,*ids[:17],code=124);assert b'reason=deadline' in err
assert digest(m)==sha
print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':sha,'actual_dense_recurrent_range':r,'external_observation':mem,'independent_existing_serial_oracles':oracles,'actual_deadline_exit':124,'one_byte_under_cap_precontent_refusal':True,'invalid_controls_refused':4,'original_model_unchanged':True,'ordinary_default_or_semantic_quality_claimed':False,'physical_KV_only_RSS_attribution':False}))
