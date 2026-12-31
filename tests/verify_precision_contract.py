#!/usr/bin/env python3
"""Installed ordinary precision receipt vs independent actual GGUF inventory."""
import argparse, collections, hashlib, json, math, mmap, subprocess, tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse,rewrite
p=argparse.ArgumentParser()
p.add_argument('--binary',required=True,type=Path);p.add_argument('--tiny',required=True,type=Path);p.add_argument('--qwen',type=Path);p.add_argument('--dense',type=Path);p.add_argument('--moe',type=Path);p.add_argument('--qwen3',type=Path);p.add_argument('--smol',type=Path)
a=p.parse_args()
TINY='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
QWEN='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
QWEN3='9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031'
SMOL='a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220'
DENSE='1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9'
MOE='3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20'
TYPES={0:('f32',1,4),8:('q8_0',32,34),2:('q4_0',32,18),12:('q4_k',256,144)}
def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def independent_role(name):
    if name=='token_embd.weight':return 'embedding'
    if name=='output.weight':return 'output-projection'
    suffix=name.rsplit('.',1)[-1]
    stem=name.rsplit('.',2)[-2]
    if stem.endswith('_norm') and suffix=='weight':return 'normalization'
    if stem=='ffn_gate_inp':return 'expert-router'
    if stem in {'ffn_gate_exps','ffn_up_exps','ffn_down_exps'}:return 'expert-projection'
    if stem=='exp_probs_b':return 'expert-router-bias'
    if '.shortconv.conv.weight' in name:return 'recurrent-convolution'
    if '.shortconv.in_proj.weight' in name or '.shortconv.out_proj.weight' in name:return 'recurrent-projection'
    if suffix=='bias':return 'bias'
    if stem in {'attn_q','attn_k','attn_v','attn_output'} and suffix=='weight':return 'attention-projection'
    if stem in {'ffn_gate','ffn_up','ffn_down'} and suffix=='weight':return 'feedforward-projection'
    return 'other'
