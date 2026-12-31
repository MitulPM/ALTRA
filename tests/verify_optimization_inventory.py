#!/usr/bin/env python3
import argparse, hashlib, json, pathlib, subprocess, re
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('model',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.model.resolve();sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==sha
def run(*args,code=0):
 r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=90)
 assert r.returncode==code,(args[:5],r.returncode,r.stderr[-1500:]);return r
schema=json.loads(run('feature-flags').stdout);flags={(x['command'],x['flag']):x for x in schema['flags']}
assert len(flags)==len(schema['flags'])
types={'--ctx-size':'integer','--batch-size':'integer','--ubatch-size':'integer','--kv-type-k':'enum','--kv-type-v':'enum','--activation-type':'enum','--kv-offload':'boolean','--flash-attn':'boolean','--rope-scaling':'enum','--context-shift':'boolean','--context-keep':'integer','--context-shift-drop':'integer','--spec-type':'enum','--draft-model':'path','--draft-sha256':'sha256','--draft-depth':'integer','--draft-context':'integer','--draft-threads':'integer','--draft-quant':'enum','--draft-device':'enum','--draft-kv':'enum','--draft-confidence-bp':'integer','--seed':'integer','--strict':'boolean','--deadline':'integer','--power-profile':'enum','--thermal-limit':'integer','--profile':'structured','--trace':'boolean','--no-cache':'boolean'}
help=run('generate','--help').stdout.decode()
for name,typ in types.items():
 row=flags['generate',name];assert row['value_type']==typ and name in help and row['active'] is None and row['requested'] is None and row['effective'] is None
for flag,options in [('--spec-type',['off','lookup','lookup-suffix','lookup-repeat','lookup-adaptive','separate']),('--draft-device',['cpu']),('--draft-quant',['q8-tokenizer-exact','q8-header-exact','q4k-converted-ffn-down']),('--draft-kv',['f32','f16','bf16']),('--kv-type-k',['f32','f16','bf16']),('--rope-scaling',['none','original']),('--power-profile',['inherit'])]:
 assert flags['generate',flag]['enum_values']==options
assert flags['generate','--deadline']['units']=='milliseconds' and flags['generate','--thermal-limit']['units']=='millidegrees-Celsius' and flags['generate','--draft-confidence-bp']['units']=='basis-points'
for flag,default in [('--batch-size',1),('--strict',True),('--trace',False),('--no-cache',True),('--thermal-limit',0),('--seed',0)]:
 assert flags['generate',flag]['typed_default']==default
# Actual shell completion in a fresh noninteractive shell, no startup edits.
bash=run('completion','bash').stdout.decode()
zsh=run('completion','zsh').stdout.decode()
for flag in types:assert flag in bash and flag in zsh
r=subprocess.run(['bash','--noprofile','--norc'],input=(bash+'\nCOMP_WORDS=(altra generate --draft-); COMP_CWORD=2; _altra_complete; printf "%s\\n" "${COMPREPLY[@]}"\n').encode(),capture_output=True,check=True,timeout=10)
assert {'--draft-model','--draft-sha256','--draft-depth','--draft-kv','--draft-device','--draft-confidence-bp'}<=set(r.stdout.decode().splitlines())
# A literal option spelling in user prompt is data, not a dispatch switch.
for text in ['--seed','--spec-type','--load-mode','--ram-limit']:
 r=run('generate','--model',m,'--sha256',sha,'--max-tokens',1,'--output','json','--prompt',text)
 assert json.loads(r.stdout)['schema']==1
 assert b'ALTRA optimization-state' not in r.stderr and b'ALTRA manual-memory-state' not in r.stderr
 assert text.encode() not in r.stderr
assert not run('generate','--model',m,'--sha256',sha,'--max-tokens',1,'--ids',1,'--seed',5,code=2).stdout
print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':sha,'scoped_typed_optimization_rows':len(types),'ordinary_help_complete':True,'actual_bash_completion':True,'zsh_generated_options':True,'literal_prompt_dispatch_regressions':4,'after_ids_flags_refused':True,'physical_claims':False}))
