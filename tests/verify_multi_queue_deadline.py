#!/usr/bin/env python3
"""Dual-resident startup refusal, cross-model expiry and cancellation recovery."""
import json,tempfile,hashlib,os,subprocess,secrets,sys
from pathlib import Path
import verify_multi_queue as v
def verify(binary,tiny,qwen):
    v.checker.SPEC=v.SPEC
    binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    with tempfile.TemporaryDirectory(prefix='altra-dual-deadline-') as d:
        cat=Path(d)/'catalog'
        v.checker.call(binary,'catalog-init',cat)
        v.checker.call(binary,'catalog-add-reference',cat,'tiny',tiny,v.TINY_SHA)
        v.checker.call(binary,'catalog-add-reference',cat,'qwen',qwen,v.QWEN_SHA)
        keys={x:secrets.token_hex(32) for x in ('ALTRA_QUEUE_ADMIN_TOKEN','ALTRA_QUEUE_USER_A_TOKEN','ALTRA_QUEUE_USER_B_TOKEN')}
        base=[str(binary),'serve-local-multi-queue',str(cat),'tiny',v.TINY_SHA,'qwen',v.QWEN_SHA,'0','900','1','2','100']
        for i,value in [(6,v.TINY_SHA),(5,'tiny'),(9,'0'),(10,'9')]:
            args=base.copy();args[i]=value
            p=subprocess.run(args,env={**os.environ,**keys},capture_output=True,timeout=15)
            assert p.returncode==2 and b'listening' not in p.stderr,(p.returncode,p.stderr)
        t=v.Dual(binary,cat,tiny,qwen,wait=100)
        try:
            assert t.submit(30,[9707]*56,16,alias='qwen')[0]==200;t.wait(30,'active')
            assert t.submit(31,[1],role='b')[0]==200
            e=t.wait(31,'expired','b');assert e['dispatch_sequence']==0 and e['token_ids']==[] and e['alias']=='tiny'
            assert t.cancel(30)[1]['state']=='cancel-requested';t.wait(30,'cancelled')
            assert t.submit(32,[1])[0]==200
            a=t.wait(32,'complete');assert a['token_ids']==[9038,2501,263] and a['dispatch_sequence']==2
            assert t.status()['expired']==1 and all(x==t.maps[0] for x in t.maps)
            assert t.req(v.B+'stop',{},role='admin')[0]==200 and t.child.wait(timeout=5)==0
        finally:t.close()
    return {'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'exact_dual_invalid_startup_cases':4,'actual_other_model_deadline_expired_before_dispatch':True,'cancel_recovery_actual_tiny_ids':a['token_ids'],'dual_mapping_observations':len(t.maps),'wire_validated_responses':t.validated}
if __name__=='__main__':print(json.dumps(verify(*sys.argv[1:]),indent=2))
