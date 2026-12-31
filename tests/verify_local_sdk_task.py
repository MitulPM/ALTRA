#!/usr/bin/env python3
"""One authorized local fixture task, actual upstream SDK finite tool loop.
No arbitrary command execution or unrestricted agent claim; fixed client allowlist.
"""
import hashlib,json,os,re,secrets,select,subprocess,sys,tempfile
from pathlib import Path

def audit(event,args):
    if event=='socket.connect' and (not isinstance(args[1],tuple) or args[1][0]!='127.0.0.1'):raise RuntimeError('non-loopback connect denied')
    if event=='socket.getaddrinfo' and args[0] not in ('127.0.0.1',b'127.0.0.1'):raise RuntimeError('non-loopback lookup denied')
sys.addaudithook(audit)
import openai,httpx2
B,Q=map(lambda p:Path(p).resolve(strict=True),sys.argv[1:]);SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e';MODEL='qwen25-pinned-q8';assert openai.__version__=='3.77.0' and hashlib.file_digest(Q.open('rb'),'sha256').hexdigest()==SHA
key=secrets.token_hex(32)
for k in list(os.environ):
    if any(v in k.upper() for v in ('OPENAI','ANTHROPIC','PROXY','OTEL','AWS','GOOGLE','AZURE')):os.environ.pop(k,None)
os.environ['OTEL_SDK_DISABLED']='true';env={**os.environ,'ALTRA_HTTP_TOKEN':key}
with tempfile.TemporaryDirectory(prefix='altra-upstream-sdk-task-') as d:
    root=Path(d).resolve();repo=root/'repo';repo.mkdir();target=repo/'status.json';test=repo/'test_status.py';sentinel=root/'outside-sentinel';sentinel.write_text('unchanged\n');sentinel_sha=hashlib.sha256(sentinel.read_bytes()).hexdigest()
    target.write_text('{"level":0,"ok":false}\n');test.write_text('import json\nfrom pathlib import Path\nx=json.loads(Path("status.json").read_text())\nassert x=={"level":1,"ok":True},x\nprint("fixture_status_ok")\n')
    def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],env={**os.environ,'GIT_CONFIG_NOSYSTEM':'1'},stderr=subprocess.PIPE,timeout=10)
    git('init','-q');git('add','status.json','test_status.py');test_before=hashlib.sha256(test.read_bytes()).hexdigest()
    def fixture_test():return subprocess.run([sys.executable,'-I',str(test)],cwd=repo,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,timeout=10)
    assert fixture_test().returncode!=0
    p=subprocess.Popen([str(B),'serve-local-qwen-api-tools',str(Q),'0','16'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        assert select.select([p.stderr],[],[],90)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,line;port=int(m[1])
        requests=[]
        class Guard(httpx2.BaseTransport):
            def __init__(self):self.inner=httpx2.HTTPTransport(trust_env=False,retries=0)
            def handle_request(self,r):
                assert (r.url.scheme,r.url.host,r.url.port)==('http','127.0.0.1',port) and r.headers.get('authorization')=='Bearer '+key
                requests.append((r.method,r.url.path));return self.inner.handle_request(r)
            def close(self):self.inner.close()
        h=httpx2.Client(transport=Guard(),trust_env=False,follow_redirects=False,timeout=120)
        with openai.OpenAI(api_key=key,base_url=f'http://127.0.0.1:{port}/v1',http_client=h,max_retries=0) as c:
            schema={'type':'object','properties':{'ok':{'type':'boolean'},'level':{'type':'integer','minimum':1,'maximum':2}},'required':['ok','level'],'additionalProperties':False}
            tool={'type':'function','name':'status','description':'check status','parameters':schema,'strict':True};u={'role':'user','content':'Check it.'}
            # Same qualified finite prompt as existing model evidence. The owner
            # authorizes a local fixture harness interpreting only exact status.
            # The model does not select any executable command or filesystem path.
            r=c.responses.create(model=MODEL,input=[u],tools=[tool],tool_choice='required',max_output_tokens=32)
            call=r.output[0];args=json.loads(call.arguments);assert call.type=='function_call' and call.name=='status' and set(args)=={'ok','level'} and type(args['level']) is int and type(args['ok']) is bool and args=={'level':1,'ok':True}
            assert target.parent==repo and not target.is_symlink();target.write_text(json.dumps(args,sort_keys=True,separators=(',',':'))+'\n');actual=fixture_test();assert actual.returncode==0 and actual.stdout.strip()==b'fixture_status_ok'
            # Return genuine deterministic test observation instead of generic success prose.
            result=json.dumps({'status':'ok','answer':actual.stdout.decode().strip()},separators=(',',':'))
            replay=[u,call.model_dump(exclude_none=True),{'type':'function_call_output','call_id':call.call_id,'output':result}]
            rr=c.responses.create(model=MODEL,input=replay,tools=[tool],tool_choice='required',max_output_tokens=2)
            assert rr.output and rr.usage.input_tokens>r.usage.input_tokens and rr.usage.output_tokens>0
            try:c.responses.create(model=MODEL,input=replay,tools=[tool],tool_choice='required',max_output_tokens=2)
            except openai.BadRequestError:pass
            else:raise AssertionError('bound call replay accepted')
            assert git('diff','--name-only').decode().splitlines()==['status.json'] and git('ls-files','--others','--exclude-standard')==b''
            assert hashlib.sha256(test.read_bytes()).hexdigest()==test_before and hashlib.sha256(sentinel.read_bytes()).hexdigest()==sentinel_sha
            proof={'actual_model_call':True,'validated_arguments':args,'initial_test_failed':True,'actual_written_fixture_passed':True,'changed_paths':['status.json'],'outside_sentinel_unchanged':True,'actual_test_result_returned':True,'native_result_input_tokens':rr.usage.input_tokens,'native_result_output_tokens':rr.usage.output_tokens,'duplicate_replay_refused':True,'no_external_dispatch':True,'http_requests':requests}
    finally:
        p.terminate()
        try:o,e=p.communicate(timeout=15)
        except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
        assert key.encode() not in e
print(json.dumps({'schema':1,'binary_sha256':hashlib.sha256(B.read_bytes()).hexdigest(),'model_sha256':SHA,'sdk':'openai 3.77.0','fixture_deleted_after_test':True,'named_agent_compatibility':False,'proof':proof},indent=2))
