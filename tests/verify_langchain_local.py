#!/usr/bin/env python3
"""Actual pinned LangChain integration wrapper over native loopback only."""
import hashlib,importlib.metadata,json,math,os,re,secrets,select,subprocess,sys
from pathlib import Path
for k in list(os.environ):
    if any(x in k.upper() for x in ('OPENAI','ANTHROPIC','LANGCHAIN','LANGSMITH','PROXY','OTEL','AWS','GOOGLE','AZURE')):os.environ.pop(k,None)
os.environ.update(OTEL_SDK_DISABLED='true',LANGSMITH_TRACING='false',LANGCHAIN_TRACING_V2='false',LANGSMITH_OTEL_ENABLED='false')
def audit(event,args):
    if event=='socket.connect' and (not isinstance(args[1],tuple) or args[1][0]!='127.0.0.1'):raise RuntimeError('non-loopback connect denied')
    if event=='socket.getaddrinfo' and args[0] not in ('127.0.0.1',b'127.0.0.1'):raise RuntimeError('non-loopback lookup denied')
sys.addaudithook(audit)
import httpx2,openai
from langchain_openai import ChatOpenAI,OpenAIEmbeddings
from langchain_core.messages import HumanMessage
B,Q,M=map(lambda p:Path(p).resolve(strict=True),sys.argv[1:4]);QSHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e';MSHA='cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433';MODEL='qwen25-pinned-q8';EMBED='sentence-transformers/paraphrase-MiniLM-L3-v2'
assert hashlib.file_digest(Q.open('rb'),'sha256').hexdigest()==QSHA and hashlib.file_digest((M/'model.safetensors').open('rb'),'sha256').hexdigest()==MSHA
key=secrets.token_hex(32);env={**os.environ,'ALTRA_HTTP_TOKEN':key}
class Guard(httpx2.BaseTransport):
    def __init__(self,port):self.port=port;self.calls=[];self.tool_strict=[];self.inner=httpx2.HTTPTransport(trust_env=False,retries=0)
    def handle_request(self,r):
        assert (r.url.scheme,r.url.host,r.url.port)==('http','127.0.0.1',self.port) and r.headers.get('authorization')=='Bearer '+key
        body=json.loads(r.content) if r.content else {};self.calls.append((r.method,r.url.path,sorted(body)));print("actual request",r.url.path,sorted(body),file=sys.stderr,flush=True)
        if body.get("tools"):self.tool_strict.extend(x.get("strict") for x in body["tools"])
        try:return self.inner.handle_request(r)
        except BaseException:print('transport failed',self.calls[-1],file=sys.stderr);raise
    def close(self):self.inner.close()
class DenyAsync(httpx2.AsyncBaseTransport):
    async def handle_async_request(self,r):raise RuntimeError('async not authorized for this sync witness')
def start(*args):
    p=subprocess.Popen([str(B),*map(str,args)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:assert select.select([p.stderr],[],[],90)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll());return p,int(m[1])
    except BaseException:p.kill();p.wait();raise
def stop(p):
    p.terminate()
    try:o,e=p.communicate(timeout=15)
    except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
    assert key.encode() not in e
def handles(port):
    g=Guard(port);h=httpx2.Client(transport=g,trust_env=False,follow_redirects=False,timeout=120);ah=httpx2.AsyncClient(transport=DenyAsync(),trust_env=False);return g,h,ah
p,port=start('serve-local-qwen-api-tools',Q,0,48);g,h,ah=handles(port);proof={}
try:
    common=dict(model=MODEL,api_key=key,base_url=f'http://127.0.0.1:{port}/v1',http_client=h,http_async_client=ah,max_retries=0,timeout=120,max_tokens=4,temperature=0)
    chat=ChatOpenAI(**common,use_responses_api=False,stream_usage=True)
    user=[HumanMessage(content='Hi')];x=chat.invoke(user);chunks=list(chat.stream(user));actual=''.join(c.content for c in chunks if isinstance(c.content,str));assert isinstance(x.content,str) and actual==x.content and x.usage_metadata
    proof['chat']={'actual_native_sync_stream_parity':True,'token_usage':x.usage_metadata,'stream_chunks':len(chunks)}
    print('actual LangChain ChatOpenAI Chat Completions invoke/stream passed',file=sys.stderr,flush=True)
    resp=ChatOpenAI(**common,use_responses_api=True,use_previous_response_id=False,store=False)
    y=resp.invoke(user);ss=list(resp.stream(user));text=lambda z:z.text if isinstance(z.text,str) else z.text();assert text(y)==text(x) and ''.join(text(t) for t in ss)==text(y);proof['responses']={'actual_sync_stream_parity':True,'token_usage':y.usage_metadata,'chunks':len(ss)}
    # Current exact wrapper emits strict:false even when bind_tools(strict=True)
    # was requested. Preserve native finite-schema refusal rather than weakening it.
    schema={'type':'object','properties':{'ok':{'type':'boolean'},'level':{'type':'integer','minimum':1,'maximum':2}},'required':['ok','level'],'additionalProperties':False}
    tool={'type':'function','function':{'name':'status','description':'check status','parameters':schema}}
    bound=ChatOpenAI(**{**common,'max_tokens':32},use_responses_api=True,use_previous_response_id=False,store=False).bind_tools([tool],tool_choice='required',strict=True,parallel_tool_calls=False)
    try:bound.invoke([HumanMessage(content='Check it.')])
    except Exception as exc:
        assert type(exc).__name__=='OpenAIInvalidRequestError' and '400' in str(exc) and g.tool_strict==[False],(type(exc).__name__,str(exc),g.tool_strict)
    else:raise AssertionError('unsupported non-strict wrapper tool accepted')
    proof['finite_tool_wrapper']={'actual_wire_strict':g.tool_strict[0],'strict_requested_in_wrapper':True,'native_refused':True,'tool_execution':False}
    proof['qwen_requests']=g.calls
finally:h.close();stop(p)
p,port=start('serve-local-minilm',M,MSHA,0,16);g,h,ah=handles(port)
try:
    em=OpenAIEmbeddings(model=EMBED,api_key=key,base_url=f'http://127.0.0.1:{port}/v1',http_client=h,http_async_client=ah,max_retries=0,request_timeout=120,dimensions=384,check_embedding_ctx_length=False,chunk_size=4,model_kwargs={'encoding_format':'float'})
    docs=['hello world','a cat sleeping'];vectors=em.embed_documents(docs);query=em.embed_query(docs[0]);assert len(vectors)==2 and len(query)==384 and query==vectors[0] and all(len(v)==384 and abs(math.sqrt(sum(x*x for x in v))-1)<1e-5 for v in vectors)
    proof['embeddings']={'actual_batch_and_query_parity':True,'dimensions':384,'normalized':True,'routes':g.calls};print('actual LangChain OpenAIEmbeddings native batch/query passed',file=sys.stderr,flush=True)
finally:h.close();stop(p)
print(json.dumps({'schema':1,'binary_sha256':hashlib.sha256(B.read_bytes()).hexdigest(),'qwen_model_sha256':QSHA,'minilm_model_sha256':MSHA,'versions':{n:importlib.metadata.version(n) for n in ['langchain-openai','langchain-core','langsmith','openai','httpx2']},'no_external_dispatch':True,'real_named_agent_qualified':False,'proof':proof},indent=2))
