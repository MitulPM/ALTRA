#!/usr/bin/env python3
"""Actual native mixed recipe allocation; independent activation/decode/objective/full-logit proof."""
import argparse,ctypes as C,hashlib,itertools,json,pathlib,subprocess,tempfile
import numpy as np
from verify_iq_model import CALIBRATION,activation_moments,importance
from verify_whole_model_quantization import TINY,sha,read,decoder,independent_logits
from verify_gguf_defensive_admission import parse
REF='7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157'
CODES=(21,23,14)
# Exact total file budget frozen before selection/generation.
BUDGET=26171328
def main():
 p=argparse.ArgumentParser()
 for n in ('altra','tiny','reference-library','output'):p.add_argument('--'+n,type=pathlib.Path,required=True)
 a=p.parse_args();b=a.altra.resolve();m=a.tiny.resolve();ref=a.reference_library.resolve()
 assert sha(m)==TINY and sha(ref)==REF and not a.output.exists()
 lib=C.CDLL(str(ref));raw=m.read_bytes();_,ts,_,_,base,align=parse(raw)
 W={n:decoder(lib,c,dims,read(raw,ts,base,n)) for n,(dims,c,_) in ts.items()}
 roles=[f'blk.{i}.ffn_down.weight' for i in range(6)]
 def call(*args,ok=True):
  r=subprocess.run([str(b),*map(str,args)],capture_output=True,text=True,timeout=300)
  assert r.returncode==0 if ok else r.returncode==2 and not r.stdout,(args[0],r.returncode,r.stderr[-1000:])
  return r.stdout
 def j(*args):return json.loads(call(*args))
 report={'binary_sha256':sha(b),'model_sha256':TINY,'reference_sha256':REF,'budget_bytes':BUDGET,'passed':False}
 def save():a.output.write_text(json.dumps(report,indent=2)+'\n')
 save()
 with tempfile.TemporaryDirectory(prefix='altra-dynamic-imatrix-') as td:
  d=pathlib.Path(td);mat=d/'matrix.altra-imatrix';out=d/'dynamic.gguf'
  j('importance-save',m,TINY,mat,*CALIBRATION);ms=sha(mat)
  shown=j('importance-show',mat,ms);weights=np.asarray(shown['weight_f32_bits'],dtype='<u4').view('<f4').reshape(6,768)
  expected=np.stack([importance(x) for x in activation_moments(W,CALIBRATION)])
  assert np.allclose(weights,expected,rtol=.003,atol=.0003)
  errors=np.empty((6,3),np.float64);sizes=np.empty((6,3),np.int64);packed={}
  # Generate each single-tier reference artifact using previous qualified native
  # encoders. Independent GGML decodes and independent NumPy measures every
  # element; no native candidate error or selected tier is trusted.
  for ti,code in enumerate(CODES):
   tmp=d/'candidate.gguf'
   if code==21:j('quantize-iq3s-importance',m,tmp,TINY,'allow-lossy',code,mat,ms)
   elif code==23:j('quantize-iq4-importance',m,tmp,TINY,'allow-lossy',code,mat,ms)
   else:j('quantize-mixed',m,tmp,TINY,'allow-lossy',*[f'14:^blk\\.{i}\\.ffn_down\\.weight$' for i in range(6)])
   dst=tmp.read_bytes();_,dt,_,_,db,_=parse(dst)
   for i,n in enumerate(roles):
    payload=read(dst,dt,db,n);assert dt[n][1]==code and dt[n][0]==ts[n][0]
    values=decoder(lib,code,ts[n][0],payload)
    errors[i,ti]=np.sum(weights[i].astype(np.float64)*(W[n].astype(np.float64)-values.astype(np.float64))**2)
    sizes[i,ti]=len(payload);packed[n,code]=payload
   tmp.unlink()
  got=j('quantize-dynamic-importance',m,out,TINY,'allow-lossy',BUDGET,mat,ms)
  report['native']=got;report['independent_candidate_errors']=errors.tolist();report['independent_candidate_bytes']=sizes.tolist();save()
  assert got['recipe']=='ALTRA-DYNAMIC-IMATRIX-v1' and got['budget_bytes']==BUDGET and got['output_sha256']==sha(out) and got['output_bytes']==out.stat().st_size<=BUDGET
  assert got['candidate_codes']==list(CODES) and np.array_equal(np.array(got['candidate_bytes']).reshape(6,3),sizes)
  assert np.allclose(np.array(got['candidate_weighted_squared_errors']).reshape(6,3),errors,rtol=1e-8,atol=1e-10)
  actual=out.read_bytes();meta,dt,_,_,db,_=parse(actual);assert meta['altra.requant.dynamic_recipe'][1][8:].decode()=='ALTRA-DYNAMIC-IMATRIX-v1'
  chosen=got['selected_codes'];indices=tuple(CODES.index(c) for c in chosen)
  fixed=out.stat().st_size-sum(int(sizes[i,j]) for i,j in enumerate(indices));assert fixed==got['fixed_bytes']
  candidates=[]
  for combo in itertools.product(range(3),repeat=6):
   n=fixed+sum(int(sizes[i,j]) for i,j in enumerate(combo))
   if n<=BUDGET:candidates.append((sum(float(errors[i,j]) for i,j in enumerate(combo)),n,sum(j*3**i for i,j in enumerate(combo)),combo))
  best=min(candidates);assert best[3]==indices and abs(best[0]-got['objective'])<1e-8 and best[1]==out.stat().st_size
  assert len(set(chosen))>=2 and got['changed_tensors']==6 and got['preserved_tensors']==51 and got['durable'] and got['temp_clean'] and not got['official_ud_recipe']
  WM=W.copy()
  for n,(dims,c,_) in ts.items():
   payload=read(actual,dt,db,n);assert dt[n][0]==dims
   if n in roles:
    i=roles.index(n);assert dt[n][1]==chosen[i] and payload==packed[n,chosen[i]]
    WM[n]=decoder(lib,chosen[i],dims,payload)
   else:assert dt[n][1]==c and payload==read(raw,ts,base,n)
  want,ids=independent_logits(WM,[1,9038,2501])
  actual_logits=np.asarray([float(x.split()[1]) for x in call('llama-score-ids',out,32,'scalar',1,9038,2501).splitlines()],np.float32)
  err=float(np.max(np.abs(want-actual_logits)));assert len(actual_logits)==32000 and err<.003
  assert list(map(int,call('llama-run-ids',out,32,2,'scalar',1,9038,2501).split()))==ids
  bad=d/'refused.gguf'
  # Under budget by one byte from exact minimum, wrong digest/permission,
  # invalid matrix, existing output and unqualified arithmetic.
  minimum=fixed+sum(int(min(row)) for row in sizes)
  for args in [(m,bad,TINY,'allow-lossy',minimum-1,mat,ms),(m,bad,'0'*64,'allow-lossy',BUDGET,mat,ms),(m,bad,TINY,'deny',BUDGET,mat,ms),(m,bad,TINY,'allow-lossy',BUDGET,mat,'0'*64),(m,out,TINY,'allow-lossy',BUDGET,mat,ms)]:
   call('quantize-dynamic-importance',*args,ok=False);assert not bad.exists()
  refused=subprocess.run([str(b),'llama-run-ids',str(out),'32','2','q8a','1'],capture_output=True,text=True,timeout=60)
  assert refused.returncode==1 and not refused.stdout and 'q8_activation_eligible\":false' in refused.stderr and 'blood failure: altra.llama_dense.Error' in refused.stderr
  report['unqualified_arithmetic_refusal']={'exit':refused.returncode,'no_output':True,'diagnostic':refused.stderr}
  assert sha(out)==got['output_sha256'] and sha(m)==TINY and sha(b)==report['binary_sha256']
  report.update(passed=True,actual_calibration_samples=len(CALIBRATION),independent_activation_max_abs_error=float(np.max(np.abs(weights-expected))),feasible_combinations=len(candidates),enumerated_combinations=729,chosen_codes=chosen,exact_output_bytes=out.stat().st_size,whole_model_logits=32000,max_abs_logit_error=err,actual_ids=ids,refusals=6,source_unchanged=True,official_ud_recipe=False,semantic_quality_claimed=False);save()
 print(json.dumps(report),flush=True)
if __name__=='__main__':main()
