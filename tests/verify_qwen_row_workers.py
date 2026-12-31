#!/usr/bin/env python3
"""Actual opt-in exact scalar GQA loop restructuring, matched arithmetic."""
import hashlib,json,os,pathlib,re,subprocess,sys,time
from verify_qwen_task_quality import TASKS
SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def sha(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
b,m,o=map(pathlib.Path,sys.argv[1:]);assert not o.exists() and sha(m)==SHA
report={'binary_sha256':sha(b),'model_sha256':SHA,'scope':'same arithmetic and nonterminal head skip; descriptive prefill time, no default promotion','tasks':[],'passed':False}
def save():o.write_text(json.dumps(report,indent=2)+'\n')
save()
modes=['q8compat-attention-reference','q8compat-prefill-workers2']
for task in (TASKS[0],TASKS[-1]):
    tid,_,system,user,want,budget=task;args=['system',system,'user',user]
    prompt=list(map(int,subprocess.check_output([str(b),'qwen-chat-tokenize',str(m),'generate',*args],timeout=60).split()))
    cap=384;assert len(prompt)+budget<=cap
    row={'id':tid,'prompt_ids':prompt,'expected':want,'context':cap,'runs':[]};report['tasks'].append(row)
    for mode in modes:
        t=time.monotonic()
        r=subprocess.run([str(b),'qwen-chat-ids',str(m),str(cap),str(budget),mode,*args],capture_output=True,timeout=600)
        diag=r.stderr.decode(errors='replace');a=re.search(r'Qwen2 prefill_ns=(\d+) first_logits_f32le_sha256=([a-f0-9]{64}) kv_raw_sha256=([a-f0-9]{64}) nonterminal_logits_skipped=(\d+)',diag);f=re.search(r'Qwen2 finish=(eos|length) generated_tokens=(\d+) state_position=(\d+)',diag)
        entry={'mode':mode,'exit':r.returncode,'wall_seconds':time.monotonic()-t,'diagnostics':diag,'ids':list(map(int,r.stdout.split())) if r.returncode==0 else []};row['runs'].append(entry);save()
        assert r.returncode==0 and a and f
        if mode==modes[1]:
            receipt=json.loads(re.search(r'Qwen row-worker receipt (.+)',diag)[1]);entry['worker_receipt']=receipt
            n=len(prompt)
            assert receipt['prefill_workers']==2 and receipt['decode_workers']==1 and receipt['task_pool_width']>=2
            assert receipt['positions']==n and receipt['matvecs']==168*n+1 and receipt['rows']==304128*n+151936 and receipt['joined_partitions']==2*receipt['matvecs']
            assert receipt['sampled_threads']==2*(n+1) and receipt['unknown_threads']==0 and receipt['distinct_os_threads']>=2
            assert receipt['extra_workspace_reserved_bytes']==2097152 and not receipt['fallback'] and not receipt['host_settings_changed']
        entry.update({'prefill_ns':int(a[1]),'first_logits_sha256':a[2],'raw_kv_sha256':a[3],'skipped':int(a[4]),'finish':f[1],'position':int(f[3])})
        assert entry['skipped']==len(prompt)-1;save()
    a,c=row['runs'];row['exact']=all(a[k]==c[k] for k in ('first_logits_sha256','raw_kv_sha256','ids','finish','position','skipped'))
    row['observed_prefill_ratio']=a['prefill_ns']/c['prefill_ns'];save()
    print(json.dumps({'id':tid,'positions':len(prompt),'exact':row['exact'],'observed_prefill_ratio':row['observed_prefill_ratio']}),flush=True)
    assert row['exact']
r=subprocess.run([str(b),'qwen-chat-ids',str(m),'2049','1',modes[1],'user','Hello'],capture_output=True,timeout=60);assert r.returncode==2 and not r.stdout
report['upper_bound_refused']=True
allowed=os.sched_getaffinity(0);assert len(allowed)>=2
def restrict_child():os.sched_setaffinity(0,{min(allowed)})
r=subprocess.run([str(b),'qwen-chat-ids',str(m),'128','1',modes[1],'user','Hello'],capture_output=True,timeout=60,preexec_fn=restrict_child)
assert r.returncode==2 and not r.stdout and b'before model map' in r.stderr
report['single_cpu_affinity_refused_pre_map']=True
assert sha(m)==SHA and sha(b)==report['binary_sha256'];report['passed']=True;save()
