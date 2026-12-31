#!/usr/bin/env python3
"""Actual pinned Qwen 481+ prompt full-head/skip parity and explicit HTTP profile."""
import argparse,hashlib,http.client,json,os,pathlib,re,selectors,subprocess,time
SHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run():
    ap=argparse.ArgumentParser()
    for n in ('binary','model','output'):ap.add_argument('--'+n,type=pathlib.Path,required=True)
    a=ap.parse_args();assert not a.output.exists() and sha(a.model)==SHA
    result={'schema':1,'binary_sha256':sha(a.binary),'model_sha256':SHA,'status':'started','context':768,'deadline_ms':90000,'actual_cli_runs':[],'http_result':None,'physical_gpu_claimed':False,'default_changed':False}
    def persist():a.output.write_text(json.dumps(result,indent=2)+'\n')
    def invoke(*args,timeout=300):return subprocess.run([str(a.binary),*map(str,args)],capture_output=True,timeout=timeout)
    try:
        # A fixed public synthetic plain-text conversation, NEVER real agent content.
        # Each message stays within the real 2048B service cap.
        system=' x'*450;user='Reply only the digit seven.'
        def ids_for(text):
            p=invoke('qwen-chat-tokenize',a.model,'generate','system',text,'user',user,timeout=30)
            assert p.returncode==0
            return list(map(int,p.stdout.split()))
        n=ids_for(system);delta=481-len(n);system+=' x'*max(0,delta)
        if delta<0:system=' x'*(450+delta)
        tokens=ids_for(system)
        assert len(tokens)==481 and len(system.encode())<=2048 and len(user.encode())<=2048
        result['prompt_tokens']=len(tokens);result['prompt_ids_sha256']=hashlib.sha256(json.dumps(tokens,separators=(',',':')).encode()).hexdigest();persist()
        pattern=r'Qwen2 prefill_ns=(\d+) first_logits_f32le_sha256=([0-9a-f]{64}) kv_raw_sha256=([0-9a-f]{64}) nonterminal_logits_skipped=(\d+)'
        for mode in ('q8zen4-measure','q8zen4-prefill'):
            begin=time.monotonic_ns()
            p=invoke('qwen-chat-ids',a.model,768,1,mode,'system',system,'user',user,timeout=480)
            wall=time.monotonic_ns()-begin;diag=p.stderr.decode('utf8','replace');m=re.search(pattern,diag)
            r={'mode':mode,'exit':p.returncode,'wall_ns':wall}
            if m:r.update(prefill_ns=int(m[1]),first_logits_sha256=m[2],kv_sha256=m[3],skipped=int(m[4]))
            if p.returncode==0:r['ids']=list(map(int,p.stdout.split()))
            result['actual_cli_runs'].append(r);persist()
            assert p.returncode==0 and m and len(r['ids'])==1 and r['skipped']==(480 if mode.endswith('prefill') else 0),(mode,p.returncode,diag[-500:])
        x,y=result['actual_cli_runs']
        result['exact_long_state_logits_id_parity']=all(x[k]==y[k] for k in ('first_logits_sha256','kv_sha256','ids'))
        assert result['exact_long_state_logits_id_parity'];persist()
        expect=invoke('qwen-detokenize',a.model,'skip',*x['ids'],timeout=30)
        assert expect.returncode==0;expected=expect.stdout.decode('utf8')
        # Same actual native wire command; no deadline changes or text rewrite.
        key='0123456789abcdef'*4
        p=subprocess.Popen([str(a.binary),'serve-local-qwen-api-context-prefill',str(a.model),'0','3'],env={**os.environ,'ALTRA_HTTP_TOKEN':key},stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            sel=selectors.DefaultSelector();sel.register(p.stderr,selectors.EVENT_READ)
            assert sel.select(timeout=90),'listener did not become ready'
            ready=p.stderr.readline();m=re.search(rb'http://127\.0\.0\.1:(\d+); bearer required',ready);assert m,ready[:160]
            port=int(m[1]);headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'}
            def request(path,body=None):
                c=http.client.HTTPConnection('127.0.0.1',port,timeout=110)
                try:
                    c.request('GET' if body is None else 'POST',path,body=None if body is None else json.dumps(body).encode(),headers=headers)
                    r=c.getresponse();return r.status,json.loads(r.read(65537))
                finally:c.close()
            code,cap=request('/altra/v1/capabilities');assert code==200
            active=cap['active_configuration'];assert active['prefill_skip_nonterminal_logits'] and active['context']==768 and active['inference_boundary_deadline_ms']==90000
            result['actual_http_active_profile']=active
            request_body={'model':'qwen25-pinned-q8','messages':[{'role':'system','content':system},{'role':'user','content':user}],'max_tokens':1,'stream':False,'temperature':0}
            begin=time.monotonic_ns();code,raw=request('/v1/chat/completions',request_body);duration=time.monotonic_ns()-begin
            result['http_result']={'status':code,'wall_ns':duration,'expected_text_sha256':hashlib.sha256(expect.stdout).hexdigest()}
            if code==200:
                choice=raw['choices'][0];text=choice['message']['content'];usage=raw['usage']
                assert usage['prompt_tokens']==481 and usage['completion_tokens']==1 and text==expected
                result['http_result'].update(text_sha256=hashlib.sha256(text.encode()).hexdigest(),usage=usage,exact_cli_text=True)
            else:result['http_result']['native_error_code']=raw.get('error',{}).get('code')
            persist()
            # Request above cap refused before execution, no truncation.
            oversized={**request_body,'messages':[{'role':'system','content':'x'*2049},{'role':'user','content':user}]}
            bad,_=request('/v1/chat/completions',oversized);assert bad==400
            out,err=p.communicate(timeout=15)
            assert p.returncode==0
            marks=re.findall(rb'ALTRA qwen-prefill positions=(\d+) skipped=(\d+)',err)
            result['actual_http_prefill_marks']=[[int(n),int(s)] for n,s in marks]
            if code==200:assert result['actual_http_prefill_marks']==[[481,480]]
            result['over_message_limit_refused']=True
        finally:
            if p.poll() is None:p.terminate();p.wait(timeout=15)
        assert sha(a.model)==SHA and sha(a.binary)==result['binary_sha256']
        result['source_unchanged']=True
        result['status']='pass' if result['http_result']['status']==200 else 'held_http_deadline_or_refusal'
        return 0 if result['status']=='pass' else 2
    finally:
        persist();print(json.dumps(result,indent=2))
if __name__=='__main__':raise SystemExit(run())
