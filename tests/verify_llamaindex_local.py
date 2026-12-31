#!/usr/bin/env python3
"""Actual pinned LlamaIndex consumer over ALTRA native local endpoints only."""
import hashlib,importlib.metadata,json,math,os,re,secrets,select,subprocess,sys
from pathlib import Path
for k in list(os.environ):
    if any(x in k.upper() for x in ('OPENAI','ANTHROPIC','LLAMA','LANGCHAIN','LANGSMITH','PROXY','OTEL','AWS','GOOGLE','AZURE','HF_TOKEN')):os.environ.pop(k,None)
os.environ.update(OTEL_SDK_DISABLED='true',PYTHONDONTWRITEBYTECODE='1')
allowed_port=None
def audit(event,args):
    if event=='socket.connect' and (not isinstance(args[1],tuple) or args[1] != ('127.0.0.1',allowed_port)):raise RuntimeError('external/other socket denied')
    if event=='socket.getaddrinfo' and (args[0] not in ('127.0.0.1',b'127.0.0.1') or args[1]!=allowed_port):raise RuntimeError('external/other lookup denied')
sys.addaudithook(audit)
import httpx2,openai
from llama_index.llms.openai_like import OpenAILike,OpenAILikeResponses
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.core.llms import ChatMessage
B,Q,M=map(lambda p:Path(p).resolve(strict=True),sys.argv[1:4])
QSHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e';MSHA='cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433'
MODEL='qwen25-pinned-q8';EMBED='sentence-transformers/paraphrase-MiniLM-L3-v2'
assert hashlib.file_digest(Q.open('rb'),'sha256').hexdigest()==QSHA
assert hashlib.file_digest((M/'model.safetensors').open('rb'),'sha256').hexdigest()==MSHA
key=secrets.token_hex(32);env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'LANG':'C.UTF-8','ALTRA_HTTP_TOKEN':key}
class Guard(httpx2.BaseTransport):
    def __init__(self,port,model,paths):
        self.port=port;self.model=model;self.paths=paths;self.calls=[];self.inner=httpx2.HTTPTransport(trust_env=False,retries=0)
    def handle_request(self,r):
        assert (r.url.scheme,r.url.host,r.url.port)==('http','127.0.0.1',self.port)
        assert r.method=='POST' and r.url.path in self.paths and r.headers.get('authorization')=='Bearer '+key
        body=json.loads(r.content);assert body['model']==self.model
        self.calls.append(dict(path=r.url.path,keys=sorted(body),stream=body.get('stream'),store=body.get('store'),model=body['model']))
        return self.inner.handle_request(r)
    def close(self):self.inner.close()
class DenyAsync(httpx2.AsyncBaseTransport):
    async def handle_async_request(self,r):raise RuntimeError('async not authorized in this witness')
