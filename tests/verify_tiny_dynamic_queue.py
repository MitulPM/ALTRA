#!/usr/bin/env python3
"""Real independent Tiny owner contexts, native token scheduling and serial parity."""
import hashlib,http.client,json,os,re,secrets,select,subprocess,sys,tempfile,time
from pathlib import Path
import jsonschema
ROOT=Path(__file__).resolve().parents[1];SPEC=json.loads((ROOT/'docs/openapi-tiny-batch-queue-v1.json').read_text());SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';BASE='/altra/v1/queue/'
def audit():
    source=set(re.findall(r'"(GET|POST) (/[a-z0-9/-]+) HTTP/1\.1"=>\.',(ROOT/'src/http_queue.blood').read_text()))
    declared={(m.upper(),p) for p,v in SPEC['paths'].items() for m in v};assert source==declared=={('GET','/health'),('GET',BASE+'status'),*{('POST',BASE+x) for x in ('submit','result','cancel','stop')}}
    for sc in SPEC['components']['schemas'].values():jsonschema.Draft202012Validator.check_schema(sc)
    return len(source)
def verify(binary,model):
    routes=audit();binary,model=map(lambda p:Path(p).resolve(strict=True),(binary,model));assert hashlib.file_digest(model.open('rb'),'sha256').hexdigest()==SHA
    def cli(*args):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=90);assert r.returncode==0,(args[0],r.returncode,r.stderr[-1000:]);return r.stdout
    long=[1,9038,2501]*21+[263];short=[306,1724];long_expected=list(map(int,cli('run-ids',model,16,*long).split()));short_expected=list(map(int,cli('run-ids',model,8,*short).split()));assert long_expected and short_expected and long_expected!=short_expected
    with tempfile.TemporaryDirectory(prefix='altra-dynamic-queue-') as d:
        cat=Path(d)/'catalog';cli('catalog-init',cat);cli('catalog-add-reference',cat,'tiny',model,SHA)
        keys={r:secrets.token_hex(32) for r in ('admin','a','b')};env={**os.environ,'ALTRA_QUEUE_ADMIN_TOKEN':keys['admin'],'ALTRA_QUEUE_USER_A_TOKEN':keys['a'],'ALTRA_QUEUE_USER_B_TOKEN':keys['b']};validated=0
        p=subprocess.Popen([str(binary),'serve-local-queue-tiny-batch',str(cat),'tiny',SHA,'0','700','1','15000'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],45)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll());port=int(m[1])
            def req(path,body=None,role='a',status=200):
                nonlocal validated
                h={'Content-Type':'application/json'}
                if role in keys:h['Authorization']='Bearer '+keys[role]
                method='GET' if body is None else 'POST';conn=http.client.HTTPConnection('127.0.0.1',port,timeout=40)
                try:
                    conn.request(method,path,None if body is None else json.dumps(body,separators=(',',':')),h);r=conn.getresponse();raw=r.read();assert r.status==status,(path,role,r.status,status,raw);assert r.getheader('Cache-Control')=='no-store' and r.getheader('Access-Control-Allow-Origin') is None;row=json.loads(raw)
                    sc=SPEC['paths'][path][method.lower()]['responses'][str(status)]['content']['application/json']['schema'];jsonschema.Draft202012Validator(sc,resolver=jsonschema.RefResolver.from_schema(SPEC)).validate(row);validated+=1
                    assert not any(k in raw.decode() for k in keys.values());return row
                finally:conn.close()
            def who(n):return f'{n:064x}'
            def submit(n,ids,steps,role='a',status=200):return req(BASE+'submit',{'request_id':who(n),'alias':'tiny','sha256':SHA,'input_ids':ids,'max_tokens':steps},role,status)
            def result(n,role='a',status=200):return req(BASE+'result',{'request_id':who(n)},role,status)
            def cancel(n,role='a',status=200):return req(BASE+'cancel',{'request_id':who(n)},role,status)
            def poll(test,timeout=30):
                end=time.monotonic()+timeout
                while time.monotonic()<end:
                    v=test()
                    if v:return v
                    time.sleep(.04)
                raise AssertionError('dynamic queue polling deadline')
            def status(role='admin'):return req(BASE+'status',role=role)
            def state_wait(n,role,wanted):
                def f():
                    r=result(n,role)
                    if r['state']==wanted:return r
                    assert r['state'] in ('queued','active','cancel-requested'),r
                return poll(f)
            ready=status();assert ready['status']=='ready' and ready['active_lanes']==0 and ready['cpu_compute_workers']==1 and ready['mapped_model_bytes']==26671328 and ready['workspace_reserved_bytes']==2*32*1024*1024
            submit(1,[1],1,'none',401);submit(1,[1],1,'admin',403);submit(1,[32000],1,'a',400)
            assert submit(10,long,16)['state']=='queued';state_wait(10,'a','active')
            assert result(10,'b',404);assert cancel(10,'b',404)
            assert submit(11,long,16)['state']=='queued'
            assert submit(12,[1],1,'a',429)['error']=='owner_token_budget'
            assert submit(10,short,8,'b',429)['error']=='queue_full'
            assert cancel(11)['state']=='cancelled'
            assert submit(10,short,8,'b')['state']=='queued'
            overlap=poll(lambda:(lambda s:s if s['active_lanes']==2 else None)(status()))
            own=status('a');assert own['scope']=='owner-only' and own['active_lanes']<=1 and own['overlap_quanta'] is None and own['mixed_prefill_decode_quanta'] is None and own['outstanding_tokens']<=160
            b=state_wait(10,'b','complete');a=state_wait(10,'a','complete');assert a['token_ids']==long_expected and b['token_ids']==short_expected
            assert b['timing']['started_at_ns']<a['timing']['compute_completed_at_ns'] and a['timing']['started_at_ns']<b['timing']['compute_completed_at_ns']
            mixed=status();assert mixed['overlap_quanta']>0 and mixed['mixed_prefill_decode_quanta']>0 and mixed['successful_native_quanta']>=mixed['overlap_quanta']>=mixed['mixed_prefill_decode_quanta']
            print('actual same-map overlapping independent prefill/decode native quanta and serial parity passed',file=sys.stderr,flush=True)
            assert submit(20,long,16)['state']=='queued';state_wait(20,'a','active')
            assert submit(21,[1,9038,2501]*16,8,'b')['state']=='queued';poll(lambda:status()['active_lanes']==2)
            # B remains active and independently finishes when A is cancelled.
            cr=cancel(20);assert cr['state'] in ('cancel-requested','cancelled');cancelled=state_wait(20,'a','cancelled');assert cancelled['token_ids']==[] and cancelled['published_output_tokens']==0 and cancelled['finish_reason']=='owner-cancelled'
            b2=state_wait(21,'b','complete');oracle_b2=list(map(int,cli('run-ids',model,8,*([1,9038,2501]*16)).split()));assert b2['token_ids']==oracle_b2
            assert result(20,'b',404);assert result(21,'a',404)
            assert submit(22,[1],3)['state']=='queued';recovered=state_wait(22,'a','complete');assert recovered['token_ids']==[9038,2501,263]
            done=status();assert done['active_lanes']==0 and done['queued']==0 and done['outstanding_tokens']==0
            assert req(BASE+'stop',{},'admin')['status']=='stopping'
        finally:
            if p.poll() is None:p.terminate()
            try:o,e=p.communicate(timeout=15)
            except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
            assert all(k.encode() not in e for k in keys.values())
    return {'schema':1,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'model_sha256':SHA,'routes':routes,'wire_validated_json':validated,'actual_owner_output_serial_exact':[a['token_ids'],b['token_ids'],b2['token_ids']],'actual_overlap_active_lanes':overlap['active_lanes'],'actual_overlap_quanta':mixed['overlap_quanta'],'actual_mixed_prefill_decode_quanta':mixed['mixed_prefill_decode_quanta'],'actual_total_native_quanta':mixed['successful_native_quanta'],'actual_owner_budget_and_queue_full_refusal':True,'actual_scoped_cancel_other_lane_completed':True,'actual_owner_recovery':True,'one_cpu_worker':True,'fused_graph_batching':False,'physical_gpu_execution':False,'network_fallback':False}
if __name__=='__main__':print(json.dumps(verify(*sys.argv[1:]),indent=2))
