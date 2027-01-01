#!/usr/bin/env python3
"""Independent diagnostic: frozen NumPy vs pinned official PyTorch CPU operators.

HF Transformers v4.27.0 signed release d941f07a4e3bc7b61b7afbd25d6e2e8427fccc6d
defines the eager operator sequence. The HF package is not executed. This
test never changes or qualifies ALTRA's native full encoder. Install the
existing pinned CPU test-only requirement set excluding bitsandbytes in a
disposable virtualenv. No model download or runtime dependency.
"""
import argparse, hashlib, json, mmap, time
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
import qualify_whisper_encoder as ref
def digest(a): return hashlib.sha256(a.astype('<f4',copy=False).tobytes()).hexdigest()
def dif(a,b):
    e=np.abs(a-b);i=np.unravel_index(np.argmax(e),e.shape)
    return {'max_abs':float(e[i]),'rms':float(np.sqrt(np.mean(e.astype(np.float64)**2))),'argmax':list(map(int,i)),
            'reference_at_max':float(b[i]),'variant_at_max':float(a[i]),'values_over_1e_3':int(np.count_nonzero(e>.001))}
def native_gelu(x):
    v=x.astype(np.float64);z=v*0.7071067811865475;a=np.abs(z);t=1/(1+0.3275911*a)
    e=1-(((((1.061405429*t-1.453152027)*t+1.421413741)*t-0.284496736)*t+0.254829592)*t)*np.exp(-a*a)
    return (v*.5*(1+np.where(z<0,-e,e))).astype(np.float32)
def sequential(x,w):
    # Explicit F32 accumulation in column order (no FMA contract).
    y=np.zeros((x.shape[0],w.shape[0]),np.float32)
    for i in range(x.shape[1]): y += x[:,i,None]*w[None,:,i]
    return y
def seq_unique(x,w):
    unique,inv=np.unique(x,axis=0,return_inverse=True)
    return sequential(unique,w)[inv],len(unique)
def encode(o,features,variant):
    out={};t0=time.monotonic()
    def keep(name,x):
        out[name]=x.copy()
        return x
    def gelu(x):return native_gelu(x) if variant=='native-gelu' else ref.gelu(x)
    def conv(x,p,stride):
        patches=np.lib.stride_tricks.sliding_window_view(np.pad(x,((0,0),(1,1))),3,axis=1)[:,::stride,:]
        patches=patches.transpose(1,0,2).reshape(patches.shape[1],-1)
        w=o.w(p+'.weight').reshape(384,-1)
        if variant=='sequential-conv':
            y,n=seq_unique(patches,w)
            assert n<=3000
        elif variant=='f64-conv':y=(patches.astype(np.float64)@w.astype(np.float64).T).astype(np.float32)
        else:y=patches@w.T
        return gelu(keep(p+'.affine',y+o.w(p+'.bias'))).T
    def norm(x,p):
        if variant=='native-norm':
            z=x.astype(np.float64);z-=z.mean(-1,keepdims=True)
            return (z/np.sqrt((z*z).mean(-1,keepdims=True)+1e-5)*o.w(p+'.weight').astype(np.float64)+o.w(p+'.bias').astype(np.float64)).astype(np.float32)
        return o.norm(x,p)
    def lin(x,p):return o.linear(x,p)
    x=keep('conv1.gelu',conv(features,'conv1',1));x=keep('conv2.gelu',conv(x,'conv2',2)).T
    x=keep('position',x+o.w('embed_positions.weight'))
    for i in range(4):
        p=f'layers.{i}.';z=keep(p+'ln1',norm(x,p+'self_attn_layer_norm'))
        q=keep(p+'q',lin(z,p+'self_attn.q_proj')).reshape(1500,6,64)
        k=keep(p+'k',z@o.w(p+'self_attn.k_proj.weight').T).reshape(1500,6,64)
        v=keep(p+'v',lin(z,p+'self_attn.v_proj')).reshape(1500,6,64)
        if variant=='bmm-attention':
            # HF eager model computes scaled Q before bmm; .125 exact binary.
            a=(q.transpose(1,0,2)*np.float32(.125))@k.transpose(1,2,0)
            a=np.exp(a-a.max(-1,keepdims=True));a/=a.sum(-1,keepdims=True)
            context=(a@v.transpose(1,0,2)).transpose(1,0,2).reshape(1500,384)
        else:
            a=np.einsum('qhd,khd->hqk',q,k)*np.float32(.125)
            a=np.exp(a-a.max(-1,keepdims=True));a/=a.sum(-1,keepdims=True)
            context=np.einsum('hqk,khd->qhd',a,v).reshape(1500,384)
        keep(p+'context',context)
        x=keep(p+'attention_residual',x+lin(context,p+'self_attn.out_proj'))
        f=keep(p+'fc1',lin(norm(x,p+'final_layer_norm'),p+'fc1'))
        x=keep(p+'ff_residual',x+lin(gelu(f),p+'fc2'))
    out['final']=norm(x,'layer_norm')
    return out,time.monotonic()-t0
