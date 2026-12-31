#!/usr/bin/env python3
"""Actual pinned upstream SDK clients, local native server only; no agent claim."""
import hashlib,importlib.metadata,json,math,os,re,secrets,select,socket,subprocess,sys,time
from pathlib import Path
# Reject even attempted non-loopback Python socket/DNS dispatch, below SDK and transport.
def audit(event,args):
    if event=='socket.connect':
        address=args[1]
        if not isinstance(address,tuple) or address[0]!='127.0.0.1':raise RuntimeError('non-loopback connect denied')
    if event=='socket.getaddrinfo' and args[0] not in ('127.0.0.1',b'127.0.0.1'):raise RuntimeError('non-loopback lookup denied')
sys.addaudithook(audit)
import openai,anthropic,httpx2
B,Q,M=map(lambda p:Path(p).resolve(strict=True),sys.argv[1:4]);SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e';MINI_SHA='cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433';MODEL='qwen25-pinned-q8';EMBED='sentence-transformers/paraphrase-MiniLM-L3-v2'
assert hashlib.file_digest(Q.open('rb'),'sha256').hexdigest()==SHA and hashlib.file_digest((M/'model.safetensors').open('rb'),'sha256').hexdigest()==MINI_SHA
assert openai.__version__=='3.77.0' and anthropic.__version__=='2.25.0' and httpx2.__version__=='2.18.4'
# All credentials synthetic and never retained. Explicit origin/connection bounds;
# no ambient proxy, provider configuration, retry or telemetry exporter.
key=secrets.token_hex(32);env={k:v for k,v in os.environ.items() if not any(x in k.upper() for x in ('OPENAI','ANTHROPIC','PROXY','OTEL','AWS','GOOGLE','AZURE'))};env.update(ALTRA_HTTP_TOKEN=key,OTEL_SDK_DISABLED='true')
for k in list(os.environ):
    if any(x in k.upper() for x in ('OPENAI','ANTHROPIC','PROXY','OTEL','AWS','GOOGLE','AZURE')):os.environ.pop(k,None)
os.environ['OTEL_SDK_DISABLED']='true'
class Guard(httpx2.BaseTransport):
    def __init__(self,port):
        self.port=port; self.paths=[];self.inner=httpx2.HTTPTransport(trust_env=False,retries=0)
    def handle_request(self,request):
        assert (request.url.scheme,request.url.host,request.url.port)==('http','127.0.0.1',self.port),request.url
        assert request.headers.get('authorization') in (None,'Bearer '+key,'Bearer '+'0'*64)
        assert request.headers.get('x-api-key') in (None,key,'0'*64)
        self.paths.append((request.method,request.url.path))
        return self.inner.handle_request(request)
    def close(self):self.inner.close()
