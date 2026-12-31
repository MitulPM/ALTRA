#!/usr/bin/env python3
"""Actual conditional candidate ranking, not a dedicated classifier architecture."""
import argparse,hashlib,json,math,subprocess
from pathlib import Path
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('model',type=Path);a=p.parse_args();b=a.binary.resolve();m=a.model.resolve()
with m.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==SHA

def call(*args,success=True):
    r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=100)
    assert (r.returncode==0)==success,(args[0],r.returncode,r.stderr)
    if not success:assert not r.stdout
    return r.stdout
prefix=[1,9038,2501];choices=[263,931,29892,727,471]
cmd=['decision-score',m,SHA,*prefix,'--choices',*choices]
raw=call(*cmd);assert raw==call(*cmd)
s=json.loads(raw);assert s['schema']==1 and s['artifact_sha256']==SHA and s['prefix_token_count']==3 and s['vocabulary']==32000
assert not s['learned_classifier'] and s['generated_tokens']==0
assert len(s['logits_f32le_sha256'])==64 and len(s['candidates'])==len(choices)
logits={r['id']:r['logit'] for r in s['candidates']};high=max(logits.values());weights={k:math.exp(v-high) for k,v in logits.items()};mass=sum(weights.values())
assert s['chosen_candidate']==min(choices,key=lambda k:(-logits[k],k))
assert abs(sum(r['candidate_set_probability'] for r in s['candidates'])-1)<1e-8
for r in s['candidates']:
    target=r['id'];assert abs(r['candidate_set_probability']-weights[target]/mass)<1e-6
    assert abs(r['full_vocabulary_probability']-math.exp(r['full_vocabulary_log_probability']))<1e-8
    # Existing teacher-forced path independently computes full-vocabulary score.
    oracle=[json.loads(v) for v in call('score',m,*prefix,target).splitlines()][-2]
    assert oracle['target']==target and abs(oracle['log_probability']-r['full_vocabulary_log_probability'])<2e-4,(oracle,r)
    assert oracle['rank']==r['full_vocabulary_rank'],(oracle,r)
changed=json.loads(call('decision-score',m,SHA,1,306,'--choices',*choices));assert changed['logits_f32le_sha256']!=s['logits_f32le_sha256']
for bad in ([m,'0'*64,*prefix,'--choices',*choices],['/missing-model',SHA,*prefix,'--choices',263,263],['/missing-model',SHA,*prefix,'--choices',32000,263],['/missing-model',SHA,*([1]*65),'--choices',263,931],['/missing-model',SHA,*prefix,'--choices',263]):
    call('decision-score',*bad,success=False)
with m.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
print(json.dumps({'schema':1,'status':'pass','binary_sha256':hashlib.sha256(b.read_bytes()).hexdigest(),'actual_model_sha256':SHA,'candidate_count':len(choices),'teacher_forced_reference_probability_and_rank_equal':True,'conditional_choice_probabilities_normalized':True,'fingerprint_repeatable_and_prefix_sensitive':True,'negative_cases':5,'no_learned_classifier_claim':True,'no_generation':True}))
