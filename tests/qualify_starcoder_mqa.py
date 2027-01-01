#!/usr/bin/env python3
"""Independent NumPy full publisher GPTBigCode MQA raw-ID witness. No Torch/code import."""
import hashlib
import json
import mmap
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import numpy as np

SHA = '15fa942f055b618d5ca6283f5c27278a475ff12e53dc704b9658ffd5160d4021'
HEAD = '9ae406307a14733a7ba99d195b7d1374510db21d3bafc1313ac76f6dcd445b94'
CFG = '5961dd4e9a1f649c509cee1a4936cda489b165dc38b33127d39623a8f13490a5'
REV = '8547527bef0bc927268c1653cce6948c5c242dd1'
SIZE = 656601304
BOUND = .003

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def vec(x):
    return hashlib.sha256(np.asarray(x, dtype='<f4').tobytes()).hexdigest()

class Oracle:
    def __init__(self, model):
        n = struct.unpack_from('<Q', model)[0]
        assert n == 24784 and hashlib.sha256(model[:n+8]).hexdigest() == HEAD
        self.header = json.loads(model[8:n+8])
        assert self.header.pop('__metadata__') == {'format': 'pt'}
        assert len(self.header) == 244
        self.used = set()
        self.m = model
        for v in self.header.values():
            assert v['dtype'] == 'F32'
        assert 'lm_head.weight' not in self.header
        # Explicit exact role inventory, including orientation and both biases.
        expected = {'transformer.wte.weight': [49152,768], 'transformer.wpe.weight': [8192,768],
                    'transformer.ln_f.weight': [768], 'transformer.ln_f.bias': [768]}
        for i in range(20):
            for name, shape in [('ln_1',[768]), ('ln_2',[768]), ('attn.c_attn',[896,768]),
                                ('attn.c_proj',[768,768]), ('mlp.c_fc',[3072,768]), ('mlp.c_proj',[768,3072])]:
                expected[f'transformer.h.{i}.{name}.weight'] = shape
                expected[f'transformer.h.{i}.{name}.bias'] = [shape[0]]
        assert set(expected) == set(self.header)
        for name, shape in expected.items():
            assert self.header[name]['shape'] == shape
            assert np.isfinite(self.w(name)).all()
        self.used.clear()

    def w(self, name):
        self.used.add(name)
        meta = self.header[name]
        a, b = meta['data_offsets']
        assert b-a == np.prod(meta['shape'])*4
        return np.ndarray(meta['shape'], '<f4', buffer=self.m, offset=24792+a)

    def linear(self, x, name):
        return x @ self.w(name+'.weight').T + self.w(name+'.bias')

    def norm(self, x, name):
        # Standard LayerNorm in NumPy F32, independently from native F64 moments.
        z = x - x.mean(-1, keepdims=True)
        return z / np.sqrt((z*z).mean(-1, keepdims=True)+np.float32(1e-5)) * self.w(name+'.weight') + self.w(name+'.bias')

    def forward(self, ids):
        x = self.w('transformer.wte.weight')[ids] + self.w('transformer.wpe.weight')[np.arange(len(ids))]
        for i in range(20):
            p = f'transformer.h.{i}.'
            qkv = self.linear(self.norm(x, p+'ln_1'), p+'attn.c_attn')
            q = qkv[:, :768].reshape(-1,12,64)
            k, v = qkv[:,768:832], qkv[:,832:]
            a = np.einsum('qhd,kd->hqk', q, k) / np.float32(8)
            a = np.where(np.triu(np.ones((len(ids),len(ids)),bool),1)[None], -np.inf, a)
            a = np.exp(a-a.max(-1,keepdims=True));a /= a.sum(-1,keepdims=True)
            context = np.einsum('hqk,kd->qhd', a, v).reshape(-1,768)
            x = x + self.linear(context, p+'attn.c_proj')
            y = self.linear(self.norm(x,p+'ln_2'), p+'mlp.c_fc')
            y = .5*y*(1+np.tanh(np.sqrt(2/np.pi)*(y+.044715*y**3)))
            x = x + self.linear(y.astype(np.float32),p+'mlp.c_proj')
        hidden = self.norm(x,'transformer.ln_f')
        return hidden, hidden[-1] @ self.w('transformer.wte.weight').T


