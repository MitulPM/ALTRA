#!/usr/bin/env python3
"""Independent full-convolution NumPy reference for explicit encoder prefix attention."""
import hashlib
import json
import math
import mmap
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import wave
import numpy as np

SHA='7ebd0e69e78190ffe1438491fa05cc1f5c1aa3a4c4db3bc1723adbb551ea2395'
CFG='ffdccec4f3211f4c63310f2b7098f309fe70f3952cedc5e4d11e43f5b2379b98'
HEAD='e348ef5fbec44e1f2cb8db08a7b5545757a6153bf6d0d230cdae04931239f4f2'
BOUND=.001

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def gelu(x):
    # libc's erf through Python, independent of native polynomial approximation.
    e=np.fromiter((math.erf(float(v)/math.sqrt(2)) for v in x.flat),np.float64,count=x.size).reshape(x.shape)
    return (.5*x*(1+e)).astype(np.float32)

class Oracle:
    def __init__(self,m):
        n=struct.unpack_from('<Q',m)[0];assert n==19104
        assert hashlib.sha256(m[:n+8]).hexdigest()==HEAD
        self.meta=json.loads(m[8:n+8]);assert self.meta.pop('__metadata__')=={'format':'pt'}
        assert len(self.meta)==167;self.m=m;self.used=set()
        expected={}
        def pair(p,shape):
            expected[p+'.weight']=shape;expected[p+'.bias']=[shape[0]]
        pair('conv1',[384,80,3]);pair('conv2',[384,384,3]);pair('layer_norm',[384])
        expected['embed_positions.weight']=[1500,384]
        for i in range(4):
            p=f'layers.{i}.'
            pair(p+'self_attn_layer_norm',[384]);pair(p+'final_layer_norm',[384])
            for name in ['q_proj','v_proj','out_proj']:pair(p+'self_attn.'+name,[384,384])
            expected[p+'self_attn.k_proj.weight']=[384,384]
            pair(p+'fc1',[1536,384]);pair(p+'fc2',[384,1536])
        assert len(expected)==67
        assert set(expected)=={k.removeprefix('model.encoder.') for k in self.meta if k.startswith('model.encoder.')}
        for name,shape in expected.items():
            assert self.meta['model.encoder.'+name]['shape']==shape
            assert np.isfinite(self.w(name)).all()
        self.used.clear()
    def w(self,k):
        self.used.add(k);v=self.meta['model.encoder.'+k];assert v['dtype']=='F32'
        a,b=v['data_offsets'];assert b-a==np.prod(v['shape'])*4
        return np.ndarray(v['shape'],'<f4',buffer=self.m,offset=19112+a)
    def norm(self,x,p):
        z=x-x.mean(-1,keepdims=True)
        return z/np.sqrt((z*z).mean(-1,keepdims=True)+np.float32(1e-5))*self.w(p+'.weight')+self.w(p+'.bias')
    def linear(self,x,p):return x@self.w(p+'.weight').T+self.w(p+'.bias')
    def conv(self,x,p,stride):
        # Compute all official convolution positions, then crop only after conv2.
        patches=np.lib.stride_tricks.sliding_window_view(np.pad(x,((0,0),(1,1))),3,axis=1)[:,::stride,:]
        y=patches.transpose(1,0,2).reshape(patches.shape[1],-1)@self.w(p+'.weight').reshape(384,-1).T
        return gelu(y+self.w(p+'.bias')).T
    def encode(self,features,n):
        x=self.conv(self.conv(features,'conv1',1),'conv2',2).T[:n]+self.w('embed_positions.weight')[:n]
        for i in range(4):
            p=f'layers.{i}.';z=self.norm(x,p+'self_attn_layer_norm')
            q=self.linear(z,p+'self_attn.q_proj').reshape(n,6,64)
            k=(z@self.w(p+'self_attn.k_proj.weight').T).reshape(n,6,64)
            v=self.linear(z,p+'self_attn.v_proj').reshape(n,6,64)
            a=np.einsum('qhd,khd->hqk',q,k)*np.float32(.125)
            a=np.exp(a-a.max(-1,keepdims=True));a/=a.sum(-1,keepdims=True)
            context=np.einsum('hqk,khd->qhd',a,v).reshape(n,384)
            x=x+self.linear(context,p+'self_attn.out_proj')
            x=x+self.linear(gelu(self.linear(self.norm(x,p+'final_layer_norm'),p+'fc1')),p+'fc2')
        return self.norm(x,'layer_norm')

