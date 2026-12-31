#!/usr/bin/env python3
"""Actual same-arithmetic memory tune; reservation, not RSS or speed."""
import argparse, hashlib, json, pathlib, struct, subprocess, tempfile, sys
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('model',type=pathlib.Path);a=p.parse_args()
b=str(a.binary.resolve());m=str(a.model.resolve());sha='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def digest(path):return hashlib.file_digest(pathlib.Path(path).open('rb'),'sha256').hexdigest()
assert digest(m)==sha;binary_sha=digest(b)
def cli(*args,code=0):
 r=subprocess.run([b,*map(str,args)],capture_output=True,timeout=240)
 assert r.returncode==code,(args[0],r.returncode,r.stderr[-1400:],r.stdout[-1200:]);return r
def j(*args,code=0):return json.loads(cli(*args,code=code).stdout)
def tree(path):return {str(f.relative_to(path)):digest(f) for f in path.rglob('*') if f.is_file()}
def stage(name,**kw):print(json.dumps({'stage':name,**kw}),file=sys.stderr,flush=True)
with open(m,'rb') as f:
 def n(fmt):return struct.unpack('<'+fmt,f.read(struct.calcsize('<'+fmt)))[0]
 def string():return f.read(n('Q'))
 def val(t):
  if t==8:return string()
  if t==9:
   typ=n('I');ct=n('Q')
   for _ in range(ct):val(typ)
   return None
  return n({0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}[t])
 assert f.read(4)==b'GGUF';assert n('I')==3;n('Q');count=n('Q');meta={}
 for _ in range(count):
  k=string().decode();v=val(n('I'))
  if k.startswith('qwen2.'):meta[k]=v