def start(*args):
    p=subprocess.Popen([str(B),*map(str,args)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        assert select.select([p.stderr],[],[],90)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll());return p,int(m.group(1))
    except BaseException:p.kill();p.wait();raise
def stop(p):
    p.terminate()
    try:o,e=p.communicate(timeout=15)
    except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
    assert key.encode() not in e
def client(port,kind,bad=False):
    g=Guard(port);h=httpx2.Client(transport=g,trust_env=False,follow_redirects=False,timeout=120)
    cls=openai.OpenAI if kind=='openai' else anthropic.Anthropic
    c=cls(api_key='0'*64 if bad else key,base_url=f'http://127.0.0.1:{port}'+('/v1' if kind=='openai' else ''),max_retries=0,http_client=h,timeout=120)
    return c,g
proof={};p,port=start('serve-local-qwen-api-tools',Q,0,64)
try:
    o,og=client(port,'openai');a,ag=client(port,'anthropic')
    with o,a:
        print('official SDK clients connected to local native Qwen',file=sys.stderr,flush=True)
        user={'role':'user','content':'Hi'}
        r=o.responses.create(model=MODEL,input=[user],max_output_tokens=4,store=False)
        m=a.messages.create(model=MODEL,messages=[user],max_tokens=4)
        assert r.output_text==m.content[0].text and r.usage.input_tokens==m.usage.input_tokens and r.usage.output_tokens==m.usage.output_tokens
        assert a.messages.count_tokens(model=MODEL,messages=[user]).input_tokens==r.usage.input_tokens
        print('official sync Responses/Messages/count verified',file=sys.stderr,flush=True)
        with o.responses.create(model=MODEL,input=[user],max_output_tokens=4,store=False,stream=True) as stream:
            events=list(stream)
        delta=''.join(e.delta for e in events if e.type=='response.output_text.delta');assert delta==r.output_text
        assert events[-1].type in ('response.completed','response.incomplete') and events[-1].response.usage.output_tokens==r.usage.output_tokens
        with a.messages.create(model=MODEL,messages=[user],max_tokens=4,stream=True) as stream:
            ev=list(stream)
        assert ''.join(e.delta.text for e in ev if e.type=='content_block_delta' and e.delta.type=='text_delta')==m.content[0].text and ev[-1].type=='message_stop'
        proof['plain']={'input':r.usage.input_tokens,'output':r.usage.output_tokens,'typed_sdk_sync_stream_count':True,'events':[len(events),len(ev)]}
        print('official native text SSE verified',file=sys.stderr,flush=True)
        schema={'type':'object','properties':{'ok':{'type':'boolean'},'level':{'type':'integer','minimum':1,'maximum':2}},'required':['ok','level'],'additionalProperties':False}
        name='status';desc='check status';u={'role':'user','content':'Check it.'};result='{"status":"ok","answer":"sunny"}'
        rt={'type':'function','name':name,'description':desc,'parameters':schema,'strict':True};at={'name':name,'description':desc,'input_schema':schema}
        r=o.responses.create(model=MODEL,input=[u],tools=[rt],tool_choice='required',max_output_tokens=32)
        m=a.messages.create(model=MODEL,messages=[u],tools=[at],tool_choice={'type':'tool','name':name},max_tokens=32)
        ri=r.output[0];mi=m.content[0];assert ri.type=='function_call' and mi.type=='tool_use' and ri.name==mi.name==name and json.loads(ri.arguments)==mi.input=={'level':1,'ok':True}
        # Explicit actual SDK returned typed item/block. No local tool is executed;
        # inert synthetic text result supplied to each independently bound call.
        follow=[u,ri.model_dump(exclude_none=True),{'type':'function_call_output','call_id':ri.call_id,'output':result}]
        am=[u,{'role':'assistant','content':[mi.model_dump(exclude_none=True)]},{'role':'user','content':[{'type':'tool_result','tool_use_id':mi.id,'content':result}]}]
        rr=o.responses.create(model=MODEL,input=follow,tools=[rt],tool_choice='required',max_output_tokens=2)
        mm=a.messages.create(model=MODEL,messages=am,tools=[at],tool_choice={'type':'tool','name':name},max_tokens=2)
        assert rr.output_text==mm.content[0].text and rr.usage.input_tokens==mm.usage.input_tokens and rr.usage.output_tokens==mm.usage.output_tokens
        for f,cls in [(lambda:o.responses.create(model=MODEL,input=follow,tools=[rt],tool_choice='required',max_output_tokens=2),openai.BadRequestError),(lambda:a.messages.create(model=MODEL,messages=am,tools=[at],tool_choice={'type':'tool','name':name},max_tokens=2),anthropic.BadRequestError)]:
            try:f()
            except cls:pass
            else:raise AssertionError('replayed tool accepted')
        proof['tools']={'actual_typed_calls':True,'actual_sdk_returned_items_replay':True,'actual_args':mi.input,'call_input':r.usage.input_tokens,'call_output':r.usage.output_tokens,'result_input':rr.usage.input_tokens,'result_output':rr.usage.output_tokens,'duplicate_replay_refused':True}
        print('official finite tool calls and result replay verified',file=sys.stderr,flush=True)
        try:o.responses.create(model='wrong',input='Hi',max_output_tokens=2)
        except openai.NotFoundError:pass
        else:raise AssertionError('unknown model accepted')
        try:a.messages.create(model=MODEL,messages=[user],max_tokens=2,extra_body={"temperature":.5})
        except anthropic.BadRequestError:pass
        else:raise AssertionError('unsupported sampler accepted')
    bad,bg=client(port,'openai',True)
    with bad:
        try:bad.responses.create(model=MODEL,input='Hi',max_output_tokens=2)
        except openai.AuthenticationError:pass
        else:raise AssertionError('invalid bearer accepted')
    proof['qwen_route_dispatch']={'openai':og.paths,'anthropic':ag.paths,'bad_auth':bg.paths}
finally:stop(p)
p,port=start('serve-local-minilm',M,MINI_SHA,0,16)
try:
    o,g=client(port,'openai')
    with o:
        x=o.embeddings.create(model=EMBED,input=['hello world','a cat sleeping'],encoding_format='float',dimensions=384)
        assert x.model==EMBED and len(x.data)==2 and x.usage.prompt_tokens==x.usage.total_tokens==9
        assert all(len(e.embedding)==384 and abs(math.sqrt(sum(z*z for z in e.embedding))-1)<1e-5 for e in x.data)
        proof['embeddings']={'typed_sdk_batch':2,'input_tokens':x.usage.total_tokens,'dimension':384,'normalized':True,'routes':g.paths}
        print('official OpenAI SDK MiniLM embeddings verified',file=sys.stderr,flush=True)
finally:stop(p)
print(json.dumps({'schema':1,'binary_sha256':hashlib.sha256(B.read_bytes()).hexdigest(),'qwen_model_sha256':SHA,'minilm_model_sha256':MINI_SHA,'sdk_versions':{'openai':openai.__version__,'anthropic':anthropic.__version__,'httpx2':httpx2.__version__},'no_external_dispatch':True,'synthetic_credentials':True,'no_agent_compatibility_claim':True,'proof':proof},indent=2))
