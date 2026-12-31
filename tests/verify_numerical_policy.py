import argparse,hashlib,json,pathlib,subprocess
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('tiny',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.tiny.resolve();sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==sha
def cli(*args,code=0):
 r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120)
 assert r.returncode==code,(args[:8],r.returncode,r.stderr[-1000:],r.stdout[-1000:]);return r
def run(policy,mode,k,v,cal,le,ke,code=0,model=m):
 return json.loads(cli('numerical-generate',model,sha,128,3,policy,mode,k,v,cal,le,ke,1,9038,2501,code=code).stdout)
ordinary=json.loads(cli('llama-kv-run-ids',m,sha,128,3,'f32','f32',1,9038,2501).stdout)['token_ids']
off=run('strict','scalar','f32','f32','off',0,0);assert off['token_ids']==ordinary and not off['evaluation_performed'] and off['exact_state_logits'] is None
strict=run('strict','scalar','f32','f32','manual',0,0);assert strict['token_ids']==ordinary and strict['exact_state_logits'] and strict['candidate_qualified'] and strict['evaluated_positions']==6
strict2=run('strict','scalar','f32','f32','manual',0,0);assert strict2==strict
reject=run('strict','scalar','f16','bf16','manual',0,0,code=2);assert not reject['token_ids'] and reject['generation_refused'] and not reject['candidate_qualified'] and not reject['exact_state_logits']
assert reject['effective_arithmetic'] is None
safe=run('strict','scalar','f16','bf16','auto',0,0);assert safe['auto_selected_strict_base'] and safe['token_ids']==ordinary and safe['effective_k']=='f32' and not safe['auto_quality_relaxation']
bounded=run('bounded','scalar','f16','bf16','manual',1000000,1000000);assert bounded['candidate_qualified'] and bounded['token_ids']==ordinary and bounded['effective_k']=='f16' and bounded['effective_v']=='bf16'
assert 0<bounded['maximum_kv_error']<=1 and 0<bounded['maximum_logit_error']<=1 and bounded['argmax_parity']
typed=json.loads(cli('llama-kv-run-ids',m,sha,128,3,'f16','bf16',1,9038,2501).stdout)['token_ids'];assert bounded['token_ids']==typed
limited=run('bounded','scalar','f16','bf16','manual',0,0,code=2);assert limited['generation_refused'] and limited['token_ids']==[]
# Explicitly prohibited policy combinations refuse before model path is opened.
for cfg in [('strict','scalar','f32','f32','manual',1,0),('bounded','scalar','f16','bf16','off',100,100),('strict','fast','f32','f32','off',0,0),('bounded','scalar','f16','bf16','manual',1000001,100)]:
 r=cli('numerical-generate','/missing-model',sha,128,3,*cfg,1,code=2);assert not r.stdout
assert digest(m)==sha
print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':sha,'actual_strict_exact_repeat':True,'off_no_calibration':True,'strict_typed_refused':True,'strict_auto_safe_base':True,'bounded_typed_qualified':True,'actual_maximum_kv_error':bounded['maximum_kv_error'],'actual_maximum_logit_error':bounded['maximum_logit_error'],'actual_exact_token_parity':ordinary,'tight_bound_refusal':True,'negative_pre_io_refusals':4,'whole_model_quality_certified':False}))
