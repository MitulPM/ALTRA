#!/usr/bin/env python3
"""Exact pinned official real CPU static pair vs forced serial, short/long."""
import argparse,hashlib,json,pathlib,re,statistics,subprocess,time
SHA='3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20'
def digest(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def main():
 p=argparse.ArgumentParser()
 for v in ('altra','model','output'):p.add_argument('--'+v,type=pathlib.Path,required=True)
 a=p.parse_args();b=a.altra.resolve();m=a.model.resolve();assert not a.output.exists() and m.stat().st_size==8868428480 and digest(m)==SHA
 report={'binary_sha256':digest(b),'model_sha256':SHA,'scope':'full official model CPU-only static fixed schedule vs forced serial; same exact graph and audit hashing, no physical GPU/overlap or performance superiority claim','workloads':[],'passed':False}
 def save():a.output.write_text(json.dumps(report,indent=2)+'\n')
 save()
 for name,prompt,steps in [('short',[1],3),('long',[1,10]*8,8)]:
  row={'name':name,'prompt_ids':prompt,'max_output_tokens':steps,'runs':[]};report['workloads'].append(row)
  for workers in (1,2,2,1):
   start=time.monotonic()
   r=subprocess.run([str(b),'moe-run-mode',str(m),str(steps),'cache','--expert-cache','0','--prefetch','0','--expert-cpu-share','100','--ram-limit',str(1024**3),'--vram-limit','0','--fit','true','--load-mode','read','--placement','fixed','--overlap','false','--fallback','refuse','--audit-equivalence','1','--cpu-pair-workers',str(workers),'--ids',*map(str,prompt)],capture_output=True,text=True,timeout=900)
   entry={'workers':workers,'exit':r.returncode,'wall_seconds':time.monotonic()-start,'stderr':r.stderr,'stdout':r.stdout};row['runs'].append(entry);save()
   assert r.returncode==0,(name,workers,r.stderr[-2000:])
   ids=list(map(int,r.stdout.split()));assert ids and len(ids)<=steps
   def line(prefix):return next(x[len(prefix):] for x in r.stderr.splitlines() if x.startswith(prefix))
   static=json.loads(line('ALTRA static-cpu-policy '))
   timing=dict(x.split('=',1) for x in line('ALTRA expert-depth-timing ').split('; '))
   observed=dict(x.split('=',1) for x in line('ALTRA expert-observed ').split('; '))
   trace=[json.loads(x.removeprefix('ALTRA expert-step-proof ')) for x in r.stderr.splitlines() if x.startswith('ALTRA expert-step-proof ')]
   n=len(prompt)+len(ids);assert len(trace)==static['committed_positions']==n and static['policy_version']==1
   assert static['cpu_pair_workers']==workers and static['extra_workspace_reserved_bytes']==16*1024**2 and not static['physical_gpu'] and not static['fallback']
   if workers==1:assert static['policy']=='fixed-cpu-forced-serial-v1' and static['serial_projection_pairs']==132*n and static['parallel_projection_pairs']==static['actual_joined_partitions']==0
   else:assert static['policy']=='fixed-cpu-independent-pair-v1' and static['parallel_projection_pairs']==132*n and static['actual_joined_partitions']==264*n and static['serial_projection_pairs']==0 and static['sampled_threads']==2*n and static['unknown_threads']==0 and static['distinct_os_threads']>=2 and static['task_pool_width']>=2
   assert all(int(observed[k])==0 for k in ('gpu_pairs','prefetch_queued','prefetch_bytes','cache_reads','resident_cache_bytes'))
   assert int(observed['direct_reads'])==264*n
   for i,s in enumerate(trace):
    assert s['position']==i and s['token']==(prompt+ids)[i] and len(s['route_ids'])==88 and all(len(set(s['route_ids'][j:j+4]))==4 for j in range(0,88,4))
    for k in ('route_weights_f32le_sha256','hidden_f32le_sha256','keys_f32le_sha256','values_f32le_sha256','conv_f32le_sha256'):assert re.fullmatch('[0-9a-f]{64}',s[k])
    if s['logits_f32le_sha256'] is not None:assert re.fullmatch('[0-9a-f]{64}',s['logits_f32le_sha256'])
   assert int(timing['graph_elapsed_ns'])>0 and int(timing['actual_bytes'])>0 and int(timing['logical_bytes'])>0
   entry.update(ids=ids,static=static,timing=timing,observed=observed,trace=trace);save()
   print(json.dumps({'workload':name,'workers':workers,'positions':n,'graph_ns':timing['graph_elapsed_ns'],'ids':ids}),flush=True)
  ref=row['runs'][0]
  assert all(x['ids']==ref['ids'] and x['trace']==ref['trace'] and all(x['timing'][k]==ref['timing'][k] for k in ('actual_bytes','logical_bytes')) for x in row['runs'])
  row['exact_all_routes_weights_hidden_logits_raw_KV_conv_and_output']=True
  row['median_graph_ns']={n:statistics.median(int(x['timing']['graph_elapsed_ns']) for x in row['runs'] if x['workers']==n) for n in (1,2)}
  row['observed_ratio']=row['median_graph_ns'][1]/row['median_graph_ns'][2];save()
 assert digest(m)==SHA and digest(b)==report['binary_sha256'];report['passed']=True;save()
if __name__=='__main__':main()
