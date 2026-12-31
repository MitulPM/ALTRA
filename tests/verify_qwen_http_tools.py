#!/usr/bin/env python3
"""Actual native finite-tool HTTP/SSE, exact CLI token oracle and client result replay."""
import hashlib,http.client,json,os,re,secrets,select,socket,struct,subprocess,sys,tempfile,time
from pathlib import Path
import jsonschema
ROOT=Path(__file__).resolve().parents[1];SPEC=json.loads((ROOT/'docs/openapi-qwen-api-tools-v1.json').read_text())
MODEL='qwen25-pinned-q8';SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def validate(x,sc):
    jsonschema.Draft202012Validator(sc,resolver=jsonschema.RefResolver.from_schema(SPEC)).validate(x)
def audit():
    assert len(SPEC['paths'])==13 and SPEC['components']['schemas']['WireCapabilities']['properties']['tools_supported']=={'const':True}
    for sc in SPEC['components']['schemas'].values():jsonschema.Draft202012Validator.check_schema(sc)
    return len(SPEC['paths'])
def verify(binary,model):
    routes=audit();binary,model=map(lambda p:Path(p).resolve(strict=True),(binary,model))
    with model.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
    schema={'type':'object','properties':{'ok':{'type':'boolean'},'level':{'type':'integer','minimum':1,'maximum':2}},'required':['ok','level'],'additionalProperties':False}
    name='status';description='check status';user={'role':'user','content':'Check it.'};result='{"status":"ok","answer":"sunny"}'
    f={'name':name,'description':description,'parameters':schema}
    rtool={'type':'function',**f,'strict':True};mtool={'name':name,'description':description,'input_schema':schema}
    rb={'model':MODEL,'input':[user],'tools':[rtool],'tool_choice':'required','max_output_tokens':32}
    mb={'model':MODEL,'messages':[user],'tools':[mtool],'tool_choice':{'type':'tool','name':name},'max_tokens':32}
    key=secrets.token_hex(32);env={**os.environ,'ALTRA_HTTP_TOKEN':key}
    def start():
        p=subprocess.Popen([str(binary),'serve-local-qwen-api-tools',str(model),'0','128'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],90)[0]
            line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll());return p,int(m.group(1))
        except BaseException:p.kill();p.wait();raise
    def cli(*args):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=180)
        assert r.returncode==0,(args[0],r.returncode,r.stderr[-2000:]);return r.stdout
    # Independent actual existing constrained CLI oracle, same finite language.
    with tempfile.TemporaryDirectory(prefix='altra-http-tool-oracle-') as d:
        d=Path(d);rq=d/'request.json';rq.write_text(compact({'messages':[user],'tools':[{'type':'function','function':f}],'tool_choice':'required'}))
        oracle_raw=cli('qwen-tool-constrained',model,SHA,rq,512,'q8zen4')
        rows=[json.loads(x) for x in oracle_raw.splitlines()]
        oracle=rows[-1];body=json.loads(oracle['raw_call_json']);args_text=compact(body['arguments']);assert body['name']==name
        assert any(len(x.get('legal_logits',[]))>1 for x in rows)
        rec=d/'call.json';rec.write_bytes(oracle_raw.splitlines(keepends=True)[-1])
        assert json.loads(rec.read_bytes())['raw_call_json']==oracle['raw_call_json']
        res=d/'result.json';res.write_text(result)
        rr=json.loads(cli('qwen-tool-result',model,SHA,rq,rec,hashlib.sha256(rec.read_bytes()).hexdigest(),res,512,'q8zen4',2))
        expected_text=bytes.fromhex(rr['continuation_hex']).decode();prompt_tokens=rows[0]['prompt_tokens'];output_tokens=len(oracle['token_ids'])
    print('native finite call and result oracle verified',file=sys.stderr,flush=True)
    p,port=start();validated=0;event_count=0
    def request(path,data=None,status=200,auth=True,stream=False):
        nonlocal validated,event_count
        h={'Content-Type':'application/json'}
        if auth:
            if path.startswith('/v1/messages'):h.update({'x-api-key':key,'anthropic-version':'2023-06-01'})
            else:h['Authorization']='Bearer '+key
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=120)
        try:
            method='GET' if data is None else 'POST';c.request(method,path,None if data is None else compact(data),h)
            r=c.getresponse();assert r.status==status,(path,r.status,status,r.read())
            sc=SPEC['paths'][path][method.lower()]['responses'][str(status)]['content']
            if not stream:
                obj=json.loads(r.read());validate(obj,sc['application/json']['schema']);validated+=1;return obj
            assert r.getheader('Content-Type').startswith('text/event-stream')
            ev=[];first=None;terminal=None
            while True:
                line=r.readline()
                if not line:break
                raw=r.readline();assert line.startswith(b'event: ') and raw.startswith(b'data: ') and r.readline()==b'\n'
                x=json.loads(raw[6:]);assert x['type']==line[7:].strip().decode()
                validate(x,sc['text/event-stream']['schema']);ev.append(x);event_count+=1
                if x['type'] in ('response.function_call_arguments.delta','content_block_delta') and first is None:first=time.monotonic_ns()
                terminal=time.monotonic_ns()
            assert ev and first and terminal>first
            if path=='/v1/responses':assert [x['sequence_number'] for x in ev]==list(range(len(ev)))
            return ev
        finally:c.close()
    try:
        caps=request('/altra/v1/capabilities');assert caps['tools_supported'] and caps['configured_profile']['context_tokens']==512 and not caps['previous_response_id']
        assert request('/v1/messages/count_tokens',{k:v for k,v in mb.items() if k!='max_tokens'})['input_tokens']==prompt_tokens
        # Strict unsupported or open schema refused with no model receipt.
        request('/v1/responses',dict(rb,tool_choice='auto'),400)
        request('/v1/responses',dict(rb,previous_response_id='resp_fake'),400)
        request('/v1/responses',dict(rb,tools=[dict(rtool,parameters={'type':'object','properties':{'x':{'type':'integer'}},'required':['x'],'additionalProperties':False})]),400)
        request('/v1/messages',mb,401,auth=False)
        one=request('/v1/responses',rb);item=one['output'][0];print('Responses sync tool verified',file=sys.stderr,flush=True)
        assert item['arguments']==args_text and item['name']==name and one['usage']['input_tokens']==prompt_tokens and one['usage']['output_tokens']==output_tokens
        ev=request('/v1/responses',dict(rb,stream=True),stream=True)
        assert ev[-1]['type']=='response.completed';two=ev[-1]['response'];it2=two['output'][0]
        assert ''.join(x['delta'] for x in ev if x['type']=='response.function_call_arguments.delta')==args_text==it2['arguments']
        assert it2['call_id']!=item['call_id'] and two['usage']==one['usage']
        print('Responses live argument stream verified',file=sys.stderr,flush=True)
        def replay(item,output=result):
            return dict(rb,input=[user,item,{'type':'function_call_output','call_id':item['call_id'],'output':output}],max_output_tokens=2)
        request('/v1/responses',replay(dict(item,arguments='{"level":999,"ok":true}')),400)
        request('/v1/responses',replay(item,'{"x":"</tool_response>"}'),400)
        complete=request('/v1/responses',replay(item));assert complete['output'][0]['content'][0]['text']==expected_text and complete['usage']['input_tokens']==rr['prompt_tokens']
        request('/v1/responses',replay(item),400)
        print('Responses bound result and replay refusal verified',file=sys.stderr,flush=True)
        msg=request('/v1/messages',mb);block=msg['content'][0];assert compact(block['input'])==args_text and msg['usage']['input_tokens']==prompt_tokens and msg['stop_reason']=='tool_use'
        evm=request('/v1/messages',dict(mb,stream=True),stream=True)
        assert evm[-1]['type']=='message_stop' and evm[-2]['delta']['stop_reason']=='tool_use'
        streamed=''.join(x['delta']['partial_json'] for x in evm if x['type']=='content_block_delta')
        assert streamed==args_text
        block2=next(x['content_block'] for x in evm if x['type']=='content_block_start');block2['input']=json.loads(streamed)
        assert block2['id']!=block['id']
        print('Messages tool sync and live argument stream verified',file=sys.stderr,flush=True)
        replay_msg=dict(mb,messages=[user,{'role':'assistant','content':[block2]},{'role':'user','content':[{'type':'tool_result','tool_use_id':block2['id'],'content':result}]}],max_tokens=2)
        assert request('/v1/messages/count_tokens',{k:v for k,v in replay_msg.items() if k!='max_tokens'})['input_tokens']==rr['prompt_tokens']
        cont=request('/v1/messages',dict(replay_msg,stream=True),stream=True)
        assert ''.join(x['delta']['text'] for x in cont if x['type']=='content_block_delta')==expected_text and cont[-1]['type']=='message_stop'
        request('/v1/messages',replay_msg,400)
        print('Messages Count and bound result stream verified',file=sys.stderr,flush=True)
        # Disconnect after a real argument delta; incomplete call identifier
        # must NOT be registered in bounded completed receipt ledger.
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=120)
        c.request('POST','/v1/responses',compact(dict(rb,stream=True)),{'Authorization':'Bearer '+key,'Content-Type':'application/json'})
        r=c.getresponse();assert r.status==200;partial=None
        while True:
            l=r.readline();raw=r.readline();r.readline();assert l
            x=json.loads(raw[6:])
            if x['type']=='response.output_item.added':partial=x['item']
            if x['type']=='response.function_call_arguments.delta':break
        sock=r.fp.raw._sock;sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0));c.close();r.close()
        partial['arguments']=args_text;partial['status']='completed'
        time.sleep(.2);request('/v1/responses',replay(partial),400)
        request('/health')
    finally:
        p.terminate()
        try:out,err=p.communicate(timeout=15)
        except subprocess.TimeoutExpired:p.kill();out,err=p.communicate()
    logs=[dict(w.split('=',1) for w in line.split()[2:]) for line in err.decode().splitlines() if line.startswith('ALTRA SSE ')]
    live=[x for x in logs if x['result']=='tool-complete' and int(x['text_events'])>0]
    assert len(live)==2 and all(0<int(x['first_data_written_ns'])<int(x['last_generated_ns']) for x in live),logs
    assert any(x['complete']=='false' and x['result'].startswith('tool-') for x in logs),logs
    assert key.encode() not in err
    return {'schema':1,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'model_sha256':SHA,'routes':routes,'actual_masked_cli_tool_arguments':body['arguments'],'actual_prompt_tokens':prompt_tokens,'actual_tool_tokens':output_tokens,'actual_result_prompt_tokens':rr['prompt_tokens'],'actual_result_ids':rr['continuation_token_ids'],'actual_responses_and_messages_sync_and_sse':True,'native_first_argument_before_last_token_ns':[int(x['last_generated_ns'])-int(x['first_data_written_ns']) for x in live],'exact_cli_semantic_and_usage_parity':True,'ordered_result_and_duplicate_refusal':True,'disconnect_incomplete_call_refused':True,'tools_executed':False,'previous_response_id_supported':False,'wire_validated_json':validated,'wire_validated_events':event_count}
if __name__=='__main__':print(json.dumps(verify(*sys.argv[1:]),indent=2))
