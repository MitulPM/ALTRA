#!/usr/bin/env python3
"""Exact explicit host profile: real long plain Chat, CLI parity, strict refusal."""
import argparse,json,hashlib,http.client,os,re,secrets,select,subprocess
from pathlib import Path
from verify_qwen_context_api import SPEC, conforms, MODEL, SHA
def verify(binary,model):
    with model.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
    system=' word'*200+' x'*400
    question='What is 2 plus 2? Reply only the number.'
    args=['system',system,'user',question]
    def cli(*xs):return subprocess.check_output([str(binary),*map(str,xs)],text=True,stderr=subprocess.DEVNULL,timeout=180)
    prompt=list(map(int,cli('qwen-chat-tokenize',model,'generate',*args).split()))
    assert len(system.encode())==1800 and 480<len(prompt)<=736,len(prompt)
    ids=list(map(int,cli('qwen-chat-ids',model,768,1,'q8zen4',*args).split()))
    expected=cli('qwen-detokenize',model,'skip',*ids)
    key=secrets.token_hex(32);env={**os.environ,'ALTRA_HTTP_TOKEN':key}
    msgs=[{'role':'system','content':system},{'role':'user','content':question}]
    request_body={'model':MODEL,'messages':msgs,'max_tokens':1}
    def start(cmd,extra,limit):
        p=subprocess.Popen([str(binary),cmd,str(model),'0',str(limit),*map(str,extra)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],90)[0]
            line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,line
            return p,int(m.group(1))
        except BaseException:p.kill();p.wait();raise
    def request(port,path,data=None,status=200,auth=True,schema=True):
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=130)
        try:
            h={'Content-Type':'application/json'}
            if auth:h['Authorization']='Bearer '+key
            c.request('GET' if data is None else 'POST',path,None if data is None else json.dumps(data),h)
            r=c.getresponse();raw=r.read();assert r.status==status,(r.status,raw);j=json.loads(raw)
            if schema:
                op=SPEC['paths'][path]['get' if data is None else 'post']
                assert conforms(j,op['responses'][str(status)]['content']['application/json']['schema']),(path,j)
            return j
        finally:c.close()
    p,port=start('serve-local-qwen-api-tools',[],1)
    try:
        j=request(port,'/v1/chat/completions',request_body,400,schema=False);assert j['error']['code']=='invalid_messages';p.communicate(timeout=15);assert p.returncode==0
    finally:
        if p.poll() is None:p.kill();p.wait()
    p,port=start('serve-local-qwen-api-context',[768,736,32],8)
    try:
        caps=request(port,'/altra/v1/capabilities');a=caps['configured_profile']
        assert (a['context_tokens'],a['max_prompt_tokens'],a['max_output_tokens'],a['token_id_limit'])==(768,736,32,256) and not caps['tools_supported']
        result=request(port,'/v1/chat/completions',request_body)
        assert result['choices'][0]['message']['content']==expected and result['usage']['prompt_tokens']==len(prompt) and result['usage']['completion_tokens']==len(ids)
        def bad(messages,code):
            j=request(port,'/v1/chat/completions',dict(request_body,messages=messages),400);assert j['error']['code']==code,j
        bad([dict(msgs[0],content='x'*2049),msgs[1]],'invalid_messages')
        bad([dict(msgs[0],content=' x'*900),msgs[1]],'context_limit')
        bad([dict(msgs[0],role='developer'),msgs[1]],'invalid_messages')
        assert request(port,'/v1/chat/completions',dict(request_body,tools=[]),400)['error']['code']=='unsupported_parameter'
        request(port,'/v1/chat/completions',request_body,401,auth=False)
        assert request(port,'/health')['status']=='ready'
        p.communicate(timeout=20);assert p.returncode==0
        return {'schema':1,'model_sha256':SHA,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'message_bytes':1800,'prompt_ids':len(prompt),'cli_native_ids':ids,'exact_native_http_output_and_usage':True,'actual_configured_profile':a,'legacy_byte_bound_preserved':True,'oversize_role_tools_auth_refused':True,'cloud_fallback':False,'named_host_acceptance_claimed':False}
    finally:
        if p.poll() is None:p.kill();p.wait()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('qwen',type=Path);a=p.parse_args();print(json.dumps(verify(a.binary.resolve(),a.qwen.resolve()),sort_keys=True))
