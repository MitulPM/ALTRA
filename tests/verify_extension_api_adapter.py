#!/usr/bin/env python3
"""Actual declarative adapter -> native Tiny HTTP sync/live SSE parity."""
import hashlib,http.client,json,re,secrets,select,subprocess,sys,tempfile,time
from pathlib import Path
def sha(p):return hashlib.file_digest(Path(p).open('rb'),'sha256').hexdigest()
B,T=map(lambda x:Path(x).resolve(strict=True),sys.argv[1:3]);SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';MODEL='tinystories-llama-reference';MAGIC='ALTRA_API_ADAPTER_V1:tiny-raw-completion'
assert sha(T)==SHA
def cli(*args,ok=True):
    r=subprocess.run([str(B),*map(str,args)],capture_output=True,timeout=45)
    assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[-600:],r.stdout[:300]);assert ok or not r.stdout
    return r.stdout
key=secrets.token_hex(32);env={'PATH':'/usr/bin:/bin','LC_ALL':'C','ALTRA_HTTP_TOKEN':key}
def serve():
    p=subprocess.Popen([str(B),'serve-local',str(T),'0','8'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        assert select.select([p.stderr],[],[],30)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m and key not in line
        return p,int(m[1])
    except BaseException:p.kill();p.wait();raise
def request(port,raw,auth=True):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=30)
    try:
        h={'Content-Type':'application/json'}
        if auth:h['Authorization']='Bearer '+key
        c.request('POST','/v1/completions',body=raw,headers=h);r=c.getresponse();typ=r.getheader('Content-Type');status=r.status
        if typ.startswith('text/event-stream'):
            events=[];first=None;last=None
            while True:
                line=r.readline()
                if not line:break
                assert line.startswith(b'data: ') and r.readline()==b'\n';v=line[6:].strip()
                if v==b'[DONE]':events.append('[DONE]');last=time.monotonic_ns()
                else:
                    j=json.loads(v);events.append(j)
                    if j['choices'][0]['text'] and first is None:first=time.monotonic_ns()
            return status,events,first,last
        return status,json.loads(r.read()),None,None
    finally:c.close()
with tempfile.TemporaryDirectory(prefix='altra-api-adapter-') as td:
    d=Path(td)
    def put(name,text,mode=0o600):
        p=d/name;p.write_text(text);p.chmod(mode);return p
    a=put('a.adapter',MAGIC+'\nid=first\nmodel=engine\nprompt=tokens\nmax_tokens=budget\nstream=live\n')
    b=put('b.adapter',MAGIC+'\nid=second\nmodel=m\nprompt=p\nmax_tokens=n\nstream=s\n')
    a1=put('a.json',json.dumps({'engine':MODEL,'tokens':[1,15043],'budget':4,'live':False}))
    b1=put('b.json',json.dumps({'m':MODEL,'p':[1,15043],'n':4,'s':False}))
    b2=put('live.json',json.dumps({'m':MODEL,'p':[1,15043],'n':4,'s':True}))
    def run(m,r,ok=True,msha=None,rsha=None,timeout=10000):
        out=cli('extension-api-run',m,msha or sha(m),r,rsha or sha(r),timeout,ok=ok);return json.loads(out) if ok else None
    ra,rb,rs=run(a,a1),run(b,b1),run(b,b2)
    for r,m,f in [(ra,a,a1),(rb,b,b1),(rs,b,b2)]:
        assert r['adapter_sha256']==sha(m) and r['request_sha256']==sha(f) and not r['network_dispatch'] and not r['inference_run']
    expected={'model':MODEL,'prompt':[1,15043],'max_tokens':4,'stream':False}
    assert ra['normalized_request']==rb['normalized_request']==expected and rs['normalized_request']=={**expected,'stream':True}
    assert ra['adapter_id']=='first' and rb['adapter_id']=='second'
    raw=lambda r:json.dumps(r['normalized_request'],separators=(',',':')).encode()
    ids=list(map(int,cli('run-ids',T,4,1,15043).split()));text=cli('detokenize',T,*ids).decode();finish='stop' if ids[-1]==2 else 'length'
    p,port=serve()
    try:
        for payload in [raw(ra),raw(rb),json.dumps(expected).encode()]:
            status,j,_,_=request(port,payload);assert status==200 and j['choices'][0]['text']==text and j['choices'][0]['finish_reason']==finish
            assert j['usage']=={'prompt_tokens':2,'completion_tokens':len(ids),'total_tokens':2+len(ids)}
        status,events,first,last=request(port,raw(rs));assert status==200 and events[-1]=='[DONE]' and first is not None and last>first
        choices=[e['choices'][0] for e in events[:-1]]
        assert ''.join(x['text'] for x in choices)==text and choices[-1]['finish_reason']==finish
        assert request(port,raw(ra),False)[0]==401
    finally:
        p.terminate()
        try:p.communicate(timeout=15)
        except subprocess.TimeoutExpired:p.kill();p.communicate()
    failures=0
    for m,r,kw in [(a,a1,{'msha':'0'*64}),(a,a1,{'rsha':'0'*64}),(a,a1,{'timeout':0}),(a,a1,{'timeout':30001}),(a,b1,{})]:
        run(m,r,ok=False,**kw);failures+=1
    for i,payload in enumerate([{'m':'wrong','p':[1],'n':4,'s':False},{'m':MODEL,'p':[32000],'n':4,'s':False},{'m':MODEL,'p':[1],'n':999,'s':False},{'m':MODEL,'p':'text','n':4,'s':False},{'m':MODEL,'p':[1],'n':4,'s':False,'url':'https://example.invalid'},{'m':MODEL,'p':[1],'n':4},{'m':MODEL,'p':[1],'n':4,'s':'yes'}]):
        r=put(f'bad{i}',json.dumps(payload));run(b,r,ok=False);failures+=1
    for i,body in enumerate([MAGIC+'\nid=bad\nmodel=x\nprompt=x\nmax_tokens=y\nstream=z\n',MAGIC+'\nid=bad\nmodel=x\nprompt=y\nmax_tokens=z\nstream=x\n',MAGIC+'\nid=bad\nmodel=x\nprompt=y\nmax_tokens=z\ncommand=sh\n',MAGIC.replace('V1','V2')+'\nid=bad\nmodel=x\nprompt=y\nmax_tokens=z\nstream=q\n']):
        m=put(f'badmodule{i}',body);run(m,b1,ok=False);failures+=1
    dup=put('duplicate','{"m":"'+MODEL+'","m":"'+MODEL+'","p":[1],"n":4,"s":false}');run(b,dup,ok=False);failures+=1
    link=d/'link';link.symlink_to(b1);run(b,link,ok=False);failures+=1
    public=put('public',b1.read_text(),0o666);run(b,public,ok=False);failures+=1
    # Existing actual fixed-worker process isolation probes and ordinary
    # adapter readmission after each; no configured executable is ever run.
    for mode in ('death','timeout','invalid'):
        r=json.loads(cli('extension-adapter-probe',mode));assert r['parent_alive'] and not r['fallback']
        assert run(a,a1)==ra
    assert sha(T)==SHA
    print(json.dumps({'schema':1,'binary_sha256':sha(B),'model_sha256':SHA,'actual_adapter_manifests':2,'native_sync_completions':3,'native_sse_completions':1,'native_direct_ids':ids,'actual_auth_refusal':True,'actual_adapter_refusals':failures,'controlled_fixed_worker_failure_recovery':3,'native_output_parity':True,'arbitrary_execution_or_backend_plugin_claimed':False},indent=2))
