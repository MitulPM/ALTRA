#!/usr/bin/env python3
"""Actual native idle polling, request wake, owner scopes and exact Tiny IDs."""
import hashlib,http.client,json,os,re,secrets,select,subprocess,sys,tempfile,time
from pathlib import Path
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
BASE='/altra/v1/queue/'
ROOT=Path(__file__).resolve().parents[1]
def verify(binary,model):
    import jsonschema
    binary,model=map(lambda p:Path(p).resolve(strict=True),(binary,model))
    assert hashlib.file_digest(model.open('rb'),'sha256').hexdigest()==SHA
    expected=list(map(int,subprocess.check_output([str(binary),'run-ids',str(model),'3','1'],timeout=30).split()))
    assert expected==[9038,2501,263]
    keys={r:secrets.token_hex(32) for r in ('admin','a','b')}
    env={**os.environ,'ALTRA_QUEUE_ADMIN_TOKEN':keys['admin'],'ALTRA_QUEUE_USER_A_TOKEN':keys['a'],'ALTRA_QUEUE_USER_B_TOKEN':keys['b']}
    for k in ('ALTRA_QUEUE_IDLE_POLL_MS','ALTRA_QUEUE_DISPATCH_RAM_LIMIT'):env.pop(k,None)
    def cli(*args):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=30,env=env)
        assert r.returncode==0,(args[0],r.stderr);return r.stdout
    results=[]
    with tempfile.TemporaryDirectory(prefix='altra-queue-poll-') as d:
        cat=Path(d)/'catalog';cli('catalog-init',cat);cli('catalog-add-reference',cat,'tiny',model,SHA)
        for raw in ['', '0','025','-5','6','101','1000','1e2',' 25','25 ']:
            r=subprocess.run([str(binary),'serve-local-queue',str(cat),'tiny',SHA,'0','100','2','15000'],env={**env,'ALTRA_QUEUE_IDLE_POLL_MS':raw},capture_output=True,timeout=5)
            assert r.returncode==2 and b'listening at' not in r.stderr and b'idle-poll ' not in r.stderr
        for dynamic,raw in [(False,None),(False,'5'),(False,'100'),(True,'5'),(True,'100')]:
            verb='serve-local-queue-tiny-batch' if dynamic else 'serve-local-queue'
            schema_file='openapi-tiny-batch-queue-v1.json' if dynamic else 'openapi-queue-v1.json'
            spec=json.loads((ROOT/'docs'/schema_file).read_text())
            child_env=env if raw is None else {**env,'ALTRA_QUEUE_IDLE_POLL_MS':raw}
            p=subprocess.Popen([str(binary),verb,str(cat),'tiny',SHA,'0','500','2','15000'],env=child_env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                assert select.select([p.stderr],[],[],30)[0]
                line=p.stderr.readline();m=re.search(rb'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll())
                port=int(m[1]);validated=0
                def req(path,body=None,role='a',status=200):
                    nonlocal validated
                    h={'Content-Type':'application/json'}
                    if role in keys:h['Authorization']='Bearer '+keys[role]
                    method='GET' if body is None else 'POST'
                    c=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
                    try:
                        c.request(method,path,None if body is None else json.dumps(body),h);r=c.getresponse();b=r.read()
                        assert r.status==status,(path,r.status,b)
                        assert r.getheader('Cache-Control')=='no-store' and r.getheader('Access-Control-Allow-Origin') is None
                        row=json.loads(b);sc=spec['paths'][path][method.lower()]['responses'][str(status)]['content']['application/json']['schema']
                        jsonschema.Draft202012Validator(sc,resolver=jsonschema.RefResolver.from_schema(spec)).validate(row)
                        assert not any(k.encode() in b for k in keys.values());validated+=1;return row
                    finally:c.close()
                idle_start=time.monotonic_ns();time.sleep(.9);idle_elapsed=time.monotonic_ns()-idle_start
                start=time.monotonic_ns();req(BASE+'status',role='admin');wake_latency=time.monotonic_ns()-start
                rid='1'*64;req(BASE+'submit',{'request_id':rid,'alias':'tiny','sha256':SHA,'input_ids':[1],'max_tokens':3},role='none',status=401)
                req(BASE+'submit',{'request_id':rid,'alias':'tiny','sha256':SHA,'input_ids':[1],'max_tokens':3})
                req(BASE+'result',{'request_id':rid},role='b',status=404)
                end=time.monotonic()+15
                while True:
                    row=req(BASE+'result',{'request_id':rid})
                    if row['state']=='complete':break
                    assert row['state'] in ('queued','active') and time.monotonic()<end,row
                    time.sleep(.02)
                assert row['token_ids']==expected
                req(BASE+'stop',{},role='admin');out,err=p.communicate(timeout=10)
                assert p.returncode==0 and not any(k.encode() in out+err+line for k in keys.values())
                matches=re.findall(rb'ALTRA queue idle-poll (\{[^\n]+\})',err);assert len(matches)==1,err[-1000:]
                obs=json.loads(matches[0]);assert obs['idle_poll_ms']==(25 if raw is None else int(raw))
                assert not obs['active_policy_changed'] and not obs['os_power_changed']
                assert 0<obs['no_request_returns']<obs['idle_poll_calls'] and obs['idle_poll_elapsed_ns']>=idle_elapsed//2
                results.append({'profile':verb,'configured':raw,'wire_validated':validated,'pre_request_idle_ns':idle_elapsed,'first_status_response_ns':wake_latency,
                                'token_ids':row['token_ids'],'runtime_observation':obs})
            finally:
                if p.poll() is None:p.terminate()
                try:p.communicate(timeout=5)
                except subprocess.TimeoutExpired:p.kill();p.communicate()
    return {'schema':1,'binary_sha256':hashlib.file_digest(binary.open('rb'),'sha256').hexdigest(),'model_sha256':SHA,'malformed_policy_refusals':10,'actual_runs':results,'power_savings_claimed':False,'timing_scope':'uncontrolled wall observations; no energy or throughput claim'}
if __name__=='__main__': print(json.dumps(verify(*sys.argv[1:]),indent=2))
