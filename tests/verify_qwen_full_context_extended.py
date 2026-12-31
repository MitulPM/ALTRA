#!/usr/bin/env python3
"""Separate explicit 45-minute full 8192 Qwen graph witness; preserves 30-minute original gate."""
import argparse, hashlib, json, pathlib, struct, subprocess, threading, time
from verify_context_range import shape,plan,QWEN
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('qwen',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.qwen.resolve()
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==QWEN
d=shape(m);assert d['layers']==24 and d['kv_heads']==2 and d['head_dim']==64
def run(*args,code=0):
 r=subprocess.Popen([str(b),*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 obs={'external_peak_rss_bytes':0,'external_rss_samples':0,'live_progress_samples':[]}
 done=threading.Event()
 def watcher():
  while not done.is_set():
   try:
    for line in pathlib.Path(f'/proc/{r.pid}/status').read_text().splitlines():
     z=line.split()
     if len(z)==3 and z[0] in ('VmRSS:','VmHWM:') and z[2]=='kB':
      obs['external_peak_rss_bytes']=max(obs['external_peak_rss_bytes'],int(z[1])*1024);obs['external_rss_samples']+=1
   except (FileNotFoundError,PermissionError,ProcessLookupError):pass
   done.wait(.02)
 th=threading.Thread(target=watcher,daemon=True);th.start();start=time.monotonic()
 # Drain both pipes concurrently; mirror only native actual committed
 # position diagnostics while preserving the original bytes/assertions.
 out_chunks=[];err_lines=[]
 def out_drain():
  while (chunk:=r.stdout.read(65536)):out_chunks.append(chunk)
 def err_drain():
  for line in r.stderr:
   err_lines.append(line)
   if line.startswith(b'ALTRA actual long Qwen graph positions '):
    obs['live_progress_samples'].append({'positions':int(line.split()[6].split(b'/')[0]),'observed_elapsed_seconds':time.monotonic()-start})
    print(line.decode().rstrip(),file=__import__('sys').stderr,flush=True)
 t_out=threading.Thread(target=out_drain,daemon=True);t_err=threading.Thread(target=err_drain,daemon=True)
 t_out.start();t_err.start()
 try:r.wait(timeout=2800)
 except subprocess.TimeoutExpired:r.kill();r.wait();raise
 finally:done.set();th.join();t_out.join();t_err.join()
 out=b''.join(out_chunks);err=b''.join(err_lines)
 obs['elapsed_seconds']=time.monotonic()-start
 assert r.returncode==code,(args[:9],r.returncode,out[:600],err[-2000:])
 if code:assert not out
 return out,err,obs
cap=8192;ids=([9707,11,12,358,151643,17,22]*((cap+6)//7))[:cap]
expected=plan(d,cap,'f32','f32');kv=expected[0];workspace=expected[3]+2*expected[1]+16*1024*1024;total=m.stat().st_size+workspace+256*1024*1024
cmd=['llama-context-range',m,QWEN,'original','f32','f32','execute-compat-full-extended']
raw,err,mem=run(*cmd,total,2700000,*ids);r=json.loads(raw)
assert r['kind']=='Qwen-actual-long-context-graph' and r['model_sha256']==QWEN and r['arithmetic']=='q8compat'
assert r['capacity']==cap and r['actual_graph_positions']==cap and r['full_requested_context_executed']
assert r['full_engine_8192_context_executed'] and not r['semantic_long_context_quality_claimed'] and not r['default_changed'] and not r['fallback']
perpos=[plan(d,i,'f32','f32')[0] for i in range(1,cap+1)]
assert r['actual_page_payload_bytes_by_position']==perpos and r['reserved_KV_payload_bytes']==kv and r['actual_two_live_payload_bytes']==2*kv
assert r['workspace_reserved_bytes']==workspace and r['actual_ready_lease_bytes']==m.stat().st_size+workspace and r['admitted_total_bytes']==total
positions=sorted({n for n in (1,15,16,17,31,32,33,63,64,65,127,128,129,255,256,257,511,512,513,1023,1024,1025,2047,2048,2049,4095,4096,4097,6143,6144,6145,cap-1,cap) if 1<=n<=cap})
rows=r['cache_checks'];assert [x['position'] for x in rows]==positions
assert r['cache_boundary_count']==len(positions) and r['populated_invalidations']==len(positions)-1
assert r['primary_full_head_positions']==len(positions) and r['primary_unused_head_skipped_positions']==cap-len(positions)
assert r['paired_no_head_checks']==3
for row in rows:
 n=row['position'];assert row['prefix_positions']==n-1 and row['wrong_model_dtype_mode_rope_refused_without_mutation'] and row['populated_prefix']==(n>1)
 for key in ('raw_payload','state','logits'):
  assert row[f'cached_{key}_sha256']==row[f'uninterrupted_{key}_sha256'] and len(row[f'cached_{key}_sha256'])==64
 if n-1 in positions:
  prior=rows[positions.index(n-1)]
  for k in ('raw_payload','state'):assert row[f'prefix_{k}_sha256']==prior[f'uninterrupted_{k}_sha256']
 prove=n in (17,4096,cap-1);assert row['paired_no_head_state_exact']==prove
 if prove:assert row['no_head_raw_payload_sha256']==row['uninterrupted_raw_payload_sha256'] and row['no_head_state_sha256']==row['uninterrupted_state_sha256']
 else:assert row['no_head_raw_payload_sha256'] is None and row['no_head_state_sha256'] is None
for key in ('raw_payload','state','logits'):assert r[f'last_{key}_sha256']==rows[-1][f'uninterrupted_{key}_sha256']
assert r['over_capacity_refused_without_mutation']
mm=r['observed_process_memory'];assert mm['scope']=='whole-process-not-KV-attribution'
for key in ('before_KV','both_final_caches','after_clone_release'):
 assert mm[key]['rss_bytes']>0 and mm[key]['peak_rss_bytes']>=mm[key]['rss_bytes']
assert mm['before_KV']['monotonic_ns']<=mm['both_final_caches']['monotonic_ns']<=mm['after_clone_release']['monotonic_ns']
assert mem['external_rss_samples']>0 and mem['external_peak_rss_bytes']>0
progress=[int(x.split()[6].split(b'/')[0]) for x in err.splitlines() if x.startswith(b'ALTRA actual long Qwen graph positions ')]
assert progress==list(range(512,cap,512)),progress
assert [x['positions'] for x in mem['live_progress_samples']]==progress
print(f'actual Qwen q8compat {cap} graph positions and {len(positions)} copied/full checkpoints in {mem["elapsed_seconds"]:.2f}s',file=__import__('sys').stderr,flush=True)
# Independent existing full-head scalar-compat scorer at actual 17-prefix.
# Pinned ordinary scorer text roundtrip is actually exact across the
# full vocabulary; preserve this observed guarantee in the regression.
scored,_,oracle_mem=run('llama-score-ids',m,cap,'q8compat',*ids[:17])
parts=[line.split() for line in scored.splitlines()]
assert len(parts)==151936 and all(int(x[0])==i for i,x in enumerate(parts))
vals=[float(x[1]) for x in parts]
ordinary_argmax=max(range(len(vals)),key=lambda i:(vals[i],-i))
roundtrip=hashlib.sha256(b''.join(struct.pack('<f',v) for v in vals)).hexdigest()
ref=rows[positions.index(17)]
assert ordinary_argmax==ref['argmax'] and roundtrip==ref['uninterrupted_logits_sha256']
oracle={'positions':17,'ordinary_full_head_argmax':ordinary_argmax,'ordinary_text_F32_roundtrip_sha256':roundtrip,'internal_full_logit_sha256':ref['uninterrupted_logits_sha256'],'text_roundtrip_bit_exact':roundtrip==ref['uninterrupted_logits_sha256'],'whole_process_observation':oracle_mem}
_,err,_=run(*cmd,total-1,2700000,*ids,code=2);assert b'before-model-content-io' in err
for options in (
 (total,0,*ids),
 (total,2700001,*ids),
 (total,2700000,*ids[:-1]),
 (total,2700000,*ids,1),
 (total,2700000,*ids[:-1],151936)):
 run(*cmd,*options,code=2)
run('llama-context-range',m,QWEN,'original','f16','f32','execute-compat-full-extended',total,2700000,*ids,code=2)
run('llama-context-range',m,'0'*64,'original','f32','f32','execute-compat-full-extended',total,2700000,*ids,code=2)
_,err,_=run('llama-context-range',m,QWEN,'original','f32','f32','execute-compat-full',total,1800001,*ids,code=2);assert b'30min' in err
_,err,_=run(*cmd,total,1,*ids,code=124);assert b'reason=deadline' in err
assert digest(m)==QWEN
print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':QWEN,'actual_qwen_long_graph':r,'external_observation':mem,'independent_ordinary_full_head_oracle':oracle,'actual_progress_positions':progress,'one_byte_under_cap_precontent_refusal':True,'invalid_controls_refused':8,'action':'execute-compat-full-extended','native_deadline_ms':2700000,'original_30min_max_refusal_verified':True,'actual_deadline_exit':124,'original_artifact_unchanged':True,'full_engine_8192_runtime_observed':True,'semantic_quality_claimed':False,'physical_KV_only_RSS_attribution':False}))
