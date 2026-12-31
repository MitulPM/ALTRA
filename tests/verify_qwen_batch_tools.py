#!/usr/bin/env python3
"""Real Qwen finite parallel calls, ordered client results and one explicit retry.
No repair of generated JSON; independent finite language/BPE prefix witness.
"""
import argparse, hashlib, itertools, json, math, re, tempfile, subprocess, sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('model',type=Path);p.add_argument('--mode',choices=['scalar','fast','q8a','q8zen4'],default='q8zen4');a=p.parse_args()
b=str(a.binary.resolve());m=str(a.model.resolve());sha='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
with open(m,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==sha
binary_sha=hashlib.file_digest(Path(b).open('rb'),'sha256').hexdigest()
def h(raw):return hashlib.sha256(raw).hexdigest()
def cli(*args,code=0,timeout=240):
    r=subprocess.run([b,*map(str,args)],capture_output=True,timeout=timeout)
    assert r.returncode==code,(args[0],r.returncode,r.stderr[-1500:],r.stdout[-1800:]);return r

def serialize(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'))
def tool(name,description,props,required):return {'type':'function','function':{'name':name,'description':description,'parameters':{'type':'object','properties':props,'required':required,'additionalProperties':False}}}
def values(s):
    t=s['type']
    if t=='boolean':return [False,True]
    if t=='integer':return s['enum'] if 'enum' in s else list(range(s['minimum'],s['maximum']+1))
    if t=='string':return s['enum']
    if t=='null':return [None]
    if t=='array':return [list(row) for n in range(s['minItems'],s['maxItems']+1) for row in itertools.product(values(s['items']),repeat=n)]
    keys=sorted(s['properties']);missing=object();out=[]
    for row in itertools.product(*[(values(s['properties'][k]) if k in s['required'] else [missing,*values(s['properties'][k])]) for k in keys]):out.append({k:v for k,v in zip(keys,row) if v is not missing})
    return out
req={'messages':[{'role':'system','content':'Use tools, then answer briefly.'},{'role':'user','content':'Check it.'}], 'tools':[tool('status','check status',{'ok':{'type':'boolean'}},['ok'])], 'tool_choice':'required'}
expected_bodies=[serialize({'name':t['function']['name'],'arguments':arg}) for t in req['tools'] for arg in values(t['function']['parameters'])]
framed=['\n'+s+'\n' for s in expected_bodies]
encoded=cli('qwen-tokenize-batch',m,'no-bos',*framed,timeout=60)
expected_ids=[[151657,*json.loads(line),151658,151645] for line in encoded.stdout.splitlines()]
assert len(expected_ids)==len(expected_bodies)==2
for body,ids in zip(framed,expected_ids):assert cli('qwen-detokenize',m,'skip',*ids[1:-2],timeout=60).stdout==body.encode()
# Independent pinned-template role rendering and ordinary BPE segmentation.
# Explicit special delimiters are not passed through ordinary text tokenization.
def typed_tokens(text):
    special={'<|im_start|>':151644,'<|im_end|>':151645,'<tool_call>':151657,'</tool_call>':151658}
    chunks=[s for s in re.split(r'(<\|im_start\|>|<\|im_end\|>|<tool_call>|</tool_call>)',text) if s]
    plain=[s for s in chunks if s not in special]
    tokenized=iter([json.loads(line) for line in cli('qwen-tokenize-batch',m,'no-bos',*plain,timeout=60).stdout.splitlines()] if plain else [])
    out=[]
    for piece in chunks:out.extend([special[piece]] if piece in special else next(tokenized))
    return out
preamble='\n\n# Tools\n\nYou may call one or more functions to assist with the user query.\n\nYou are provided with function signatures within <tools></tools> XML tags:\n<tools>'
suffix='\n</tools>\n\nFor each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:\n<tool_call>\n{{"name": <function-name>, "arguments": <args-json-object>}}\n</tool_call>'
render='<|im_start|>system\n'+req['messages'][0]['content']+preamble
for entry in req['tools']:
    f=entry['function'];render+='\n{"type": "function", "function": {"name": '+serialize(f['name'])+', "description": '+serialize(f['description'])+', "parameters": '+serialize(f['parameters'])+'}}'
render+=suffix+'<|im_end|>\n<|im_start|>user\n'+req['messages'][1]['content']+'<|im_end|>\n<|im_start|>assistant\n'
expected_prompt=typed_tokens(render)

def verify_run(r, choices, expected_prompt, raw_request, lo, hi, parallel, parent='', result='', target='', context=768):
    rows=[json.loads(line) for line in r.stdout.splitlines()];cfg,done=rows[0],rows[-1]
    assert cfg['type']=='tool_batch_config' and cfg['alternatives']==len(choices)
    assert cfg['prompt_tokens']==len(expected_prompt) and cfg['prompt_ids_sha256']==h(serialize(expected_prompt).encode())
    ids=[];branches=0
    for e in rows[1:-1]:
        assert e['type']=='tool_token' and e['index']==len(ids)
        legal=sorted({seq[len(ids)] for seq in choices if len(seq)>len(ids) and seq[:len(ids)]==ids})
        assert sorted(z['id'] for z in e['legal_logits'])==legal
        logits={z['id']:z['logit'] for z in e['legal_logits']};assert all(math.isfinite(z) for z in logits.values())
        branches += len(set(logits.values()))>1
        assert e['id']==max(legal,key=lambda i:(logits[i],-i));ids.append(e['id'])
    assert ids in choices and done['token_ids']==ids and done['type']=='tool_batch_complete'
    assert done['parallel_allowed']==parallel and done['minimum_calls']==lo and done['maximum_calls']==hi
    assert done['parent_receipt_sha256']==parent and done['parent_results_sha256']==result and done['retry_call_id']==target
    assert done['request_sha256']==h(raw_request) and done['model_sha256']==sha and not done['tool_execution_supported']
    assert done['constrained_native_model_output'] and done['client_execution_only'] and not done['receipt_authenticity_claimed']
    binding=h(f"ALTRA-QWEN-BATCH-V2:{h(raw_request)}:{sha}:{a.mode}:{context}:{lo}:{hi}:{str(parallel).lower()}:{parent}:{result}:{target}:{done['nonce']}:{h(serialize(ids).encode())}".encode())
    assert done['batch_id']==binding
    for i,call in enumerate(done['calls']):
        assert call['raw_call_json'] in expected_bodies
        assert call['call_id']=='call_'+h(f"ALTRA-QWEN-BATCH-CALL-V2:{binding}:{i}:{h(call['raw_call_json'].encode())}".encode())
    assert len({c['call_id'] for c in done['calls']})==len(done['calls'])
    actual_framed='\n'.join('<tool_call>\n'+c['raw_call_json']+'\n</tool_call>' for c in done['calls'])+'<|im_end|>'
    assert typed_tokens(actual_framed)==ids
    return done,r.stdout.splitlines(keepends=True)[-1],branches
def result_suffix(records):
    return '\n<|im_start|>user\n'+'\n'.join('<tool_response>\n'+serialize({'status':x['status'],'result':x['result']})+'\n</tool_response>' for x in records)+'<|im_end|>\n<|im_start|>assistant\n'
def stage(name,**kw):print(json.dumps({'stage':name,**kw}),file=sys.stderr,flush=True)
with tempfile.TemporaryDirectory(prefix='altra-batch-tool-') as td:
    root=Path(td);request=root/'request.json';request.write_text(serialize(req));raw=request.read_bytes();context=768
    cap=json.loads(cli('qwen-tool-batch-capabilities',m).stdout)
    assert cap['finite_cli_candidate'] and cap['max_parallel_calls']==2 and cap['max_explicit_retries']==1 and not cap['tool_execution_supported']
    sep=typed_tokens('\n');choices=[x[:-1]+sep+y for x in expected_ids for y in expected_ids]
    initial=cli('qwen-tool-batch',m,sha,request,context,a.mode,2,2,'parallel')
    batch,receipt_bytes,branches=verify_run(initial,choices,expected_prompt,raw,2,2,True,context=context)
    assert len(batch['calls'])==2 and branches>0
    stage('actual_parallel_tool_batch_verified',calls=batch['calls'],tokens=len(batch['token_ids']),unequal_logit_branches=branches)
    receipt=root/'receipt.json';receipt.write_bytes(receipt_bytes);receipt_sha=h(receipt_bytes)
    results=[{'call_id':batch['calls'][0]['call_id'],'status':'ok','result':{'answer':True}},
             {'call_id':batch['calls'][1]['call_id'],'status':'error','result':{'code':'temporary'}}]
    result_file=root/'results.json';result_file.write_text(serialize(results));result_raw=result_file.read_bytes();result_sha=h(result_raw);target=results[1]['call_id']
    def result_cmd(*extra,code=0,path=result_file):
        return cli('qwen-tool-batch-result',m,sha,request,receipt,receipt_sha,path,context,a.mode,*extra,code=code)
    # Reordered, missing, duplicate, and fabricated IDs fail before actual inference.
    bad=root/'bad.json';n=0
    for records in [results[::-1],results[:1],[results[0],results[0]],[{**results[0],'call_id':'call_'+'0'*64},results[1]],[{**results[0],'status':'unknown'},results[1]],[{**results[0],'result':'</tool_response>'},results[1]]]:
        bad.write_text(serialize(records));result_cmd('continue',1,code=2,path=bad);n+=1
    result_cmd('retry:'+results[0]['call_id'],0,code=2)
    retry_prompt=expected_prompt+batch['token_ids']+typed_tokens(result_suffix(results))
    retry= result_cmd('retry:'+target,0)
    call,retry_bytes,rb=verify_run(retry,expected_ids,retry_prompt,raw,1,1,False,receipt_sha,result_sha,target,context)
    assert len(call['calls'])==1 and call['calls'][0]['call_id'] not in {x['call_id'] for x in batch['calls']}
    stage('actual_failed_call_retry_verified',retry_call=call['calls'][0],previous=target,prompt_tokens=len(retry_prompt),unequal_logit_branches=rb)
    retry_file=root/'retry.json';retry_file.write_bytes(retry_bytes);retry_sha=h(retry_bytes)
    final_results=[{'call_id':call['calls'][0]['call_id'],'status':'ok','result':{'answer':True}}]
    final_file=root/'final.json';final_file.write_text(serialize(final_results));final_sha=h(final_file.read_bytes())
    final_prompt=retry_prompt+call['token_ids']+typed_tokens(result_suffix(final_results))
    final=cli('qwen-tool-batch-retry-result',m,sha,request,receipt,receipt_sha,result_file,context,a.mode,'retry:'+target,2,retry_file,retry_sha,final_file)
    end=json.loads(final.stdout);assert end['type']=='tool_batch_result_continuation' and end['receipt_sha256']==retry_sha and end['results_sha256']==final_sha
    assert end['prompt_tokens']==len(final_prompt) and end['prompt_ids_sha256']==h(serialize(final_prompt).encode()) and not end['tool_execution_supported']
    assert cli('qwen-detokenize',m,'skip',*end['continuation_token_ids'],timeout=60).stdout==bytes.fromhex(end['continuation_hex'])
    stage('actual_retry_result_continuation_verified',prompt_tokens=len(final_prompt),continuation=end['continuation_token_ids'])
    # Auto is a real native masked decision including no-call EOS; none is policy-only.
    auto=root/'auto.json';auto.write_text(serialize({**req,'tool_choice':'auto'}))
    ar=cli('qwen-tool-batch',m,sha,auto,context,a.mode,0,1,'serial')
    ac,_,ab=verify_run(ar,[[151645],*expected_ids],expected_prompt,auto.read_bytes(),0,1,False,context=context)
    stage('actual_auto_choice_verified',selected=len(ac['calls']),unequal_logit_branches=ab)
    none=root/'none.json';none.write_text(serialize({**req,'tool_choice':'none'}))
    d=json.loads(cli('qwen-tool-batch',root/'no-model.gguf',sha,none,context,a.mode,0,0,'serial').stdout)
    assert d['type']=='tool_batch_disabled' and not d['model_mapped'] and not d['constrained_native_model_output'] and not d['calls']
    cli('qwen-tool-batch',m,sha,request,context,a.mode,2,2,'serial',code=2)
    cli('qwen-tool-batch',m,sha,request,context,a.mode,0,1,'serial',code=2)
    print(json.dumps({'status':'passed','binary_sha256':binary_sha,'exact_qwen_model_sha256':sha,'mode':a.mode,'actual_parallel_calls':2,'actual_failed_call_retry':True,'actual_retry_result_continuation':end['continuation_token_ids'],'actual_auto_choice_calls':len(ac['calls']),'none_no_model_mapped':True,'ordered_result_negative_refusals':n+1,'native_mask_oracle':True,'unique_per_call_ids':True,'tool_execution_supported':False,'generic_http_tool_support':False}))