def expected_storage(path,sha):
    assert digest(path)==sha
    with open(path,'rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        _,ts,_,_,base,_=parse(m)
        groups=collections.defaultdict(lambda:[0,0])
        for name,(dims,code,offset) in ts.items():
            n=math.prod(dims)
            _,block,size=TYPES[code];assert n%block==0
            size=n//block*size
            assert offset+size<=len(m)-base
            row=groups[(independent_role(name),code)]
            row[0]+=1;row[1]+=size
        return groups
def run(*args,ok=True):
    q=subprocess.run([str(a.binary.resolve()),*map(str,args)],capture_output=True,timeout=600)
    assert (q.returncode==0)==ok,(args,q.returncode,q.stderr[-1200:])
    if not ok:assert not q.stdout and b'ALTRA precision-state ' not in q.stderr
    return q
def verify(path,sha,mode,kt='f32',vt='f32',prompt='1',explicit=True,rope=None,generic=False):
    groups=expected_storage(path,sha)
    q=run('llama-run-ids',path,17,1,mode,prompt) if generic else run('generate','--model',path,*(['--sha256',sha] if explicit else []),'--mode',mode,'--context',17,'--max-tokens',1,'--k-precision',kt,'--v-precision',vt,*(['--rope',rope] if rope else []),'--ids',prompt)
    ids=list(map(int,q.stdout.split()));assert len(ids)==1
    rows=[json.loads(l[len('ALTRA precision-state '):]) for l in q.stderr.decode().splitlines() if l.startswith('ALTRA precision-state ')]
    assert len(rows)==1, q.stderr[-1500:]
    r=rows[0]; assert r['model_sha256']==sha and r['requested_mode']==r['effective_mode']==mode
    got={(k['role'],k['ggml_type_code']):[k['tensors'],k['packed_payload_bytes']] for k in r['weight_storage']['groups']}
    assert got==groups and r['weight_storage']['tensor_count']==sum(g[0] for g in groups.values())
    assert r['weight_storage']['packed_tensor_payload_bytes']==sum(g[1] for g in groups.values())
    assert all(k['dtype']==TYPES[k['ggml_type_code']][0] for k in r['weight_storage']['groups'])
    c=r['compute'];assert c['graph_vectors']==c['logits']=='f32'
    assert (c['projection_input_activation'].startswith('i8') and c['projection_multiply'].startswith('signed-i8-products-to-i32')) if mode in ('q8a','q8zen4','compat') else (c['projection_input_activation']=='f32' and c['projection_multiply']=='f32')
    assert r['kv']['key_storage']==kt and r['kv']['value_storage']==vt and r['kv']['attention_vectors']=='f32'
    assert not r['weights_requantized'] and not r['whole_weight_f32_expansion'] and r['isa_claim'] is None
    assert r['activation_quantization_explicit']==(mode in ('q8a','q8zen4','compat'))
    assert digest(path)==sha
    return {'tokens':ids,'precision':r}
results=[verify(a.tiny,TINY,m) for m in ('scalar','fast','q8a')]
results.append(verify(a.tiny,TINY,'scalar','f16','bf16'))
assert results[0]['tokens']==[9038]
if a.qwen:
    results.append(verify(a.qwen,QWEN,'q8zen4'))
    run('generate','--model',a.qwen,'--sha256',QWEN,'--mode','q8zen4','--max-tokens',1,'--k-precision','f16','--ids',1,ok=False)
if a.qwen3:
    results.append(verify(a.qwen3,QWEN3,'q8zen4',prompt='9707',generic=True))
if a.smol:
    results.append(verify(a.smol,SMOL,'q8zen4',prompt='1'))
for flag in ('--weight-dtype','--compute-dtype','--activation-dtype','--accumulator-dtype','--kv-type-k'):
    run('generate','--model','/no-model','--max-tokens',1,flag,'f16','--ids',1,ok=False)
results.append(verify(a.tiny,TINY,'scalar',explicit=False))
if a.dense:
    for mode in ('scalar','fast','fused','compat'):
        results.append(verify(a.dense,DENSE,mode,prompt='124894'))
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'mixed.gguf'
    run('requantize-gguf',a.tiny,path,TINY,2,'allow-lossy','all-linear')
    run('generate','--model',path,'--sha256',digest(path),'--context',17,'--max-tokens',1,'--ids',1,ok=False)
    row=verify(path,digest(path),'scalar',explicit=False,generic=True)
    assert row['precision']['artifact_identity_scope']=='observed-admitted-bytes-not-publisher-qualified'
    assert {g['ggml_type_code'] for g in row['precision']['weight_storage']['groups']}=={0,2,8}
    results.append(row)
    raw=a.tiny.read_bytes(); md,*_=parse(raw)
    keys=['llama.context_length','llama.rope.scaling.type','llama.rope.scaling.factor','llama.rope.scaling.original_context_length']
    path=Path(tmp)/'linear.gguf';path.write_bytes(rewrite(raw,[(keys[0],4,256),(keys[1],8,'linear'),(keys[2],6,2.),(keys[3],4,128)],drop=tuple(k for k in keys if k in md)))
    row=verify(path,digest(path),'scalar',rope='linear:2');assert row['precision']['rope_factor']==2
    results.append(row)
if a.moe:
    groups=expected_storage(a.moe,MOE)
    for cmd,mode in [('moe-run-ids','scalar'),('moe-run-ids-compat','moe-compat')]:
        q=run(cmd,a.moe,1,1)
        r=json.loads(next(l[len('ALTRA precision-state '):] for l in q.stderr.decode().splitlines() if l.startswith('ALTRA precision-state ')))
        assert r['model_sha256']==MOE and r['effective_mode']==mode
        assert {(g['role'],g['ggml_type_code']):[g['tensors'],g['packed_payload_bytes']] for g in r['weight_storage']['groups']}==groups
        results.append({'tokens':list(map(int,q.stdout.split())),'precision':r})
print(json.dumps({'actual_modes':results,'unsupported_selections_refused':True,'moe_real_artifact_tested':bool(a.moe)},indent=2))
