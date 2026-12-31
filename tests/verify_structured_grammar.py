#!/usr/bin/env python3
"""Actual native Tiny constrained byte streaming. Independent schema/prefix oracle."""
import argparse, hashlib, itertools, json, math, os, re, select, signal, subprocess, time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('model',type=Path);a=p.parse_args()
b=str(a.binary.resolve());m=str(a.model.resolve());sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
with open(m,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==sha
try:
    import jsonschema
except ImportError:
    jsonschema=None

def serialize(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode('utf-8')
def all_values(s):
    t=s['type']
    if t=='boolean':return [False,True]
    if t=='null':return [None]
    if t=='string' or 'enum' in s:return s['enum']
    if t=='integer':return list(range(s['minimum'],s['maximum']+1))
    if t=='array':return [list(v) for n in range(s['minItems'],s['maxItems']+1) for v in itertools.product(all_values(s['items']),repeat=n)]
    keys=sorted(s['properties']);out=[]
    missing=object()
    for values in itertools.product(*[(all_values(s['properties'][k]) if k in s['required'] else [missing,*all_values(s['properties'][k])]) for k in keys]):
        out.append({k:v for k,v in zip(keys,values) if v is not missing})
    return out

def validate(value,s):
    t=s['type']
    if t=='boolean':return type(value) is bool
    if t=='null':return value is None
    if t=='string':return type(value) is str and value in s['enum']
    if t=='integer':return type(value) is int and (value in s['enum'] if 'enum' in s else s['minimum']<=value<=s['maximum'])
    if t=='array':return type(value) is list and s['minItems']<=len(value)<=s['maxItems'] and all(validate(v,s['items']) for v in value)
    return type(value) is dict and set(s['required'])<=value.keys()<=s['properties'].keys() and all(validate(v,s['properties'][k]) for k,v in value.items())

schema={'type':'object','properties':{'é':{'type':'string','enum':['é"\\\n','\\"']},'n':{'type':'integer','minimum':-1,'maximum':1},'flags':{'type':'array','items':{'type':'boolean'},'minItems':1,'maxItems':2},'maybe':{'type':'null'}},'required':['é','n','flags'],'additionalProperties':False}
array={'type':'array','items':{'type':'object','properties':{'v':{'type':'integer','enum':[-2,4]},'ok':{'type':'boolean'}},'required':['v','ok'],'additionalProperties':False},'minItems':0,'maxItems':2}
overlap={'type':'integer','enum':[1,10,11]}
escapes={'type':'object','properties':{'a"\\':{'type':'string','enum':['x\n\t\r\\"é','\u0000\u0001']},'b':{'type':'boolean'}},'required':['a"\\','b'],'additionalProperties':False}
# Use only finite validated schemas within the published native grammar cap.
def command(s,prompt=(1,),digest=sha):return [b,'constrain-json-stream',m,digest,json.dumps(s,ensure_ascii=False),'--',*map(str,prompt)]
results=[];branching=0;nonlowest=0;committed=0
for s in (schema,array,overlap,escapes):
    alternatives={serialize(v) for v in all_values(s)}
    r=subprocess.run(command(s),capture_output=True,timeout=150)
    assert r.returncode==0,(s,r.returncode,r.stderr[-1500:],r.stdout[-500:])
    lines=[json.loads(l) for l in r.stdout.splitlines()];cfg=lines[0];finish=lines[-1]
    assert cfg['type']=='config' and cfg['grammar']=='finite-json-schema-trie' and cfg['model_sha256']==sha
    assert cfg['alternatives']==len(alternatives) and cfg['max_content_tokens']==max(map(len,alternatives)),(s,cfg,alternatives)
    assert cfg['selection']=='masked-native-logit-argmax'
    prefix=b'';count=0;terminal=False
    for event in lines[1:-1]:
        assert event['index']==count and not terminal
        valid=[v for v in alternatives if v.startswith(prefix)]
        assert valid
        expected={v[len(prefix)]+3 for v in valid if len(v)>len(prefix)}
        if prefix in alternatives and expected:expected.add(2)
        actual={t['id']:t['logit'] for t in event['legal_logits']}
        assert actual.keys()==expected,(s,prefix,actual,expected)
        assert len(actual)==len(event['legal_logits']) and all(math.isfinite(x) for x in actual.values())
        best=min(actual,key=lambda k:(-actual[k],k))
        assert event['id']==best
        if len(actual)>1 and len(set(actual.values()))>1:branching+=1
        if best!=min(actual):nonlowest+=1
        piece=bytes.fromhex(event['visible_hex'])
        if best==2:
            assert event['type']=='terminal_eos' and not piece and prefix in alternatives;terminal=True
        else:
            assert event['type']=='token' and len(piece)==1 and piece[0]+3==best
            prefix+=piece;count+=1;committed+=1
            assert any(v.startswith(prefix) for v in alternatives)
    assert prefix in alternatives and finish['type']=='finish' and finish['schema_validated'] is True and finish['generated_tokens']==count
    assert finish['reason']==('terminal_eos' if terminal else 'terminal_leaf') and finish['content_sha256']==hashlib.sha256(prefix).hexdigest()
    value=json.loads(prefix.decode('utf-8'));assert validate(value,s)
    if jsonschema is not None:jsonschema.Draft202012Validator(s).validate(value)
    # Existing buffered route remains true native generation, not a formatter.
    legacy=subprocess.run([b,'constrain-json',m,json.dumps(s,ensure_ascii=False),'--','1'],capture_output=True,timeout=150)
    assert legacy.returncode==0 and legacy.stdout==prefix+b'\n',(s,legacy.stderr[-500:])
    results.append({'alternatives':len(alternatives),'bytes':count,'terminal':finish['reason'],'validated_output':value})
assert branching>0 and nonlowest>0, 'native logits must actually choose among distinct legal branches'
# Existing raw finite-token grammar remains exactly constrained.
r=subprocess.run([b,'constrain-ids','tiny',m,'[[9038],[2501]]','--','1'],capture_output=True,timeout=90)
assert r.returncode==0 and json.loads(r.stdout)['token_ids'] in ([9038],[2501])
legacy_schema={'type':'string','enum':['x'*40,*[str(i) for i in range(20)]]}
r=subprocess.run([b,'constrain-json',m,json.dumps(legacy_schema),'--','1'],capture_output=True,timeout=90)
assert r.returncode==0 and json.loads(r.stdout) in legacy_schema['enum'],r.stderr
# Early validation on absent model proves unsupported/oversized inputs do not
# accidentally succeed via a generated fallback or model admission path.
bad=[
 '{"type":"object","properties":{},"required":[]}',
 '{"type":"object","properties":{},"required":[],"additionalProperties":true}',
 '{"type":"object","properties":{},"required":["x"],"additionalProperties":false}',
 '{"type":"object","properties":{"x":{"type":"null"}},"required":["x","x"],"additionalProperties":false}',
 '{"type":"string","enum":["x","x"]}', '{"type":"integer","minimum":0,"maximum":100}',
 '{"type":"number","minimum":0,"maximum":1}', '{"type":"string"}', '{"type":"boolean","enum":[true]}',
 '{"type":"null","$ref":"x"}', '{"type":"null","type":"null"}', '{"type":"null"} {}',
 '{"type":"array","items":{"type":"boolean"},"minItems":1,"maxItems":4}',
 '{"type":"array","items":{"type":"integer","minimum":0,"maximum":7},"minItems":3,"maxItems":3}',
 '{"type":"object","properties":{"x":{"type":"null"},"x":{"type":"boolean"}},"required":[],"additionalProperties":false}',
]
for raw in bad:
    r=subprocess.run([b,'constrain-json-stream','/nonexistent-model-constrained-test.gguf',sha,raw,'--','1'],capture_output=True,timeout=20)
    assert r.returncode==2 and not r.stdout and b'Unsupported or oversized finite JSON schema' in r.stderr,(raw,r.stderr)
# Worst-case literal length must fit prompt+grammar context even if shorter
# alternatives would fit. No partial language pruning allowed.
big={'type':'array','items':{'type':'string','enum':['x'*26]},'minItems':3,'maxItems':3}
r=subprocess.run([b,'constrain-json-stream','/nonexistent-model-constrained-test.gguf',sha,json.dumps(big),'--',*(['1']*64)],capture_output=True)
assert r.returncode==2 and not r.stdout and b'context refused before model I/O' in r.stderr
wrong=subprocess.run(command(schema,digest='0'*64),capture_output=True,timeout=90);assert wrong.returncode==2 and not wrong.stdout and b'digest mismatch' in wrong.stderr
# Real incremental output and cancellation: wait for the first actual byte
# token, then signal at a safe decode boundary. Buffered imitation would
# finish normally before the first event and would fail this witness.
proc=subprocess.Popen(command(big),stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
seen=[]
try:
    end=time.monotonic()+90
    while time.monotonic()<end:
        assert select.select([proc.stdout],[],[],20)[0]
        line=proc.stdout.readline();assert line
        event=json.loads(line);seen.append(event)
        if event['type']=='token':break
    assert seen[-1]['type']=='token' and proc.poll() is None
    os.kill(proc.pid,signal.SIGINT)
    out,err=proc.communicate(timeout=90);seen.extend(json.loads(x) for x in out.splitlines())
    assert proc.returncode==130 and not any(e['type']=='finish' for e in seen),(proc.returncode,seen[-3:],err[-500:])
    assert b'discard partial output' in err and b'reason=sigint' in err
    match=re.search(rb'committed_count=(\d+)',err);assert match
    canceled_count=int(match.group(1));assert 0<canceled_count<seen[0]['max_content_tokens']
    assert canceled_count==sum(e['type']=='token' for e in seen)
finally:
    if proc.poll() is None:proc.kill();proc.wait()
print(json.dumps({'status':'passed','exact_model_sha256':sha,'structured_cases':results,'actual_committed_tokens':committed,'unequal_legal_logit_branches':branching,'nonlowest_legal_id_choices':nonlowest,'independent_schema_and_prefix_oracle':True,'third_party_jsonschema_validator_available':jsonschema is not None,'legacy_buffered_and_raw_unchanged':True,'refusals_before_model_io':len(bad)+1,'wrong_digest_refused':True,'incremental_cancellation_exit':130,'partial_committed_tokens_before_cancel':canceled_count,'partial_stream_has_no_finish':True}))
