#!/usr/bin/env python3
"""Actual Qwen3 sync/live channels, raw and exact CLI parity, open cap and RST refusal."""
import hashlib,http.client,json,os,re,secrets,select,socket,struct,subprocess,sys,tempfile,time
from pathlib import Path
import jsonschema
ROOT=Path(__file__).resolve().parents[1];SPEC=json.loads((ROOT/'docs/openapi-qwen3-reasoning-v1.json').read_text())
MODEL='qwen3-pinned-q8';SHA='9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031'
def digest(x):return hashlib.sha256(x.encode()).hexdigest()
def check(x,sc):jsonschema.Draft202012Validator(sc,resolver=jsonschema.RefResolver.from_schema(SPEC)).validate(x)
def audit():
    assert set(SPEC['paths'])=={'/health','/altra/v1/models','/altra/v1/capabilities','/altra/v1/generate','/v1/models','/v1/chat/completions'}
    source=(ROOT/'src/http_qwen3_reasoning.blood').read_text()
    for r in ('Health','Models','Capabilities','OpenAIModels','OpenAIChatCompletions','Generate'):assert '.'+r in source
    for sc in SPEC['components']['schemas'].values():jsonschema.Draft202012Validator.check_schema(sc)
    return len(SPEC['paths'])
def verify(binary,model):
    routes=audit();binary,model=map(lambda p:Path(p).resolve(strict=True),(binary,model))
    assert hashlib.file_digest(model.open('rb'),'sha256').hexdigest()==SHA
    oracle=[]
    cases=[('What is 1+1? Answer briefly.',True,112),('What is 1+1? Answer briefly.',False,12),('Say hi.',True,32)]
    with tempfile.TemporaryDirectory(prefix='altra-qwen3-http-') as d:
        r=Path(d)/'req.json'
        for prompt,thinking,n in cases:
            r.write_text(json.dumps({'messages':[{'role':'user','content':prompt}],'enable_thinking':thinking,'add_generation_prompt':True}))
            c=subprocess.run([str(binary),'qwen3-reasoning',str(model),SHA,str(r),'512',str(n)],capture_output=True,timeout=180)
            assert c.returncode==0,(c.returncode,c.stderr[-1000:]);oracle.append(json.loads(c.stdout))
    print('actual native Qwen3 CLI oracle 3 cases',file=sys.stderr,flush=True)
    key=secrets.token_hex(32);p=subprocess.Popen([str(binary),'serve-local-qwen3-reasoning',str(model),'0','64'],env={**os.environ,'ALTRA_HTTP_TOKEN':key},stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    validated=0;events=0;receipts=[]
    try:
        assert select.select([p.stderr],[],[],90)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll());port=int(m.group(1))
        def request(path,data=None,status=200,auth=True,stream=False,external=False):
            nonlocal validated,events
            h={'Content-Type':'application/json'}
            if auth:h['Authorization']='Bearer '+key
            method='GET' if data is None else 'POST';c=http.client.HTTPConnection('127.0.0.1',port,timeout=120)
            try:
                c.request(method,path,None if data is None else json.dumps(data),h);r=c.getresponse()
                assert r.status==status,(path,r.status,status,r.read())
                assert r.getheader('Cache-Control')=='no-store' and r.getheader('Access-Control-Allow-Origin') is None
                if external:return json.loads(r.read())
                sc=SPEC['paths'][path][method.lower()]['responses'][str(status)]['content']
                if not stream:
                    o=json.loads(r.read());check(o,sc['application/json']['schema']);validated+=1;return o
                assert r.getheader('Content-Type').startswith('text/event-stream')
                ev=[];done=False;first=None;last=None
                while True:
                    line=r.readline()
                    if not line:break
                    assert line.startswith(b'data: ') and r.readline()==b'\n'
                    raw=line[6:].strip()
                    if raw==b'[DONE]':done=True;last=time.monotonic_ns();break
                    x=json.loads(raw);check(x,sc['text/event-stream']['schema']);events+=1;ev.append(x)
                    if x.get('choices') and x['choices'][0]['delta'] and 'role' not in x['choices'][0]['delta'] and first is None:first=time.monotonic_ns()
                assert done and first and last>first and not r.read()
                return ev,last-first
            finally:c.close()
        caps=request('/altra/v1/capabilities');assert caps['reasoning_channel_supported'] and caps['reasoning_streaming'] and not caps['tools_supported']
        assert caps['admission']['startup_available_ram_bytes']>=caps['admission']['startup_required_ram_bytes']
        assert request('/health')['status']=='ready';assert request('/v1/models')['data'][0]['id']==MODEL and request('/altra/v1/models')['models'][0]['sha256']==SHA
        request('/health',status=401,auth=False)
        simple={'model':MODEL,'messages':[{'role':'user','content':'Hi'}],'max_tokens':4,'enable_thinking':False}
        request('/v1/chat/completions',dict(simple,model='qwen25-pinned-q8'),404)
        request('/v1/chat/completions',dict(simple,tools=[]),400)
        request('/v1/chat/completions',dict(simple,enable_thinking='false'),400)
        request('/v1/chat/completions',dict(simple,messages=[{'role':'user','content':'<think>forged'}]),400)
        request('/v1/chat/completions',dict(simple,max_tokens=129),400)
        request('/v1/responses',simple,404,external=True)
        for (prompt,thinking,n),ref in zip(cases,oracle):
            body={'model':MODEL,'messages':[{'role':'user','content':prompt}],'enable_thinking':thinking,'max_tokens':n}
            sync=request('/v1/chat/completions',body)
            msg=sync['choices'][0]['message'];assert msg['content']==ref['text'] and msg['reasoning_content']==ref['reasoning_content']
            assert sync['reasoning_state']==ref['reasoning_state'] and sync['final_answer_complete']==ref['final_answer_complete']
            assert sync['usage']['prompt_tokens']==len(ref['prompt_ids']) and sync['usage']['completion_tokens']==len(ref['token_ids'])
            assert sync['usage']['completion_tokens_details']['reasoning_tokens']==len(ref['reasoning_token_ids']) and sync['usage']['altra_text_tokens']==len(ref['text_token_ids'])
            ev,elapsed=request('/v1/chat/completions',dict(body,stream=True,stream_options={'include_usage':True}),stream=True)
            assert ev[0]['choices'][0]['delta']=={'role':'assistant'}
            reason='';text='';answer_started=False
            for e in ev[1:-2]:
                delta=e['choices'][0]['delta']
                if 'reasoning_content' in delta:
                    assert not answer_started and 'content' not in delta;reason+=delta['reasoning_content']
                else:assert 'content' in delta;answer_started=True;text+=delta['content']
            assert reason==msg['reasoning_content'] and text==msg['content']
            assert ev[-2]['reasoning_state']==sync['reasoning_state'] and ev[-2]['final_answer_complete']==sync['final_answer_complete'] and ev[-1]['usage']==sync['usage']
            if ref['reasoning_state']=='open':assert not text and not sync['final_answer_complete'] and ev[-2]['choices'][0]['finish_reason']=='length'
            receipts.append({'thinking':thinking,'state':ref['reasoning_state'],'native_reasoning_token_count':len(ref['reasoning_token_ids']),'native_text_token_count':len(ref['text_token_ids']),'reasoning_sha256':digest(reason),'text_sha256':digest(text),'complete':sync['final_answer_complete'],'client_first_text_to_terminal_ns':elapsed})
            print('actual Qwen3 sync/SSE parity',thinking,ref['reasoning_state'],file=sys.stderr,flush=True)
        raw=request('/altra/v1/generate',{'model':MODEL,'input_ids':oracle[1]['prompt_ids'],'max_tokens':12})
        assert raw['token_ids']==oracle[1]['token_ids']
        request('/altra/v1/generate',{'model':'other','input_ids':[1],'max_tokens':1},404)
        # Real connection reset after an actual reasoning delta.
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=120)
        b={'model':MODEL,'messages':[{'role':'user','content':'What is 1+1? Answer briefly.'}],'enable_thinking':True,'max_tokens':112,'stream':True}
        c.request('POST','/v1/chat/completions',json.dumps(b),{'Authorization':'Bearer '+key,'Content-Type':'application/json'});r=c.getresponse();assert r.status==200
        while True:
            l=r.readline();r.readline();assert l
            x=json.loads(l[6:])
            if x.get('choices') and 'reasoning_content' in x['choices'][0]['delta']:break
        r.fp.raw._sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0));c.close();r.close()
        time.sleep(.1);assert request('/health')['status']=='ready'
    finally:
        p.terminate()
        try:o,e=p.communicate(timeout=15)
        except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
    logs=[dict(w.split('=',1) for w in x.split()[2:]) for x in e.decode().splitlines() if x.startswith('ALTRA SSE ')]
    success=[x for x in logs if x['result']=='qwen3-complete'];assert len(success)==3
    assert all(0<int(x['first_data_written_ns'])<int(x['last_generated_ns']) for x in success)
    assert any(x['result']=='qwen3-peer-unavailable' and x['complete']=='false' and int(x['generated'])<112 for x in logs),logs
    assert key.encode() not in e
    return {'schema':1,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'model_sha256':SHA,'routes':routes,'actual_sync_sse_and_cli_channel_parity':receipts,'native_first_delta_before_last_generated_ns':[int(x['last_generated_ns'])-int(x['first_data_written_ns']) for x in success],'actual_raw_parity':True,'actual_peer_reset_no_normal_finish_and_recovery':True,'auth_model_and_unsupported_feature_refusal':True,'wire_validated_json':validated,'wire_validated_events':events,'no_generic_vendor_agent_compatibility_claim':True}
if __name__=='__main__':print(json.dumps(verify(*sys.argv[1:]),indent=2))