layers=meta['qwen2.block_count'];embedding=meta['qwen2.embedding_length'];heads=meta['qwen2.attention.head_count'];kvheads=meta['qwen2.attention.head_count_kv'];ff=meta['qwen2.feed_forward_length'];vocab=151936
def independent_reservation(ctx):
 kv=((ctx+15)//16)*layers*kvheads*(embedding//heads)*16*8
 scratch=16*1024*1024+(embedding*20+ff*6+vocab*3+ctx*4)*8
 return kv,kv+scratch
with tempfile.TemporaryDirectory(prefix='altra-memory-tune-') as td:
 root=pathlib.Path(td);reg=root/'registry';profile=root/'qwen.altra-profile'
 profile.write_text('ALTRA_PROFILE_V1\nmode=q8zen4\nthreads=1\ncontext=512\nmax-tokens=1\n');profile.chmod(0o600)
 cli('profiles-init',reg);created=j('profiles-import',reg,'work',profile)['revision_sha256']
 bound=j('profiles-bind',reg,'work',created,m,sha,'batch')['revision_sha256']
 original=tree(reg);initial=j('profiles-show',reg,'work')['record']['profile'];assert 'context=512\n' in initial
 def unchanged():assert tree(reg)==original,'unexpected profile mutation'
 args=[reg,'work',bound,m,sha,128,3]
 plan=j('tune-memory-plan',*args);assert plan['plan']['base_context']==512 and plan['plan']['required_total_context']==128 and plan['plan']['candidate_context']==128
 assert plan['plan']['binary_sha256']==binary_sha and not plan['inference_run'] and not plan['profile_mutated'] and not plan['plan']['auto_apply'];unchanged()
 cert=root/'context.altra-memory-tune.json';r=cli('tune-memory-run',*args,cert);raw=cert.read_bytes();c=json.loads(raw)
 assert cert.stat().st_mode&0o777==0o600 and r.stdout==raw and c['plan']==plan['plan']
 assert c['all_paired_observations_repeatable'] and c['exact_initialized_state_logits_and_output'] and c['decision']=='verified-benefit'
 assert not c['rss_measured'] and not c['speed_claimed'] and not c['automatic_context_truncation'] and not c['whole_model_quality_certified']
 x,y=c['baseline'],c['candidate'];assert x['initialized_state_logits_sha256']==y['initialized_state_logits_sha256'] and x['output_sha256']==y['output_sha256']
 assert x['mapped_model_bytes']==y['mapped_model_bytes']==pathlib.Path(m).stat().st_size
 for ctx,o in [(512,x),(128,y)]:
  k,w=independent_reservation(ctx);assert o['kv_reserved_bytes']==k and o['workspace_reserved_bytes']==w
  assert o['actual_ready_lease_bytes']==w+o['mapped_model_bytes']
 assert x['allocated_kv_peak_payload_bytes']==y['allocated_kv_peak_payload_bytes']>0
 saving=x['workspace_reserved_bytes']-y['workspace_reserved_bytes'];assert saving>0 and c['workspace_reservation_reduction_bytes']==saving
 stage('actual_same_arithmetic_memory_benefit',base=x,candidate=y,reservation_reduction_bytes=saving,paired_trials=3)
 base_total=x['actual_ready_lease_bytes']+256*1024*1024
 candidate_total=y['actual_ready_lease_bytes']+256*1024*1024
 def pressure(intent,cap,free=1,temp=0,energy=0,ids=[9707],code=0):
  r=cli('pressure-run',cert,digest(cert),m,reg,'work',bound,intent,cap,free,120000,temp,energy,*ids,code=code)
  return [json.loads(q) for q in r.stdout.splitlines()]
 # Actual ordinary Qwen output at the original context.
 baseline=list(map(int,cli('generate','--model',m,'--sha256',sha,'--context',512,'--max-tokens',1,'--mode','q8zen4','--ids',9707).stdout.split()))
 high=pressure('batch',base_total);low=pressure('batch',candidate_total);interactive=pressure('interactive',base_total)
 assert all(v[1]['token_ids']==baseline for v in [high,low,interactive])
 assert high[0]['selected_context']==512 and not high[0]['downshift']
 assert low[0]['selected_context']==128 and low[0]['downshift'] and low[0]['base_rejected_reason']=='explicit-ram-cap'
 assert interactive[0]['selected_context']==128 and interactive[0]['downshift']
 assert high[1]['actual_ready_lease_bytes']-low[1]['actual_ready_lease_bytes']==saving
 assert low[1]['actual_allocated_kv_bytes']==high[1]['actual_allocated_kv_bytes'] and low[1]['reserved_kv_bytes']<high[1]['reserved_kv_bytes']
 for row in [high,low,interactive]:
  assert row[1]['max_tokens']==1 and row[1]['prompt_tokens']==1 and row[1]['gpu_allocated_bytes']==0 and not row[1]['context_truncated'] and not row[1]['os_power_changed']
  assert row[1]['energy_domain_delta_uj'] is None and not row[1]['rss_measured']
 assert not pressure('batch',candidate_total-1,code=2)
 assert not pressure('batch',base_total,free=1099511627776,code=2)
 assert not pressure('batch',base_total,ids=[9707]*128,code=2)
 thermal=pressure('batch',base_total,temp=1,code=2);assert not any(r['type']=='pressure_finish' for r in thermal)
 energy=pressure('batch',base_total,energy=1,code=2);assert not any(r['type']=='pressure_finish' for r in energy)
 unchanged()
 stage('actual_pressure_downshift_verified',base=high,downshift=low,interactive=interactive,finite_energy_and_thermal_refused=True)
 assert cli('tune-memory-compare',cert,digest(cert),m).stdout==raw
 cli('tune-memory-run',*args,cert,code=2);assert cert.read_bytes()==raw
 cli('tune-memory-plan',reg,'work',bound,m,sha,512,3,code=2)
 cli('tune-memory-plan',reg,'work',bound,m,sha,128,4,code=2)
 cli('tune-memory-plan',reg,'work',bound,m,sha,8,3,code=2)
 cli('tune-memory-apply',reg,'work',created,cert,digest(cert),m,code=2)
 cli('tune-memory-apply',reg,'work',bound,cert,'0'*64,m,code=2);unchanged()
 f=json.loads(raw);f['candidate']['workspace_reserved_bytes']-=1024;f['candidate']['actual_ready_lease_bytes']-=1024;f['workspace_reservation_reduction_bytes']+=1024
 forged=root/'forged.altra-memory-tune.json';forged.write_text(json.dumps(f,separators=(',',':'))+'\n');forged.chmod(0o600)
 assert j('tune-memory-compare',forged,digest(forged),m)['decision']=='verified-benefit'
 refusal=cli('tune-memory-apply',reg,'work',bound,forged,digest(forged),m,code=2)
 assert b'fresh exact observations differ' in refusal.stderr;unchanged()
 stage('forged_certificate_actual_requalification_refused')
 rev=j('tune-memory-apply',reg,'work',bound,cert,digest(cert),m)['revision_sha256'];assert rev!=bound
 current=j('profiles-show',reg,'work')['record']['profile'];assert current==initial.replace('context=512\n','context=128\n')
 baseline=cli('generate','--model',m,'--sha256',sha,'--context',512,'--max-tokens',1,'--threads',1,'--mode','q8zen4','--ids',9707).stdout
 output=cli('generate','--named-profile',reg,'work',rev,'--model',m,'--ids',9707).stdout
 assert output==baseline and output.strip()
 too=cli('generate','--named-profile',reg,'work',rev,'--model',m,'--ids',*([9707]*128),code=2);assert not too.stdout
 cli('tune-memory-apply',reg,'work',bound,cert,digest(cert),m,code=2)
 stage('actual_profile_apply_and_generation_verified',revision=rev,output=output.decode().strip(),oversized_request_refused=True)
 ret=j('tune-memory-rollback',reg,'work',rev,cert,digest(cert))['revision_sha256'];assert ret!=rev and ret!=bound
 assert j('profiles-show',reg,'work')['record']['profile']==initial
 assert cli('generate','--named-profile',reg,'work',ret,'--model',m,'--ids',9707).stdout==baseline
 cli('tune-memory-rollback',reg,'work',rev,cert,digest(cert),code=2)
 print(json.dumps({'status':'passed','binary_sha256':binary_sha,'exact_model_sha256':sha,'same_arithmetic':'q8zen4','actual_base_context':512,'explicit_required_context':128,'actual_ready_lease_reduction_bytes':saving,'actual_workspace_reservation_reduction_bytes':saving,'same_peak_allocated_kv_bytes':x['allocated_kv_peak_payload_bytes'],'rss_measured':False,'exact_initialized_state_logits_output':True,'actual_fresh_forgery_refused':True,'actual_apply':True,'actual_named_profile_generation':True,'oversized_request_refused':True,'actual_rollback':True,'original_profile_restored':True,'actual_generation_after_rollback':True,'actual_pressure_downshift':True,'actual_interactive_batch_selection':True,'real_usage_tiers':low[1],'budget_and_semantic_refusals':3,'physical_thermal_energy_no_success_claim':True}))
