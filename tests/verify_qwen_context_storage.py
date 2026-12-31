#!/usr/bin/env python3
"""Actual Qwen graph seed rows, full allocated storage/copy; not long inference."""
import argparse, hashlib, json, pathlib, subprocess, threading, time
from verify_context_range import shape,plan,QWEN
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('qwen',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.qwen.resolve()
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==QWEN
dims=shape(m);assert dims['layers']==24 and dims['kv_heads']==2 and dims['head_dim']==64
def run(*args,code=0):
 r=subprocess.Popen([str(b),*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 obs={'external_peak_rss_bytes':0,'external_rss_samples':0}
 done=threading.Event()
 def watcher():
  while not done.is_set():
   try:
    ls=pathlib.Path(f'/proc/{r.pid}/status').read_text().splitlines()
    for line in ls:
     parts=line.split()
     if len(parts)==3 and parts[0] in ('VmRSS:','VmHWM:') and parts[2]=='kB':
      obs['external_peak_rss_bytes']=max(obs['external_peak_rss_bytes'],int(parts[1])*1024);obs['external_rss_samples']+=1
   except (FileNotFoundError,PermissionError,ProcessLookupError):pass
   done.wait(.01)
 th=threading.Thread(target=watcher,daemon=True);th.start();start=time.monotonic()
 try:out,err=r.communicate(timeout=180)
 except subprocess.TimeoutExpired:r.kill();r.communicate();raise
 finally:done.set();th.join()
 obs['elapsed_seconds']=time.monotonic()-start
 assert r.returncode==code,(args[:10],r.returncode,out[:600],err[-1400:])
 if code:assert not out
 return out,err,obs
seed=[9707,11,12]
oracle=int(run('generate','--model',m,'--sha256',QWEN,'--context',128,'--max-tokens',1,'--mode','q8zen4','--threads',1,'--ids',*seed)[0].strip())
cmd=['llama-context-range',m,QWEN,'original','f32','f32','storage']
results=[]
for cap in (33,8192):
 perpage=24*128*16*8;pages=(cap+15)//16;each=pages*perpage
 expected=plan(dims,cap,'f32','f32');workspace=expected[3]+2*expected[1]+16*1024*1024
 total=m.stat().st_size+workspace+256*1024*1024
 raw,_,mem=run(*cmd,cap,total,*seed);r=json.loads(raw)
 assert r['kind']=='Qwen-context-storage-only' and r['model_sha256']==QWEN
 assert r['actual_seed_graph_positions']==len(seed) and r['seed_graph_last_argmax']==oracle and r['seed_graph_unchanged']
 assert r['actual_storage_positions_written']==cap and r['requested_storage_capacity']==cap and r['actual_page_count']==pages
 assert r['actual_page_payload_boundaries']==[i*perpage for i in range(1,pages+1)]
 assert r['expected_raw_payload_sha256']==r['actual_raw_payload_sha256']==r['copied_raw_payload_sha256'] and len(r['copied_raw_payload_sha256'])==64
 assert set(r['high_boundary_positions_verified_all_layers'])=={0,len(seed)-1,15,16,cap-2,cap-1}
 assert r['actual_single_store_payload_bytes']==each and r['actual_two_stores_payload_bytes']==2*each and r['actual_seed_payload_bytes']==perpage
 assert r['workspace_reserved_bytes']==workspace and r['actual_ready_lease_bytes']==workspace+m.stat().st_size and r['admitted_total_bytes']==total
 assert r['wrong_dtype_and_overcapacity_refused_without_mutation'] and not r['full_context_graph_executed'] and not r['semantic_long_context_quality_claimed']
 assert r['data_source']=='actual-seed-graph-rows-repeated-into-storage' and not r['disk_cache_written'] and not r['fallback']
 for key in ('before_seed','two_full_stores','after_checks'):
  s=r['observed_process_memory'][key];assert s['rss_bytes']>0 and s['peak_rss_bytes']>=s['rss_bytes']
 assert r['observed_process_memory']['scope']=='whole-process-not-KV-attribution'
 assert mem['external_rss_samples']>0 and mem['external_peak_rss_bytes']>0
 assert r['observed_process_memory']['before_seed']['monotonic_ns']<=r['observed_process_memory']['two_full_stores']['monotonic_ns']<=r['observed_process_memory']['after_checks']['monotonic_ns']
 results.append({'native':r,'external':mem})
 print(f'actual storage {cap}: {each} bytes each, {pages} pages, seed graph {len(seed)} positions; {mem["elapsed_seconds"]:.3f}s',file=__import__('sys').stderr,flush=True)
 # Actual one byte under required pre-content admission must refuse.
 _,err,_=run(*cmd,cap,total-1,*seed,code=2);assert b'before-model-content-io' in err
for args in ((8193,2**63,*seed),(16,2**63,*seed),(8192,0,*seed),(8192,2**63,151936),(8192,2**63,*([1]*17))):
 run(*cmd,*args,code=2)
run('llama-context-range',m,'0'*64,'original','f32','f32','storage',8192,2**63,*seed,code=2)
run('llama-context-range',m,QWEN,'original','f16','f32','storage',8192,2**63,*seed,code=2)
assert digest(m)==QWEN
print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':QWEN,'actual_results':results,'independent_seed_argmax':oracle,'full_Qwen_8192_storage_allocation_observed':True,'full_Qwen_8192_graph_observed':False,'two_precontent_cap_refusals':2,'invalid_controls_refused':7,'original_model_unchanged':True,'physical_KV_only_RSS_attribution':False,'semantic_quality_claimed':False}))
