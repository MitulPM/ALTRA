#!/usr/bin/env python3
"""Actual native distributions and cross-token stops on pinned model bytes."""
import argparse, hashlib, json, math, subprocess, sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('tiny',type=Path);p.add_argument('--lfm',type=Path);a=p.parse_args()
b=str(a.binary.resolve());tiny=str(a.tiny.resolve());TSHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';LSHA='1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9'
def verified(path,sha):
    with open(path,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==sha
verified(tiny,TSHA)
def invoke(kind,path,sha,steps,args,ids,code=0):
    p=subprocess.run([b,'sample-ids',kind,path,str(steps),'--sha256',sha,*map(str,args),'--',*map(str,ids)],capture_output=True,timeout=300)
    assert p.returncode==code,(kind,args,p.returncode,p.stderr[-1000:])
    rows=[json.loads(x) for x in p.stdout.splitlines()]
    return rows,p.stderr

def sample(kind,path,sha,steps,args,ids):
    r,err=invoke(kind,path,sha,steps,args,ids)
    assert r[0]['type']=='config' and r[0]['verified_model_sha256']==sha
    assert r[0]['header_bound_to_mapping'] and r[-1]['type']=='finish'
    assert r[-1]['generated_tokens']==len(r)-2
    for token in r[1:-1]:
        assert token['type']=='token' and isinstance(token['id'],int)
        if token['logprob'] is not None:
            assert abs(math.exp(token['logprob'])-token['probability'])<1e-9
        top=token['top_logprobs']
        assert len(top)<=20 and all(top[i]['logprob']>=top[i+1]['logprob'] for i in range(len(top)-1))
    return r

def probs(r):return {x['id']:math.exp(x['logprob']) for x in r[1]['top_logprobs']}
def norm(w):
    z=sum(w.values());return {k:v/z for k,v in w.items()}
def ranked(p):return sorted(p,key=lambda k:(-p[k],k))
def oracle(p,order,k=0,minp=0,topp=1,typical=1):
    p=dict(p)
    for f in order.split(','):
        ids=ranked(p)
        if f=='top-k' and k:ids=ids[:k]
        elif f=='min-p' and minp:ids=[i for i in ids if p[i]>=max(p.values())*minp]
        elif f=='top-p' and topp<1:
            keep=[];total=0
            for i in ids:
                keep.append(i);total+=p[i]
                if total>=topp:break
            ids=keep
        elif f=='typical' and typical<1:
            h=-sum(v*math.log(v) for v in p.values());ids=sorted(ids,key=lambda i:(abs(-math.log(p[i])-h),i));keep=[];total=0
            for i in ids:
                keep.append(i);total+=p[i]
                if total>=typical:break
            ids=keep
        p=norm({i:p[i] for i in ids})
    return p

def same(actual,expected):
    assert actual.keys()==expected.keys(),(actual,expected)
    assert all(abs(actual[k]-expected[k])<1e-6 for k in actual),(actual,expected)

hist=[1,10,11,12,10,11]
base=['--seed',13,'--temperature',1,'--top-logprobs',20,'--bias','10:1000','--bias','11:1000','--bias','12:1000','--ignore-eos']
def tiny_run(extra=(),steps=1,flags=base):return sample('tiny',tiny,TSHA,steps,[*flags,*extra],hist)
r=tiny_run();p0=probs(r);assert p0.keys()=={10,11,12}
# Independent softmax oracle: remove base temperature from probabilities by
# exponentiation, because relative logit differences determine the softmax.
flags=[*base];flags[flags.index('--temperature')+1]=0.5
same(probs(tiny_run(flags=flags)),norm({i:v**2 for i,v in p0.items()}))
for arg,value,kw in [('--top-k',2,{'k':2}),('--min-p',0.8,{'minp':0.8}),('--top-p',0.5,{'topp':0.5}),('--typical-p',0.2,{'typical':0.2})]:
    same(probs(tiny_run([arg,value])),oracle(p0,'top-k,min-p,top-p,typical',**kw))
# Sigma=0 retains only exact maximum adjusted logits; independently compare
# actual max support from complete (three non-underflow) base probabilities.
sigma={i:v for i,v in p0.items() if v==max(p0.values())};same(probs(tiny_run(['--top-n-sigma',0])),norm(sigma))
order='typical,top-p,top-k,min-p';extra=['--sampler-order',order,'--top-k',2,'--top-p',0.4,'--typical-p',0.2,'--min-p',0.1]
custom=tiny_run(extra);same(probs(custom),oracle(p0,order,k=2,topp=0.4,typical=0.2,minp=0.1))
default=tiny_run(extra[2:]);same(probs(default),oracle(p0,'top-k,min-p,top-p,typical',k=2,topp=0.4,typical=0.2,minp=0.1));assert custom[1]['id']!=default[1]['id']
assert custom[0]['effective_sampler_order']=='bias,temperature,typical,top_p,top_k,min_p,seeded_draw'
assert custom[0]['sampler_order']=='bias,penalties,dry,sigma,temperature,typical,top_p,top_k,min_p,xtc,mirostat_v2'
assert custom[0]['profile']['effective']['effective_sampler_order']==custom[0]['effective_sampler_order']
pre,err=invoke('tiny',tiny,TSHA,1,[*base,*extra,'--preflight'],hist)
assert len(pre)==1 and pre[0]['type']=='preflight' and not pre[0]['payload_mapped'] and not pre[0]['runtime_validated']
assert pre[0]['verified_model_sha256'] is None and pre[0]['profile']==custom[0]['profile']
# A less restrictive configuration has a genuine multi-candidate draw. Keep
# seed and values constant across actual independent model invocations.
seedflags=['--seed',77,'--temperature',0.9,'--top-k',8,'--top-p',0.95,'--min-p',0.01,'--typical-p',0.9,'--top-n-sigma',4,'--sampler-order','top-k,typical,min-p,top-p']
x=sample('tiny',tiny,TSHA,4,seedflags,[1]);y=sample('tiny',tiny,TSHA,4,seedflags,[1]);assert x==y
assert any(t['probability']<1 for t in x[1:-1])
# Suppression changes only reporting, not model output or seed behavior.
quiet=sample('tiny',tiny,TSHA,4,[*seedflags,'--no-logprobs'],[1]);assert [t['id'] for t in quiet[1:-1]]==[t['id'] for t in x[1:-1]]
assert all(t['logprob'] is None and t['probability'] is None and t['top_logprobs']==[] for t in quiet[1:-1])
raw=subprocess.run([b,'generate','--model',tiny,'--sha256',TSHA,'--max-tokens','3','--ids','1'],capture_output=True,timeout=60);assert raw.returncode==0
real_g=sample('tiny',tiny,TSHA,3,[],[1]);assert [t['id'] for t in real_g[1:-1]]==list(map(int,raw.stdout.splitlines()))
assert real_g[0]['effective_sampler_order']=='greedy_argmax'
# Bad inputs fail before opening a deliberately absent model. No config or
# completion events are emitted for invalid combinations or identity syntax.
bad=[['--context',2],['--context',129],['--no-logprobs','--top-logprobs',1],['--sampler-order','top-k,min-p,top-p,typical'],['--temperature',1,'--sampler-order','top-k,top-p,top-p,typical'],['--temperature',1,'--dynatemp-range',0.1,'--sampler-order',order]]
for opts in bad:
    rows,err=invoke('tiny','/absolutely-missing-sampling-contract.gguf',TSHA,3,opts,[1,2],2);assert not rows and b'Invalid sampling arguments' in err
wrong,err=invoke('tiny',tiny,'0'*64,2,[],[1],2);assert not wrong and b'digest mismatch' in err

def cross_boundary(parts):
    full=b''.join(parts);offset=0
    # Search actual emitted adjacent nonempty pieces; ensure the first occurrence
    # of a stop spans a token boundary and ends no later than the next token.
    for i,left in enumerate(parts):
        boundary=offset+len(left);offset=boundary
        if not left:continue
        for j in range(i+1,len(parts)):
            right=parts[j]
            if not right:continue
            for l in range(1,min(len(left),8)+1):
                for r in range(1,min(len(right),8)+1):
                    stop=left[-l:]+right[:r];pos=full.find(stop)
                    if pos==boundary-l and pos<boundary<pos+len(stop):return stop,pos,j+1
            break
    raise AssertionError(('no actual cross-token stop witness',parts))

def lifecycle(kind,path,sha,prompt,context,eos,fast=()):
    common=['--context',context,*fast,'--top-logprobs',4,'--ignore-eos']
    baseline=sample(kind,path,sha,4,common,prompt)
    assert baseline[0]['profile']['effective']['sampler_context']==context
    assert baseline[0]['profile']['effective']['allocated_context']==(128 if kind=='tiny' else context)
    assert baseline[-1]['reason']=='length' and len(baseline)==6
    parts=[bytes.fromhex(t['visible_hex']) for t in baseline[1:-1]];stop,pos,stop_count=cross_boundary(parts)
    stopped=sample(kind,path,sha,4,[*common,'--stop-hex',stop.hex()],prompt)
    assert stopped[-1]['reason']=='stop_sequence' and stopped[-1]['generated_tokens']==stop_count
    assert [t['id'] for t in stopped[1:-1]]==[t['id'] for t in baseline[1:1+stop_count]]
    visible=b''.join(bytes.fromhex(t['visible_hex']) for t in stopped[1:]);assert visible==b''.join(parts)[:pos] and stop not in visible
    end=sample(kind,path,sha,3,['--context',context,*fast,'--bias',f'{eos}:100000'],prompt)
    assert end[1]['id']==eos and end[-1]['reason']=='eos' and end[-1]['generated_tokens']==1
    ignored=sample(kind,path,sha,2,['--context',context,*fast,'--bias',f'{eos}:100000','--ignore-eos'],prompt)
    assert [t['id'] for t in ignored[1:-1]]==[eos,eos] and ignored[-1]['reason']=='length'
    late,err=invoke(kind,path,sha,3,['--context',context,'--deadline-ms',1,*fast],prompt,124)
    assert late[-1]['type']=='finish' and late[-1]['reason']=='deadline' and late[-1]['generated_tokens']==0
    assert b'reason=deadline' in err and not any(t['type']=='token' for t in late)
    return {'kind':kind,'exact_sha256':sha,'logical_context':context,'actual_allocated_context':baseline[0]['profile']['effective']['allocated_context'],'actual_stop_hex':stop.hex(),'actual_cross_token_position':pos,'committed_tokens_at_stop':stop_count,'length_eos_ignore_eos_deadline':True}
results=[lifecycle('tiny',tiny,TSHA,[1,9038,2501],8,2)]
if a.lfm:
    print(json.dumps({'stage':'tiny-runtime-passed','actual_probability_oracle':True,'preflight_profile_equal':True,'seeded_reproducibility':True,'optional_logprobs':True,'models':results}),file=sys.stderr,flush=True)
    l=str(a.lfm.resolve());verified(l,LSHA)
    results.append(lifecycle('lfm',l,LSHA,[124894,72,585],256,124900,['--fast']))
    print(json.dumps({'stage':'dense-runtime-stop-context-deadline-passed','model':results[-1]}),file=sys.stderr,flush=True)
    sf=['--seed',77,'--temperature',1.5,'--top-k',8,'--top-p',0.99,'--min-p',0.001,'--typical-p',0.99,'--top-n-sigma',6,'--sampler-order','top-k,typical,min-p,top-p','--context',256,'--fast','--top-logprobs',4]
    one=sample('lfm',l,LSHA,2,sf,[124894]);two=sample('lfm',l,LSHA,2,sf,[124894]);assert one==two
    assert one[0]['effective_sampler_order']=='sigma,top_k,temperature,typical,min_p,top_p,seeded_draw'
    assert any(t['probability']<1 and len(t['top_logprobs'])>1 for t in one[1:-1]), 'dense seeded path never had a stochastic choice'
    results[-1]['seeded_actual_repeatability']=True
print(json.dumps({'status':'passed','actual_tiny_probability_oracle':['temperature','top-k','top-p','min-p','typical','top-n-sigma','permutation'],'custom_order_changes_sampled_id':True,'preflight_effective_profile_matches_actual':True,'deterministic_and_seeded_reproducible':True,'optional_logprob_report':True,'models':results}))
