#!/usr/bin/env python3
"""Explicit held-out real prompt check; no default promotion or global quality claim."""
import argparse, hashlib, json, math, secrets, socket, struct, subprocess, tempfile, time, urllib.request
from pathlib import Path
from verify_dense_reference_score import SHA,VOCAB,FLAGS,BASE,digest,identity,metrics
PROMPTS=[
    "List three practical ways to save water at home. Keep the answer brief.",
    "Complete this Python function and explain the return value:\ndef add(a, b):\n",
    "A small team is planning a community garden. They have a limited budget, a shared empty plot, and volunteers who can work only on weekends. The soil is dry, but the neighborhood has a spare rainwater tank and several old tools. The team wants to grow food without creating extra work for anyone. Suggest a practical first week plan and explain which two tasks should happen before buying seeds."
]
KL_BOUND=1e-12
LP_MAX_BOUND=2e-6
STEPS=2

def reference(server,model):
    refid=identity(server)
    assert digest(model)==SHA
    with tempfile.TemporaryFile() as log:
        sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
        args=[server,'-m',model,'--host','127.0.0.1','--port',str(port),'--api-key',key,*FLAGS]
        proc=subprocess.Popen(args,stdout=log,stderr=log);opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));url=f'http://127.0.0.1:{port}'
        def get(path,payload=None):
            req=urllib.request.Request(url+path,data=None if payload is None else json.dumps(payload).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
            with opener.open(req,timeout=180) as f:
                raw=f.read(96*1024*1024+1);assert len(raw)<=96*1024*1024;return json.loads(raw)
        try:
            for _ in range(300):
                try:
                    if get('/health')['status']=='ok':break
                except Exception:pass
                if proc.poll() is not None:
                    log.seek(0);raise RuntimeError(log.read().decode(errors='replace')[-4000:])
                time.sleep(.2)
            else:raise RuntimeError('reference startup timeout')
            rows=[]
            for prompt in PROMPTS:
                ids=get('/tokenize',{'content':prompt,'add_special':True,'parse_special':False})['tokens']
                assert all(type(i) is int and 0<=i<VOCAB for i in ids) and 8<len(ids)<128
                r=get('/completion',{**BASE,'prompt':ids,'n_predict':STEPS,'n_probs':VOCAB,'post_sampling_probs':False})
                assert r['timings']['cache_n']==0 and r['timings']['prompt_n']==len(ids) and not r['truncated']
                p=r['completion_probabilities'][0];top=p['top_logprobs'];assert len(top)==VOCAB
                lp=[None]*VOCAB
                for v in top:
                    i=v['id'];x=v['logprob'];assert type(i) is int and lp[i] is None and isinstance(x,(float,int)) and math.isfinite(x);lp[i]=x
                assert all(v is not None for v in lp)
                assert r['tokens'][0]==max(range(VOCAB),key=lambda k:(lp[k],-k))
                rows.append(dict(prompt=prompt,prompt_ids=ids,generated_ids=r['tokens'],first_logprobs=lp))
                print('reference prompt tokens',len(ids),'generated',r['tokens'],flush=True)
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    assert max(len(r['prompt_ids']) for r in rows)>64
    return dict(schema=1,model_sha256=SHA,comparator_identity=refid,comparator_flags=FLAGS,sampling=BASE,steps=STEPS,bounds=dict(kl=KL_BOUND,max_normalized_lp_abs=LP_MAX_BOUND),rows=rows)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--binary',type=Path);p.add_argument('--server',required=True,type=Path);p.add_argument('--model',required=True,type=Path);p.add_argument('--reference',required=True,type=Path);p.add_argument('--reference-only',action='store_true');p.add_argument('--reference-sha');p.add_argument('--output',type=Path)
    a=p.parse_args();assert digest(a.model)==SHA
    if a.reference_only:
        assert not a.reference.exists()
        ref=reference(a.server,a.model)
        with a.reference.open('x') as f:json.dump(ref,f,separators=(',',':'))
        print('reference_sha256',digest(a.reference));return
    assert a.binary and a.output and a.reference_sha and digest(a.reference)==a.reference_sha
    ref=json.loads(a.reference.read_text())
    assert ref['comparator_identity']==identity(a.server) and ref['model_sha256']==SHA and ref['comparator_flags']==FLAGS and ref['sampling']==BASE and ref['steps']==STEPS and ref['bounds']==dict(kl=KL_BOUND,max_normalized_lp_abs=LP_MAX_BOUND)
    assert [r['prompt'] for r in ref['rows']]==PROMPTS
    def call(*args,ok=True):
        r=subprocess.run([a.binary,*map(str,args)],capture_output=True,timeout=300)
        assert (r.returncode==0)==ok,(args[:3],r.returncode,r.stderr[-900:])
        if not ok:assert not r.stdout
        return r.stdout
    rows=[]
    for r in ref['rows']:
        ids=r['prompt_ids'];assert 8<len(ids)<128 and all(type(i) is int and 0<=i<VOCAB for i in ids)
        d=json.loads(call('lfm-run-ids-zen4',a.model,SHA,STEPS,'json',*ids))
        assert d['mode']=='explicit-bounded-comparator-cpu' and d['artifact_sha256']==SHA and d['context']==128 and d['prompt_tokens']==len(ids) and not d['default_changed'] and not d['whole_model_quality_gate_passed']
        raw=bytes.fromhex(d['first_logits_f32le_hex']);assert len(raw)==VOCAB*4 and hashlib.sha256(raw).hexdigest()==d['first_logits_f32le_sha256']
        logits=struct.unpack('<%sf'%VOCAB,raw);assert all(map(math.isfinite,logits))
        q=metrics(r['first_logprobs'],logits);q.pop('reference_target_log_probability');q.pop('native_target_log_probability')
        greedy=d['generated_ids']==r['generated_ids'];assert d['generated_ids'][0]==max(range(VOCAB),key=lambda k:(logits[k],-k))
        passed=greedy and q['reference_to_native_kl']<=KL_BOUND and q['normalized_logprob_max_abs']<=LP_MAX_BOUND
        rows.append(dict(prompt=r['prompt'],prompt_tokens=len(ids),native_ids=d['generated_ids'],reference_ids=r['generated_ids'],exact_greedy=greedy,first_logit_sha256=d['first_logits_f32le_sha256'],held_out_gate_passed=passed,**q))
        print('native prompt tokens',len(ids),'gate',passed,flush=True)
    # The ordinary IDs mode uses the original frozen short case; reject
    # incorrect identity and invalid/beyond-capacity argument before execution.
    expected=[124894,72]
    raw=call('lfm-run-ids-zen4',a.model,SHA,STEPS,'ids',124894)
    assert list(map(int,raw.split()))==expected
    call('lfm-run-ids-zen4',a.model,'0'*64,1,'ids',124894,ok=False)
    call('lfm-run-ids-zen4',a.model,SHA,2,'ids',*[124894]*128,ok=False)
    call('lfm-run-ids-zen4',a.model,SHA,1,'ids',128000,ok=False)
    report=dict(schema=1,binary_sha256=digest(a.binary),model_sha256=SHA,reference_sha256=digest(a.reference),reference_identity=ref['comparator_identity'],bounds=ref['bounds'],actual_held_out_prompts=len(rows),actual_aligned_values=len(rows)*VOCAB,actual_longest_prompt=max(r['prompt_tokens'] for r in rows),held_out_gate_passed=all(r['held_out_gate_passed'] for r in rows),ordinary_ids_exact=True,refusals=3,whole_model_quality_gate_passed=False,default_changed=False,original_unchanged=digest(a.model)==SHA,rows=rows)
    with a.output.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','reference_identity')}))
if __name__=='__main__':main()
