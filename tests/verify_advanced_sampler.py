#!/usr/bin/env python3
"""Independent numeric oracle against actual native Tiny sampled logits/probabilities."""
import argparse, json, math, hashlib, subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('model',type=Path);a=p.parse_args()
b=str(a.binary.resolve());m=str(a.model.resolve())
with open(m,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()=='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
base=['--temperature','1','--seed','13','--top-k','3','--top-logprobs','3','--bias','10:1000','--bias','11:1000','--bias','12:1000','--ignore-eos']
hist=['1','10','11','12','10','11']
def sample(extra=(),steps=1):
    r=subprocess.run([b,'sample-ids','tiny',m,str(steps),*base,*extra,'--',*hist],capture_output=True,timeout=180)
    assert not r.returncode,r.stderr[-1000:]
    return [json.loads(x) for x in r.stdout.splitlines()]
def probs(rows):return {x['id']:math.exp(x['logprob']) for x in rows[1]['top_logprobs']}
def normalized(w):
    z=sum(w.values());return {k:v/z for k,v in w.items()}
def equal(actual,expected):
    assert actual.keys()==expected.keys(),(actual,expected)
    for k in expected:assert abs(actual[k]-expected[k])<1e-5,(actual,expected)
ordinary=sample();p0=probs(ordinary);assert p0.keys()=={10,11,12} and abs(sum(p0.values())-1)<1e-5
# Previous 10,11 was followed by 12; other IDs do not match the suffix.
dry=sample(['--dry-multiplier','0.7']);equal(probs(dry),normalized({k:v*math.exp(-0.7 if k==12 else 0) for k,v in p0.items()}))
assert dry[0]['advanced']['dry_active']
# Native raw adjusted logits need not be exported: probabilities at T=1
# yield their relative logarithms; entropy is invariant to the shift.
h=-sum(v*math.log(v) for v in p0.values());temp=0.6+0.8*(h/math.log(3))**2
warm=sample(['--dynatemp-range','0.4','--dynatemp-exponent','2']);equal(probs(warm),normalized({k:v**(1/temp) for k,v in p0.items()}))
assert warm[0]['advanced']['dynatemp_active']
# With threshold lower than all probabilities, XTC removes all but the
# lowest probability qualifying choice; it must not empty the support.
xtc=sample(['--xtc-probability','1','--xtc-threshold',str(min(p0.values())/2)])
assert probs(xtc)=={list(p0)[-1]:1.0} and xtc[0]['advanced']['xtc_active']
tau=0.5;mu=2*tau
kept={k:v for k,v in p0.items() if -math.log2(v)<=mu}
if not kept:kept={max(p0,key=p0.get):max(p0.values())}
micro=sample(['--mirostat-tau',str(tau),'--mirostat-eta','0.2']);equal(probs(micro),normalized(kept))
assert abs(micro[1]['mirostat_mu_after']-(mu-0.2*(-math.log2(micro[1]['probability'])-tau)))<1e-5
combined=['--dry-multiplier','0.7','--dynatemp-range','0.3','--xtc-probability','0.5','--xtc-threshold','0.01','--mirostat-tau','2','--mirostat-eta','0.2']
x=sample(combined,3);y=sample(combined,3);assert x==y and x[-1]['generated_tokens']==3
state=4
for token in x[1:-1]:
    state=max(0,min(64,state-0.2*(-math.log2(token['probability'])-2)))
    assert abs(token['mirostat_mu_after']-state)<1e-5
    assert token['id'] in {10,11,12}
for more in [['--dry-multiplier','11'],['--dry-base','2'],['--dry-multiplier','1','--dry-last-n','2'],['--dynatemp-range','1'],['--dynatemp-exponent','2'],['--xtc-probability','1.1'],['--xtc-threshold','0.2'],['--mirostat-tau','0'],['--mirostat-eta','0.1']]:
    r=subprocess.run([b,'sample-ids','tiny','/definitely-missing-sampler-model.gguf','1',*base,*more,'--','1'],capture_output=True)
    assert r.returncode==2 and not r.stdout and b'Invalid sampling arguments' in r.stderr,(more,r.stderr)
print(json.dumps({'status':'passed','real_model':'TinyStories Q8_0','numeric_oracles':['DRY','dynamic temperature','XTC','Mirostat v2'],'seeded_composition_repeatable':True,'adaptive_feedback_checked_all_three_steps':True,'invalid_arguments_refused_before_model_access':9,'baseline_support':p0}))
