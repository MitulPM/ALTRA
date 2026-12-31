#!/usr/bin/env python3
"""Official BNB CPU quantizer on verified author Qwen selected weight; native import.
No whole model/third-party checkpoint or remote code. Exact official output
plus independent nibble/absmax calculation; strict mismatch is retained."""
import argparse,ctypes as C,hashlib,json,mmap,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
import torch
import bitsandbytes as bnb
from verify_gguf_defensive_admission import parse
from verify_whole_model_quantization import decoder,read
SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e';REF='7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save_bundle(path,tensors):
 off=0;head={};vals=[]
 for name,a in sorted(tensors.items()):
  a=a.contiguous().cpu();dtype={torch.uint8:'U8',torch.float32:'F32'}[a.dtype];v=a.numpy().tobytes();head[name]={'dtype':dtype,'shape':list(a.shape),'data_offsets':[off,off+len(v)]};off+=len(v);vals.append(v)
 h=json.dumps(head,separators=(',',':')).encode();h+=b' '*(-len(h)%8);path.write_bytes(struct.pack('<Q',len(h))+h+b''.join(vals))
def main():
 a=argparse.ArgumentParser();a.add_argument('--binary',type=Path,required=True);a.add_argument('--model',type=Path,required=True);a.add_argument('--reference-library',type=Path,required=True);a.add_argument('--output',type=Path,required=True);a=a.parse_args();assert sha(a.model)==SHA and sha(a.reference_library)==REF and bnb.__version__=='0.51.0' and torch.__version__=='2.16.0+cpu'
 torch.set_num_threads(1);torch.set_num_interop_threads(1);r={'binary_sha256':sha(a.binary),'source_model_sha256':SHA,'reference_library_sha256':REF,'source_role':'blk.0.attn_k.weight','bitsandbytes':bnb.__version__,'torch':torch.__version__,'device':'cpu','scope':'disposable publisher-weight-derived NF4, not official quantized checkpoint or whole model','qualified':False}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
 save()
 with a.model.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
  _,ts,_,_,base,_=parse(m);dims,c,_=ts[r['source_role']];assert dims==(896,128) and c==8
  original=decoder(C.CDLL(str(a.reference_library)),c,dims,read(m,ts,base,r['source_role']))
 r['source_float32_sha256']=hashlib.sha256(original.tobytes()).hexdigest();save()
 weight=torch.from_numpy(original.copy());packed,state=bnb.functional.quantize_nf4(weight,blocksize=64,compress_statistics=False,quant_storage=torch.uint8)
 assert packed.shape==(weight.numel()//2,1) and state.absmax.shape==(weight.numel()//64,) and not state.nested
 reconstructed=bnb.functional.dequantize_nf4(packed,state).contiguous().numpy();q=packed.numpy().reshape(-1);idx=np.empty(q.size*2,np.uint8);idx[::2]=q>>4;idx[1::2]=q&15
 independent=(state.code.numpy()[idx]*np.repeat(state.absmax.numpy(),64)).reshape(original.shape)
 r['official_cpu_vs_independent_exact']=np.array_equal(reconstructed.view(np.uint32),independent.view(np.uint32));r['official_dequant_float32_sha256']=hashlib.sha256(reconstructed.tobytes()).hexdigest();r['values']=int(weight.numel());r['source_loss_rmse']=float(np.sqrt(np.mean((original-reconstructed)**2)));save();assert r['official_cpu_vs_independent_exact']
 tensors={'weight':packed,**{'weight.'+k:v for k,v in state.as_dict(packed=True).items()}};assert set(tensors)=={'weight','weight.absmax','weight.quant_map','weight.quant_state.bitsandbytes__nf4'}
 with tempfile.TemporaryDirectory(prefix='altra-bnb-nf4-') as td:
  t=Path(td);source=t/'weight.safetensors';out=t/'new.gguf';save_bundle(source,tensors);bundle=sha(source);r['bundle_sha256']=bundle
  def invoke(i,h,o,ok):
   q=subprocess.run([a.binary,'nf4-project',i,h,o],capture_output=True,timeout=60);assert (q.returncode==0)==ok,(q.returncode,q.stderr[-600:],q.stdout[-500:]);assert ok or (q.returncode>0 and not q.stdout);return q.stdout
  x=json.loads(invoke(source,bundle,out,True));assert x['bundle_sha256']==bundle and x['output_sha256']==sha(out) and not x['source_model_identity_verified'] and not x['generation_qualified']
  raw=out.read_bytes();_,ts,_,_,base,_=parse(raw);assert set(ts)=={'derived.nf4.weight'};d,c,_=ts['derived.nf4.weight'];assert d==dims and c==0;actual=read(raw,ts,base,'derived.nf4.weight')
  r['native_output_sha256']=sha(out);r['native_exact']=actual==reconstructed.tobytes();r['native_projection']=x;save();assert r['native_exact']
  invoke(source,'0'*64,t/'wrong.gguf',False);invoke(source,bundle,out,False);assert sha(out)==x['output_sha256']
  for name,v in [('bad-map',torch.zeros_like(tensors['weight.quant_map'])),('bad-scale',torch.full_like(tensors['weight.absmax'],float('nan'))),('bad-state',torch.tensor(list(b'{"quant_type":"nf4","blocksize":64,"dtype":"float32","shape":[128,896],"nested_offset":1}'),dtype=torch.uint8))]:
   changed=dict(tensors);key={'bad-map':'weight.quant_map','bad-scale':'weight.absmax','bad-state':'weight.quant_state.bitsandbytes__nf4'}[name];changed[key]=v;f=t/(name+'.safetensors');save_bundle(f,changed);o=t/(name+'.gguf');invoke(f,sha(f),o,False);assert not o.exists()
  q=subprocess.run([a.binary,'llama-model-probe',out,'128'],capture_output=True,timeout=30);assert q.returncode!=0 and not q.stdout;assert sha(source)==bundle
 r['refusals']=6;r['source_unchanged']=sha(a.model)==SHA;r['qualified']=r['source_unchanged'];save();print(json.dumps(r,sort_keys=True));return 0 if r['qualified'] else 2
if __name__=='__main__':raise SystemExit(main())
