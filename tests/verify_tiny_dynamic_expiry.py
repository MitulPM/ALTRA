#!/usr/bin/env python3
"""Actual pending expiry in the dynamic scheduler; no partial publication."""
import hashlib,http.client,json,os,re,secrets,select,subprocess,sys,tempfile,time
from pathlib import Path
B,M=map(lambda x:Path(x).resolve(strict=True),sys.argv[1:]);SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';assert hashlib.file_digest(M.open('rb'),'sha256').hexdigest()==SHA
with tempfile.TemporaryDirectory(prefix='altra-dynamic-expiry-') as d:
    cat=Path(d)/'cat';subprocess.check_call([str(B),'catalog-init',str(cat)],stdout=subprocess.DEVNULL);subprocess.check_call([str(B),'catalog-add-reference',str(cat),'tiny',str(M),SHA],stdout=subprocess.DEVNULL)
    keys={r:secrets.token_hex(32) for r in ('admin','a','b')};env={**os.environ,'ALTRA_QUEUE_ADMIN_TOKEN':keys['admin'],'ALTRA_QUEUE_USER_A_TOKEN':keys['a'],'ALTRA_QUEUE_USER_B_TOKEN':keys['b']}
    p=subprocess.Popen([str(B),'serve-local-queue-tiny-batch',str(cat),'tiny',SHA,'0','256','1','100'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        assert select.select([p.stderr],[],[],30)[0];line=p.stderr.readline().decode();port=int(re.search(r'127\.0\.0\.1:(\d+)',line)[1]);base='/altra/v1/queue/'
        def req(path,body=None):
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=15)
            try:c.request('GET' if body is None else 'POST',base+path,None if body is None else json.dumps(body),{'Authorization':'Bearer '+keys['a'],'Content-Type':'application/json'});r=c.getresponse();x=json.loads(r.read());assert r.status==200,(r.status,x);return x
            finally:c.close()
        def rid(n):return {'request_id':f'{n:064x}'}
        def submit(n,ids,steps):return req('submit',{**rid(n),'alias':'tiny','sha256':SHA,'input_ids':ids,'max_tokens':steps})
        assert submit(1,[1,9038,2501]*21+[263],16)['state']=='queued'
        for _ in range(50):
            active=req('result',rid(1))
            if active['state']=='active':break
            time.sleep(.02)
        else:raise AssertionError('expected active long owner lane')
        assert submit(2,[1],3)['state']=='queued';time.sleep(.25)
        expired=req('result',rid(2));assert expired['state']=='expired' and expired['dispatch_sequence']==0 and expired['finish_reason']=='queue-expired' and expired['token_ids']==[] and expired['timing']['started_at_ns'] is None
        # The first owner's admitted work remains separately cancellable and no
        # expired work executes; expired budget released for new work.
        r=req('cancel',rid(1));assert r['state'] in ('cancel-requested','cancelled','complete')
        for _ in range(50):
            if req('result',rid(1))['state'] in ('cancelled','complete'):break
            time.sleep(.02)
        assert submit(3,[1],3)['state']=='queued'
        for _ in range(100):
            r=req('result',rid(3))
            if r['state']=='complete':break
            time.sleep(.02)
        assert r['state']=='complete' and r['token_ids']==[9038,2501,263]
    finally:
        if p.poll() is None:p.terminate()
        try:out,err=p.communicate(timeout=15)
        except subprocess.TimeoutExpired:p.kill();out,err=p.communicate()
        assert all(k.encode() not in err for k in keys.values())
print(json.dumps({'schema':1,'binary_sha256':hashlib.sha256(B.read_bytes()).hexdigest(),'model_sha256':SHA,'actual_queue_wait_ms':100,'actual_expired_before_dispatch':True,'actual_expired_output':[], 'actual_recovery_tokens':r['token_ids']},indent=2))