def start(*args):
    global allowed_port
    p=subprocess.Popen([str(B),*map(str,args)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        assert select.select([p.stderr],[],[],90)[0]
        line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll())
        allowed_port=int(m[1]);return p,allowed_port
    except BaseException:p.kill();p.wait();raise
def stop(p):
    global allowed_port
    p.terminate()
    try:o,e=p.communicate(timeout=15)
    except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
    allowed_port=None
    assert key.encode() not in e
def handles(port,model,paths):
    g=Guard(port,model,paths);h=httpx2.Client(transport=g,trust_env=False,follow_redirects=False,timeout=120);ah=httpx2.AsyncClient(transport=DenyAsync(),trust_env=False)
    return g,h,ah
def args(port,h,ah):return dict(api_base=f'http://127.0.0.1:{port}/v1',api_key=key,http_client=h,async_http_client=ah,max_retries=0,timeout=120)
def hashtext(x):return hashlib.sha256(x.encode()).hexdigest()
proof={};p,port=start('serve-local-qwen-api-tools',Q,0,24);g,h,ah=handles(port,MODEL,{'/v1/chat/completions','/v1/responses'})
try:
    common=dict(**args(port,h,ah),model=MODEL,context_window=128,is_function_calling_model=False,temperature=0)
    roster=[ChatMessage(role='user',content='Hi')]
    chat=OpenAILike(**common,is_chat_model=True,max_tokens=4)
    result=chat.chat(roster);chunks=list(chat.stream_chat(roster,stream_options={'include_usage':True}))
    text=result.message.content;delta=''.join(c.delta or '' for c in chunks)
    assert isinstance(text,str) and text and delta==text,(text,delta)
    usage=result.raw.usage;assert usage.prompt_tokens>0 and 0<usage.completion_tokens<=4
    assert chat.metadata.model_name==MODEL and chat.metadata.context_window==128 and not chat.metadata.is_function_calling_model
    proof['chat']={'exact_sync_stream':True,'output_sha256':hashtext(text),'usage':usage.model_dump(),'stream_chunks':len(chunks)}
    # Official wrapper emits several optional defaults. Explicitly omit fields
    # the stateless bounded ALTRA profile does not accept; do not rewrite the
    # actual wire request. Native schema/auth are unchanged.
    omit={k:openai.omit for k in ['include','instructions','metadata','previous_response_id','tools','truncation','user']}
    responses=OpenAILikeResponses(**common,max_output_tokens=4,store=False,track_previous_responses=False,additional_kwargs=omit)
    result2=responses.chat(roster);rr=list(responses.stream_chat(roster));text2=result2.message.content
    assert text2==text and ''.join(c.delta or '' for c in rr)==text2,(text,text2)
    ru=result2.raw.usage;assert ru.input_tokens==usage.prompt_tokens and ru.output_tokens==usage.completion_tokens
    proof['responses']={'exact_sync_stream_chat':True,'output_sha256':hashtext(text2),'usage':ru.model_dump(),'stream_chunks':len(rr),'explicit_omitted_optional_defaults':sorted(omit),'state_tracking':False}
    # Default wrapper remains incompatible with this intentionally strict
    # stateless profile. Show the actual rejection rather than broad claim.
    default=OpenAILikeResponses(**common,max_output_tokens=4,store=False,track_previous_responses=False)
    try:default.chat(roster)
    except Exception as exc:
        assert getattr(exc,'status_code',None)==400,(type(exc).__name__,str(exc)[:200])
    else:raise AssertionError('unsupported default wrapper fields unexpectedly accepted')
    assert g.calls[-1]['path']=='/v1/responses' and 'truncation' in g.calls[-1]['keys']
    proof['default_responses_refusal']={'actual_native_400':True,'wire_keys':g.calls[-1]['keys']}
    proof['qwen_routes']=g.calls
finally:h.close();stop(p)
p,port=start('serve-local-minilm',M,MSHA,0,12);g,h,ah=handles(port,EMBED,{'/v1/embeddings'})
try:
    # model_name is the upstream documented explicit engine override; native
    # receives the real pinned MiniLM ID, not a claimed OpenAI model.
    embed=OpenAIEmbedding(**args(port,h,ah),model_name=EMBED,dimensions=384,additional_kwargs={'encoding_format':'float'},embed_batch_size=4)
    docs=['hello world','a cat sleeping'];vectors=embed.get_text_embedding_batch(docs);query=embed.get_query_embedding(docs[0])
    assert len(vectors)==2 and len(query)==384 and query==vectors[0]
    assert all(len(v)==384 and abs(math.sqrt(sum(x*x for x in v))-1)<1e-5 for v in vectors)
    proof['embeddings']={'actual_batch_and_query_exact':True,'dimensions':384,'normalized':True,'routes':g.calls}
finally:h.close();stop(p)
versions={n:importlib.metadata.version(n) for n in ['llama-index-core','llama-index-llms-openai-like','llama-index-llms-openai','llama-index-embeddings-openai','openai','httpx2']}
print(json.dumps({'schema':1,'binary_sha256':hashlib.sha256(B.read_bytes()).hexdigest(),'qwen_model_sha256':QSHA,'minilm_model_sha256':MSHA,'versions':versions,'no_external_dispatch':True,'real_named_agent_or_general_function_calling_qualified':False,'proof':proof},indent=2))