def torch_eager(oracle,features):
    stages={};weights={}
    def w(name):
        if name not in weights:weights[name]=torch.from_numpy(np.array(oracle.w(name),dtype=np.float32,copy=True))
        return weights[name]
    def keep(k,x):
        assert x.device.type=='cpu' and x.dtype==torch.float32 and torch.isfinite(x).all()
        stages[k]=x.detach().numpy().copy()
        return x
    def linear(x,p,biased=True):return F.linear(x,w(p+'.weight'),w(p+'.bias') if biased else None)
    def norm(x,p):return F.layer_norm(x,(384,),w(p+'.weight'),w(p+'.bias'),eps=1e-5)
    def conv(x,p,s):
        y=F.conv1d(x,w(p+'.weight'),w(p+'.bias'),stride=s,padding=1)
        keep(p+'.affine',y[0].transpose(0,1));z=F.gelu(y,approximate='none')
        keep(p+'.gelu',z[0]);return z
    with torch.inference_mode():
        x=torch.from_numpy(features.copy())[None]
        x=conv(conv(x,'conv1',1),'conv2',2).transpose(1,2).contiguous()
        x=keep('position',x[0]+w('embed_positions.weight'))
        for i in range(4):
            p=f'layers.{i}.';z=keep(p+'ln1',norm(x,p+'self_attn_layer_norm'))
            q=keep(p+'q',linear(z,p+'self_attn.q_proj')).reshape(1500,6,64).transpose(0,1).contiguous()*0.125
            k=keep(p+'k',linear(z,p+'self_attn.k_proj',False)).reshape(1500,6,64).transpose(0,1).contiguous()
            v=keep(p+'v',linear(z,p+'self_attn.v_proj')).reshape(1500,6,64).transpose(0,1).contiguous()
            a=F.softmax(torch.bmm(q,k.transpose(1,2)),dim=-1)
            context=keep(p+'context',torch.bmm(a,v).transpose(0,1).reshape(1500,384))
            x=keep(p+'attention_residual',x+linear(context,p+'self_attn.out_proj'))
            f=keep(p+'fc1',linear(norm(x,p+'final_layer_norm'),p+'fc1'))
            x=keep(p+'ff_residual',x+linear(F.gelu(f,approximate='none'),p+'fc2'))
        keep('final',norm(x,'layer_norm'))
    assert len(weights)==67
    return stages
def main(a):
    assert torch.__version__=='2.16.0+cpu' and np.__version__=='2.3.5' and not torch.cuda.is_available()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    torch.set_float32_matmul_precision('highest')
    model=a.model.resolve(strict=True);config=a.config.resolve(strict=True)
    assert ref.sha(model)==ref.SHA and model.stat().st_size==151061672 and ref.sha(config)==ref.CFG
    assert not a.output.exists();a.output.mkdir(mode=0o700)
    P=a.output
    receipt={'schema':1,'kind':'pinned-official-pytorch-cpu-operators-reference-sensitivity',
             'qualified_native_full_encoder':False,'original_gate':.001,'torch':torch.__version__,
             'numpy':np.__version__,'torch_threads':torch.get_num_threads(),'interop_threads':torch.get_num_interop_threads(),
             'deterministic':torch.are_deterministic_algorithms_enabled(),'mkldnn_enabled':torch.backends.mkldnn.enabled,
             'matmul_precision':torch.get_float32_matmul_precision(),'model_sha256':ref.SHA,'config_sha256':ref.CFG,
             'implementation_reference':'HF Transformers v4.27.0 eager CPU operators; package not installed',
             'hf_source_revision':'d941f07a4e3bc7b61b7afbd25d6e2e8427fccc6d',
             'pytorch_wheel_sha256':'3fbb45061f100b1ecc181ae0f4cae84f485569b51b59d069dff1127e2afb199e',
             'cases':[]}
    def save():(P/'torch-oracle.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    save()
    with model.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        o=ref.Oracle(m)
        for label,features in [('silence',np.full((80,3000),-1.5,'<f4')),
                ('noise',np.random.default_rng(790).uniform(-1.5,1.5,(80,3000)).astype('<f4'))]:
            begin=time.monotonic();base,_=encode(o,features,'reference');secs_np=time.monotonic()-begin
            # Recheck exact frozen NumPy implementation, not merely an
            # independently written approximation to that reference.
            assert np.array_equal(base['final'],o.encode(features,1500))
            begin=time.monotonic();actual=torch_eager(o,features);secs_torch=time.monotonic()-begin
            assert set(actual)==set(base)
            row={'case':label,'input_sha256':digest(features),'frozen_numpy_sha256':digest(base['final']),
                 'torch_cpu_sha256':digest(actual['final']),'seconds_numpy':secs_np,'seconds_torch':secs_torch,
                 'final':dif(actual['final'],base['final']),'stages':{k:dif(actual[k],base[k]) for k in actual}}
            # Optional independent NumPy sensitivity variants, measured
            # without any ALTRA native execution or threshold change.
            if a.sensitivity and label=='silence':
                row['numpy_reduction_sensitivity']=[]
                for variant in ('bmm-attention','sequential-conv','f64-conv','native-gelu','native-norm'):
                    stages,secs=encode(o,features,variant)
                    row['numpy_reduction_sensitivity'].append({'variant':variant,'seconds':secs,'final_sha256':digest(stages['final']),
                      'final':dif(stages['final'],base['final']),'stages':{k:dif(v,base[k]) for k,v in stages.items()}})
            receipt['cases'].append(row);save();print(label,row['final'],flush=True)
            actual['final'].astype('<f4').tofile(P/(label+'.torch.f32le'))
            base['final'].astype('<f4').tofile(P/(label+'.numpy.f32le'))
    assert ref.sha(model)==ref.SHA and ref.sha(config)==ref.CFG
    receipt['source_unchanged']=True;receipt['completed']=True;save()
    return 0
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('model','config','output'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--sensitivity',action='store_true')
    raise SystemExit(main(p.parse_args()))