def main(binary, model, config, output):
    assert __debug__, 'assertions required'
    assert model.stat().st_size == SIZE and sha(model) == SHA and sha(config) == CFG
    cfg = json.loads(config.read_bytes())
    for k,v in dict(model_type='gpt_bigcode',multi_query=True,n_layer=20,n_embd=768,n_inner=3072,
                    n_head=12,n_positions=8192,vocab_size=49152,activation_function='gelu_pytorch_tanh',
                    scale_attn_weights=True,layer_norm_epsilon=1e-5).items():
        assert cfg[k] == v
    receipt = dict(schema=1, qualified=False, base='021eeaa52da968b12eeb8d18fdd27f6e79683b0e',
                   model_sha256=SHA, config_sha256=CFG, revision=REV, header_sha256=HEAD,
                   binary_sha256=sha(binary), numpy=np.__version__, tolerance=BOUND,
                   cases=[], refusals=[], license='bigcode-openrail-m', weights_bundled=False)
    def save():
        output.write_text(json.dumps(receipt,indent=2)+'\n')
    def run(path, digest, cfgpath, mode, steps, ids, ok=True):
        now = time.monotonic()
        p = subprocess.run([str(binary),'starcoder-mqa-raw',str(path),digest,str(cfgpath),mode,str(steps),*map(str,ids)],
                           capture_output=True, timeout=600)
        if ok:
            assert p.returncode == 0, (p.returncode,p.stderr[-1000:])
            return json.loads(p.stdout),time.monotonic()-now
        assert p.returncode == 2 and not p.stdout, (p.returncode,p.stdout[:100],p.stderr[:100])
        receipt['refusals'].append(dict(mode=mode,steps=steps,ids=ids,target=path.name))
        save()
    save()
    for digest,mode,steps,ids in [('0'*64,'score',1,[1]),(SHA,'other',1,[1]),(SHA,'score',2,[1]),
                                 (SHA,'generate',0,[1]),(SHA,'generate',5,[1]),(SHA,'score',1,[]),
                                 (SHA,'score',1,list(range(9))), (SHA,'score',1,[49152]),
                                 (SHA,'score',1,[-1]), (SHA,'score',1,['x'])]:
        run(model,digest,config,mode,steps,ids,False)
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        link=root/'link';link.symlink_to(model)
        run(link,SHA,config,'score',1,[1],False)
        parent=root/'parent';parent.symlink_to(model.parent)
        run(parent/model.name,SHA,config,'score',1,[1],False)
        c=root/'config';c.write_bytes(config.read_bytes()+b' ')
        run(model,SHA,c,'score',1,[1],False)
        c.unlink();c.symlink_to(config)
        run(model,SHA,c,'score',1,[1],False)
        fake=root/'fake'
        fake.write_bytes(b'bad')
        run(fake,SHA,config,'score',1,[1],False)
        with fake.open('wb') as f, model.open('rb') as src:
            f.write(src.read(24792));f.truncate(SIZE)
        before=sha(fake)
        run(fake,SHA,config,'score',1,[1],False)
        assert sha(fake)==before
        run(root,SHA,config,'score',1,[1],False)
        fifo=root/'fifo'
        import os
        os.mkfifo(fifo)
        run(fifo,SHA,config,'score',1,[1],False)
    with model.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        oracle=Oracle(m)
        for prompt,mode,steps in [([0],'score',1),([1,100,42],'score',1),
                                  ([49151,12,7,100,78,32,25,8],'score',1),
                                  ([1,100,42],'generate',3),([12,7,100,78,32,25,8,9],'generate',4)]:
            native,seconds=run(model,SHA,config,mode,steps,prompt)
            assert native['model_sha256']==SHA and native['config_sha256']==CFG
            assert native['role_count']==244 and native['shared_tied_output']
            assert native['q_heads']==12 and native['kv_heads']==1 and native['source_snapshot_verified']
            ids=prompt.copy();case=dict(prompt=prompt,mode=mode,steps=steps,seconds=seconds,predictions=[])
            for item in native['predictions']:
                hidden,logits=oracle.forward(ids)
                actual_h=np.frombuffer(bytes.fromhex(item['hidden_f32le_hex']),'<f4').reshape(len(ids),768)
                actual_l=np.frombuffer(bytes.fromhex(item['logits_f32le_hex']),'<f4')
                assert len(actual_l)==49152 and np.isfinite(actual_h).all() and np.isfinite(actual_l).all()
                he=float(np.max(abs(actual_h-hidden)));le=float(np.max(abs(actual_l-logits)))
                assert he<=BOUND and le<=BOUND,(he,le)
                greedy=int(logits.argmax());assert item['greedy_id']==greedy and item['tokens']==len(ids)
                # Full-vocabulary log probability of a fixed raw target as a score witness.
                def logprob(z):
                    z=z.astype(np.float64);return float(z[100]-(z.max()+np.log(np.exp(z-z.max()).sum())))
                score_error=abs(logprob(logits)-logprob(actual_l));assert score_error<BOUND
                case['predictions'].append(dict(tokens=len(ids),greedy_id=greedy,hidden_max_abs=he,
                     logit_max_abs=le,target_100_logprob=logprob(actual_l),logprob_error=score_error,
                     native_logits_sha256=vec(actual_l),oracle_logits_sha256=vec(logits)))
                ids.append(greedy)
                if greedy==0:break
            assert len(native['predictions'])==(len(ids)-len(prompt))
            assert len(native['predictions'])==steps or ids[-1]==0
            receipt['cases'].append(case);save();print(mode,prompt,len(case['predictions']),flush=True)
        assert oracle.used==set(oracle.header)
    assert sha(model)==SHA and sha(config)==CFG
    receipt.update(qualified=True,source_unchanged=True,role_count=244,all_roles_exercised=True,
                   refusal_count=len(receipt['refusals']),max_context_exercised=max(p['tokens'] for c in receipt['cases'] for p in c['predictions']))
    save()

if __name__=='__main__':
    main(*[Path(p).resolve() for p in sys.argv[1:]])
