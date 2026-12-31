#!/usr/bin/env python3
"""Proactive idle stale detection must still publish one authenticated fault 503."""
import hashlib,http.client,json,os,re,secrets,select,shutil,subprocess,sys,tempfile,time
from pathlib import Path
B,M=map(lambda x:Path(x).resolve(strict=True),sys.argv[1:]);SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';assert hashlib.file_digest(M.open('rb'),'sha256').hexdigest()==SHA
results=[]
for cmd in ('serve-local-queue','serve-local-queue-tiny-batch'):
    with tempfile.TemporaryDirectory(prefix='altra-queue-fault-') as d:
        d=Path(d);cat=d/'catalog';m=d/'current.gguf';shutil.copyfile(M,m)
        subprocess.check_call([str(B),'catalog-init',str(cat)],stdout=subprocess.DEVNULL);subprocess.check_call([str(B),'catalog-add-reference',str(cat),'tiny',str(m),SHA],stdout=subprocess.DEVNULL)
        keys={r:secrets.token_hex(32) for r in ('admin','a','b')};env={**os.environ,'ALTRA_QUEUE_ADMIN_TOKEN':keys['admin'],'ALTRA_QUEUE_USER_A_TOKEN':keys['a'],'ALTRA_QUEUE_USER_B_TOKEN':keys['b']}
        p=subprocess.Popen([str(B),cmd,str(cat),'tiny',SHA,'0','16','1','15000'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            assert select.select([p.stderr],[],[],30)[0];line=p.stderr.readline().decode();port=int(re.search(r'127\.0\.0\.1:(\d+)',line)[1])
            def health():
                c=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
                try:c.request('GET','/health',headers={'Authorization':'Bearer '+keys['admin']});r=c.getresponse();return r.status,json.loads(r.read())
                finally:c.close()
            code,row=health();assert code==200
            replacement=d/'replacement.gguf';shutil.copyfile(m,replacement)
            with replacement.open('r+b') as f:f.write(b'BAD!')
            os.replace(replacement,m)
            # Deliberately allow several idle scheduler iterations before the
            # health request. This reproduces the prior proactive-exit race.
            time.sleep(.20)
            code,row=health();assert code==503
            if cmd=='serve-local-queue':assert row['service']['health']=='faulted' and not row['service']['admission_open']
            else:assert row['status']=='faulted' and not row['admission_open']
            assert p.wait(timeout=5)==2
            results.append({'profile':cmd,'actual_fault_status':503,'actual_closed_exit':2,'delay_ms':200,'no_admission':True})
        finally:
            if p.poll() is None:p.terminate()
            try:o,e=p.communicate(timeout=15)
            except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
            assert all(k.encode() not in e for k in keys.values())
print(json.dumps({'schema':1,'binary_sha256':hashlib.sha256(B.read_bytes()).hexdigest(),'model_sha256':SHA,'results':results},indent=2))
