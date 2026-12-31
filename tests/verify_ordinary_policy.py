#!/usr/bin/env python3
"""Installed native scoped typed K/V and linear RoPE ordinary routes."""
import argparse, hashlib, json, os, subprocess, tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse,rewrite
p=argparse.ArgumentParser()
p.add_argument('--binary',required=True,type=Path); p.add_argument('--tiny',required=True,type=Path)
p.add_argument('--qwen',type=Path)
a=p.parse_args()
binary=str(a.binary.resolve()); tiny=str(a.tiny.resolve())
TINY='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
QWEN='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def sha(b):return hashlib.sha256(b).hexdigest()
raw=Path(tiny).read_bytes(); assert sha(raw)==TINY
env={k:v for k,v in os.environ.items() if not k.startswith('ALTRA_GENERATE_')}
def invoke(*args,ok=True,env=env):
    q=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=180,env=env)
    assert (q.returncode==0)==ok,(args[:8],q.returncode,q.stdout[:300],q.stderr[-1000:])
    if not ok: assert not q.stdout
    return q
def receipt(q,prefix):
    return json.loads(next(line[len(prefix):] for line in q.stderr.decode().splitlines() if line.startswith(prefix)))
def witness(model,digest,mode,k,v,prompt,context,steps):
    source=invoke('llama-kv-run-ids',model,digest,context,steps,k,v,*prompt)
    actual=invoke('generate','--model',model,'--sha256',digest,'--mode',mode,'--context',context,'--max-tokens',steps,'--k-precision',k,'--v-precision',v,'--output','json','--ids',*prompt)
    expected=json.loads(source.stdout); data=json.loads(actual.stdout)
    assert data['token_ids']==expected['token_ids']
    st=receipt(actual,'ALTRA policy-storage '); rc=receipt(actual,'ALTRA feature-state ')
    assert st['reserved_kv_payload_bytes']==expected['reserved_kv_payload_bytes']
    assert st['allocated_kv_payload_bytes']==expected['allocated_kv_payload_bytes']
    assert st['K_precision']==rc['active']['kv_key_precision']==k and st['V_precision']==rc['active']['kv_value_precision']==v
    assert st['prefill_batch']==st['decode_batch']==1 and st['no_truncation'] and st['no_context_reset']
    return {'tokens':data['token_ids'],'storage':st,'feature_state':rc}
rows=[]
for k,v in [('f32','bf16'),('f16','bf16'),('bf16','f16')]:
    rows.append(witness(tiny,TINY,'scalar',k,v,[1,9038,2501],17,2))
if a.qwen:
    qp=str(a.qwen.resolve())
    invoke('generate','--model',qp,'--sha256',QWEN,'--mode','q8zen4','--context',17,'--max-tokens',2,'--k-precision','f16','--v-precision','bf16','--ids',9707,ok=False)
    q=invoke('generate','--model',qp,'--sha256',QWEN,'--mode','q8zen4','--context',17,'--max-tokens',2,'--ids',9707)
    baseline=invoke('llama-kv-run-ids',qp,QWEN,17,2,'f32','f32',9707)
    assert list(map(int,q.stdout.split()))==json.loads(baseline.stdout)['token_ids']
    assert receipt(q,'ALTRA feature-state ')['active']['kv_key_precision']=='f32'
    rows.append({'qwen_default_f32_tokens':list(map(int,q.stdout.split())),'qwen_non_f32_refused':True})
q=invoke('generate','--model',tiny,'--sha256',TINY,'--context',17,'--max-tokens',3,'--ids',1)
assert list(map(int,q.stdout.split()))==[9038,2501,263]
assert receipt(q,'ALTRA feature-state ')['active']['kv_key_precision']=='f32'
with tempfile.TemporaryDirectory(prefix='altra-ordinary-policy-') as tmp:
    profile=Path(tmp)/'test.altra-profile'
    profile.write_text('ALTRA_PROFILE_V1\ncontext=17\nmax-tokens=2\nmode=scalar\nk-precision=f16\nv-precision=bf16\n')
    q=invoke('generate','--env','--config',profile,'--model',tiny,'--sha256',TINY,'--k-precision','bf16','--output','json','--ids',1,9038,2501,env=dict(env,ALTRA_GENERATE_K_PRECISION='f32',ALTRA_GENERATE_V_PRECISION='f16'))
    s=receipt(q,'ALTRA policy-storage ')
    assert s['K_precision']=='bf16' and s['V_precision']=='f16'
    assert json.loads(q.stdout)['token_ids']==rows[2]['tokens']
    md,ts,_,_,base,_=parse(raw)
    keys=['llama.context_length','llama.rope.scaling.type','llama.rope.scaling.factor','llama.rope.scaling.original_context_length']
    for factor in (2,4):
        artifact=Path(tmp)/'derived.gguf'
        body=rewrite(raw,[(keys[0],4,128*factor),(keys[1],8,'linear'),(keys[2],6,float(factor)),(keys[3],4,128)],drop=tuple(k for k in keys if k in md))
        artifact.write_bytes(body); digest=sha(body)
        policy=f'linear:{factor}'
        baseline=json.loads(invoke('llama-rope-run',artifact,digest,policy,16,2,1,306,1724).stdout)
        q=invoke('generate','--model',artifact,'--sha256',digest,'--rope',policy,'--context',16,'--max-tokens',2,'--output','json','--ids',1,306,1724)
        storage=receipt(q,'ALTRA policy-storage ')
        assert json.loads(q.stdout)['token_ids']==baseline['token_ids']
        assert storage['rope_factor']==factor and storage['allocated_kv_payload_bytes']==baseline['allocated_kv_bytes']
        rows.append({'rope':policy,'tokens':baseline['token_ids'],'storage':storage})
        invoke('generate','--model',artifact,'--sha256',digest,'--rope',f'linear:{4 if factor==2 else 2}','--context',16,'--max-tokens',2,'--ids',1,ok=False)
        invoke('generate','--model',artifact,'--sha256',digest,'--context',16,'--max-tokens',2,'--ids',1,ok=False)
for opts in [['--k-precision','q4'],['--rope','linear:8'],['--flash-attn','true'],['--context-shift','true'],['--prefill-batch','8'],['--mode','fast','--v-precision','f16'],['--sha256',QWEN,'--k-precision','f16']]:
    invoke('generate','--model','/nonexistent/model.gguf','--max-tokens','2',*opts,'--ids','1',ok=False)
print(json.dumps({'qualified_real_routes':rows,'default_f32_frozen_tokens':[9038,2501,263],'unsupported_combinations_refused':True},indent=2))