def main(binary,model,config,table,receipt_path):
    assert __debug__
    assert model.stat().st_size==151061672 and sha(model)==SHA and sha(config)==CFG
    assert table.stat().st_size==64320 and sha(table)=='4f2701b1d287d74a0dc9871026e9519d98cb76426615f2539b0d151a0ae4ec2e'
    cfg=json.loads(config.read_bytes())
    for k,v in dict(d_model=384,encoder_layers=4,encoder_attention_heads=6,encoder_ffn_dim=1536,
                    activation_function='gelu',max_source_positions=1500,num_mel_bins=80).items():assert cfg[k]==v
    receipt=dict(schema=1,qualified=False,model_sha256=SHA,config_sha256=CFG,header_sha256=HEAD,
                 binary_sha256=sha(binary),numpy=np.__version__,scope='encoder prefix-position attention 1..32',
                 full_1500_position_encoder_qualified=False,asr_qualified=False,cases=[],refusals=[],tolerance=BOUND)
    def save():receipt_path.write_text(json.dumps(receipt,indent=2)+'\n')
    save()
    with tempfile.TemporaryDirectory() as tmp, model.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        root=Path(tmp);feature=root/'features.f32le';out=root/'hidden.f32le'
        oracle=Oracle(m)
        def run(n,ok=True,mp=model,ms=SHA,cp=config,fp=feature,fs=None,op=out):
            args=[str(binary),'whisper-encoder',str(mp),ms,str(cp),str(fp),fs or sha(fp),str(n),str(op)]
            now=time.monotonic();p=subprocess.run(args,capture_output=True,timeout=180)
            if ok:
                assert p.returncode==0,(p.returncode,p.stderr[-1000:]);return json.loads(p.stdout),time.monotonic()-now
            assert p.returncode==2 and not p.stdout,(p.returncode,p.stdout[:100],p.stderr[:100])
            receipt['refusals'].append(dict(n=n,model=mp.name,features=fp.name,output=op.name));save()
        rng=np.random.default_rng(78)
        noise=rng.uniform(-1.5,1.5,(80,3000)).astype('<f4')
        halo=np.zeros((80,3000),'<f4');halo[:,0]=1;halo[:,2]=-1
        # Integrated native frontend case uses generated tone, never user media.
        wav=root/'tone.wav'
        with wave.open(str(wav),'wb') as w:
            w.setparams((1,2,16000,0,'NONE','NONE'))
            w.writeframes(np.rint(24000*np.sin(2*np.pi*440*np.arange(16000)/16000)).astype('<i2').tobytes())
        p=subprocess.run([str(binary),'whisper-mel',str(wav),sha(wav),str(table),str(feature)],capture_output=True,timeout=60)
        assert p.returncode==0,(p.returncode,p.stderr)
        frontend=json.loads(p.stdout);tone=np.fromfile(feature,'<f4').reshape(80,3000).copy();feature.unlink()
        receipt['native_frontend_receipt']=frontend
        vectors={}
        for label,n,data in [('silence',1,np.full((80,3000),-1.5,'<f4')),('silence',32,np.full((80,3000),-1.5,'<f4')),
                             ('noise',8,noise),('noise',32,noise),('conv-halo',1,halo),('native-tone-mel',16,tone)]:
            feature.write_bytes(data.tobytes());before=sha(feature)
            metadata,seconds=run(n);actual=np.fromfile(out,'<f4').reshape(n,384)
            expected=oracle.encode(data,n)
            assert np.isfinite(actual).all()
            error=float(np.max(abs(actual-expected)))
            assert error<=BOUND,error
            assert metadata['shape']==[n,384] and metadata['output_sha256']==sha(out)
            assert metadata['input_sha256']==before and metadata['model_sha256']==SHA and metadata['config_sha256']==CFG
            assert metadata['encoder_roles']==67 and not metadata['asr_qualified'] and not metadata['full_1500_position_encoder_qualified']
            assert sha(feature)==before
            receipt['cases'].append(dict(label=label,n=n,max_abs_error=error,seconds=seconds,output_sha256=sha(out),
                                         oracle_sha256=hashlib.sha256(expected.astype('<f4').tobytes()).hexdigest()))
            vectors[f'{label}_{n}_native']=actual.copy();vectors[f'{label}_{n}_oracle']=expected.copy()
            out.unlink();save();print(label,n,error,flush=True)
        assert len(oracle.used)==67
        for n in [0,33,'x']:run(n,False);assert not out.exists()
        run(1,False,ms='0'*64);run(1,False,fs='0'*64)
        for mp in [root, root/'model-link']:
            if mp!=root:mp.symlink_to(model)
            run(1,False,mp=mp)
        parent=root/'parent';parent.symlink_to(model.parent);run(1,False,mp=parent/model.name)
        cf=root/'bad-config';cf.write_bytes(config.read_bytes()+b' ');run(1,False,cp=cf)
        cf.unlink();cf.symlink_to(config);run(1,False,cp=cf)
        fake=root/'fake';fake.write_bytes(b'bad');run(1,False,mp=fake)
        with fake.open('wb') as dst,model.open('rb') as src:dst.write(src.read(19112));dst.truncate(151061672)
        digest=sha(fake);run(1,False,mp=fake);assert sha(fake)==digest
        link=root/'feature-link';link.symlink_to(feature);run(1,False,fp=link)
        fifo=root/'fifo';os.mkfifo(fifo);run(1,False,fp=fifo,fs='0'*64)
        for malformed in [bytes(959996),bytes(960004),np.full(240000,np.nan,'<f4').tobytes(),np.full(240000,101,'<f4').tobytes()]:
            feature.write_bytes(malformed);run(1,False);assert not out.exists()
        feature.write_bytes(noise.tobytes())
        run(1,False,op=root/'bad.gguf');run(1,False,op=feature)
        out.symlink_to(feature);run(1,False);assert out.is_symlink() and sha(feature)==hashlib.sha256(noise.tobytes()).hexdigest()
        assert sha(model)==SHA and sha(config)==CFG
    vector_path=receipt_path.with_suffix('.vectors.npz')
    np.savez_compressed(vector_path,**vectors)
    receipt['full_output_vectors_sha256']=sha(vector_path)
    receipt.update(qualified=True,source_unchanged=True,encoder_roles_exercised=67,refusal_count=len(receipt['refusals']))
    save()

if __name__=='__main__':main(*[Path(x).resolve() for x in sys.argv[1:]])
