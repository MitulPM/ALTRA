#!/usr/bin/env python3
"""Pinned native dense LFM teacher-forced vs genuine llama.cpp distribution.

Comparator API returns normalized log-probs, not raw logits. Renormalize both
full aligned vocabularies in FP64 for distribution metrics, never call their
absolute raw-logit values equal. All model executions are sequential.
"""
import argparse, hashlib, json, math, os, secrets, socket, struct, subprocess, tempfile, time, urllib.request
from pathlib import Path

SHA='1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9';VOCAB=128000
IDS=[124894,35808,585,22,358];CONTEXT=128
FLAGS=['--offline','-t','1','-tb','1','-ngl','0','-c','128','-np','1','-b','32','-ub','32','-ctk','f32','-ctv','f32','-fa','off','--no-cache-prompt','--cache-reuse','0','--no-cache-idle-slots','--no-context-shift','--no-webui','--no-slots']
BASE={'temperature':0,'seed':1,'top_k':0,'top_p':1,'min_p':0,'repeat_penalty':1,'cache_prompt':False,'return_tokens':True,'stream':False,'id_slot':0,'dry_multiplier':0,'presence_penalty':0,'frequency_penalty':0,'ignore_eos':False}

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def identity(server):
    names=sorted({p.resolve() for pattern in ('libllama*.so*','libggml*.so*') for p in server.parent.glob(pattern) if p.is_file()})
    version=subprocess.run([server,'--version'],capture_output=True,timeout=20,check=True)
    v=(version.stdout+version.stderr).decode('utf-8',errors='replace')
    assert '13368' in v,v
    return {'binary_sha256':digest(server),'libraries':{p.name:digest(p) for p in names},'pinned_version':v.strip().splitlines()[-3:]}

def reference(server,model):
    refid=identity(server);assert digest(model)==SHA
    with tempfile.TemporaryFile() as log:
        sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();key=secrets.token_hex(32)
        args=[server,'-m',model,'--host','127.0.0.1','--port',str(port),'--api-key',key,*FLAGS]
        proc=subprocess.Popen(args,stdout=log,stderr=log);opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));url=f'http://127.0.0.1:{port}'
        def get(path,payload=None):
            req=urllib.request.Request(url+path,data=None if payload is None else json.dumps(payload).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
            with opener.open(req,timeout=120) as f:
                raw=f.read(64*1024*1024+1);assert len(raw)<=64*1024*1024;return json.loads(raw)
        try:
            for _ in range(300):
                try:
                    if get('/health')['status']=='ok':break
                except Exception:pass
                if proc.poll() is not None:raise RuntimeError('reference exited')
                time.sleep(.2)
            else:raise RuntimeError('reference startup timeout')
            seq=[]
            for prefix in ([124894],[124894,35808]):
                r=get('/completion',{**BASE,'prompt':prefix,'n_predict':3})
                assert r['timings']['cache_n']==0 and r['timings']['prompt_n']==len(prefix) and r['truncated'] is False
                seq.append({'prompt_ids':prefix,'output_ids':r['tokens']})
            assert seq[0]['output_ids']==[124894,72,585] and seq[1]['output_ids']==[585,22,358],seq
            rows=[]
            for i in range(1,len(IDS)):
                prefix=IDS[:i]
                r=get('/completion',{**BASE,'prompt':prefix,'n_predict':1,'n_probs':VOCAB,'post_sampling_probs':False})
                assert r['timings']['cache_n']==0 and r['timings']['prompt_n']==len(prefix) and r['truncated'] is False
                settings=r['generation_settings'];assert settings['temperature']==0 and settings['seed']==1 and settings['top_k']==0 and settings['top_p']==1 and settings['min_p']==0 and settings['repeat_penalty']==1
                p=r['completion_probabilities'][0];top=p['top_logprobs'];assert len(top)==VOCAB
                lp=[None]*VOCAB
                for v in top:
                    n=v['id'];value=v['logprob'];assert type(n)==int and 0<=n<VOCAB and lp[n] is None and isinstance(value,(int,float)) and math.isfinite(value)
                    lp[n]=value
                assert all(v is not None for v in lp)
                assert r['tokens']==[max(range(VOCAB),key=lambda k:(lp[k],-k))]
                rows.append({'prefix_ids':prefix,'target_id':IDS[i],'greedy_id':r['tokens'][0],'raw_logprobs':lp})
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    assert digest(model)==SHA
    return {'schema':1,'model_sha256':SHA,'comparator_identity':refid,'comparator_flags':FLAGS,'sampling':BASE,'teacher_forced_ids':IDS,'sequence_checks':seq,'positions':rows,'distribution_kind':'actual full pre-sampling API log-probabilities, not raw logits','original_unchanged':True}

def lognorm(values):
    high=max(values);z=high+math.log(math.fsum(math.exp(x-high) for x in values));return [x-z for x in values],z

def vector_hash(values):return hashlib.sha256(struct.pack('<%sf'%len(values),*values)).hexdigest()

def metrics(ref,native):
    la,za=lognorm(ref);lb,zb=lognorm(native)
    delta=[x-y for x,y in zip(la,lb)]
    pa=[math.exp(x) for x in la];pb=[math.exp(x) for x in lb]
    kld_a=math.fsum(p*d for p,d in zip(pa,delta));kld_b=math.fsum(-p*d for p,d in zip(pb,delta))
    assert kld_a>=-1e-12 and kld_b>=-1e-12
    return {'reference_raw_prob_mass':math.exp(za),'reference_to_native_kl':max(0,kld_a),'native_to_reference_kl':max(0,kld_b),'normalized_logprob_mse':math.fsum(d*d for d in delta)/VOCAB,'normalized_logprob_max_abs':max(map(abs,delta)),'reference_target_log_probability':la,'native_target_log_probability':lb}

def native(binary,model,arithmetic):
    r=subprocess.run([binary,'lfm-reference-score',model,SHA,arithmetic,'8','full',*map(str,IDS)],capture_output=True,timeout=240)
    assert r.returncode==0,(r.returncode,r.stderr[-1000:]);return json.loads(r.stdout)

def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path);p.add_argument('--server',required=True,type=Path);p.add_argument('--model',required=True,type=Path);p.add_argument('--reference-cache',required=True,type=Path);p.add_argument('--reference-only',action='store_true');p.add_argument('--reference-sha');p.add_argument('--output',type=Path);p.add_argument('--ablations',action='store_true',help='diagnostic only: separately vary activation matvec and RMS arithmetic');a=p.parse_args()
    model=a.model.resolve();server=a.server.resolve();assert digest(model)==SHA
    if a.reference_only:
        # Explicit one-time disposable comparator run. Never silently reuse an
        # unrelated cache or download a replacement comparator/model.
        assert not a.reference_cache.exists();ref=reference(server,model)
        with a.reference_cache.open('x') as f:json.dump(ref,f,separators=(',',':'))
        print(json.dumps({'status':'reference-only','cache_sha256':digest(a.reference_cache),'positions':len(ref['positions']),'full_vocab':VOCAB}));return
    assert a.binary and a.output and a.reference_cache.is_file() and a.reference_sha and len(a.reference_sha)==64
    assert digest(a.reference_cache)==a.reference_sha, 'reference cache digest changed; refuse untrusted comparison'
    binary=a.binary.resolve();ref=json.loads(a.reference_cache.read_text());assert ref['model_sha256']==SHA and ref['comparator_identity']==identity(server) and ref['comparator_flags']==FLAGS and ref['sampling']==BASE and ref['teacher_forced_ids']==IDS
    assert len(ref['positions'])==len(IDS)-1 and len(ref['sequence_checks'])==2
    # Independent exact vocabulary metadata hash from the same artifact bytes.
    h=json.loads(subprocess.check_output([binary,'inspect-gguf',model],timeout=30));tok=next(x for x in h['metadata'] if x['key']=='tokenizer.ggml.tokens')
    with model.open('rb') as f:f.seek(tok['offset']);vh=hashlib.sha256(f.read(tok['bytes'])).hexdigest()
    report={'schema':1,'status':'passed','binary_sha256':digest(binary),'model_sha256':SHA,'reference_cache_sha256':digest(a.reference_cache),'comparator_identity':ref['comparator_identity'],'comparator_flags':FLAGS,'teacher_forced_ids':IDS,'vocabulary_metadata_value_sha256':vh,'reference_sequence_checks':ref['sequence_checks'],'scope':'four teacher-forced positions, full aligned 128k token distributions; comparator API pre-sampling log-probabilities FP32 approximate normalization, renormalized FP64; not raw-logit equivalence or representative language-task accuracy','modes':{}}
    for mode in (('fast','compat','q8-only','rms-only') if a.ablations else ('fast','compat')):
        d=native(binary,model,mode)
        assert d['artifact_sha256']==SHA and d['context']==128 and d['workers']==1 and d['vocabulary_count']==VOCAB and d['vocabulary_metadata_value_sha256']==vh and d['arithmetic']==mode and d['teacher_forced'] and d['full_logits_exported'] and not d['quality_gate_passed']
        rows=[];sum_native=0.;sum_ref=0.
        for i,(row,rr) in enumerate(zip(d['positions'],ref['positions'])):
            target=IDS[i+1];assert row['position']==i+1 and row['input_id']==IDS[i] and row['target_id']==target and rr['prefix_ids']==IDS[:i+1] and rr['target_id']==target
            raw=bytes.fromhex(row['logits_f32le_hex']);assert len(raw)==VOCAB*4 and hashlib.sha256(raw).hexdigest()==row['logits_f32le_sha256']
            logits=struct.unpack('<%sf'%VOCAB,raw);assert all(map(math.isfinite,logits));ll=rr['raw_logprobs'];assert len(ll)==VOCAB and all(map(math.isfinite,ll))
            q=metrics(ll,logits);la=q.pop('reference_target_log_probability');lb=q.pop('native_target_log_probability');sum_ref+=la[target];sum_native+=lb[target]
            best=max(range(VOCAB),key=lambda k:(logits[k],-k));rank=1+sum(x>logits[target] or (x==logits[target] and j<target) for j,x in enumerate(logits))
            assert row['greedy_id']==best and row['target_rank']==rank and abs(row['target_log_probability']-lb[target])<1e-7
            top=sorted(range(VOCAB),key=lambda k:(-logits[k],k))[:8];assert [x['id'] for x in row['top_k']]==top
            rt=sorted(range(VOCAB),key=lambda k:(-ll[k],k))[:8]
            rows.append({'position':i+1,'target_id':target,'native_greedy':best,'reference_greedy':rr['greedy_id'],'native_target_rank':rank,'native_target_log_probability':lb[target],'reference_target_log_probability':la[target],'reference_top8':rt,'native_top8':top,'native_f32le_sha256':row['logits_f32le_sha256'],'reference_api_logprob_vector_sha256':vector_hash(ll),'decisive_margin_22_minus_1278_native':logits[22]-logits[1278],'decisive_margin_22_minus_1278_reference':ll[22]-ll[1278],**q})
        assert len(rows)==len(IDS)-1
        assert abs(d['mean_nll']+sum_native/len(rows))<1e-7
        report['modes'][mode]={'positions':rows,'native_ppl':math.exp(-sum_native/len(rows)),'reference_ppl':math.exp(-sum_ref/len(rows)),'quality_gate_passed':False}
    # Actual historical failing position must still distinguish the modes;
    # compat is the qualified explicit policy, never relabel the fast path.
    decision=2;f=report['modes']['fast']['positions'][decision];c=report['modes']['compat']['positions'][decision]
    assert f['native_greedy']==1278 and c['native_greedy']==22 and c['reference_greedy']==22
    assert all(row['native_greedy']==row['reference_greedy'] for row in report['modes']['compat']['positions'])
    report['compat_reduces_decisive_kl']=c['reference_to_native_kl']<f['reference_to_native_kl']
    if a.ablations:
        # The two original paths remain exact, and all four are independently
        # compared on the same full-vocabulary distributions. No thresholds
        # are changed; no winner is promoted from this narrow experiment.
        report['two_factor_ablation']={
            'axes': {'fast':[False,False],'q8-only':[True,False],'rms-only':[False,True],'compat':[True,True]},
            'axis_order':['q8_activation_lane_matvec','f32_product_scale_rms'],
            'decisive_position':decision+1,
            'greedy_matches':{m:sum(row['native_greedy']==row['reference_greedy'] for row in v['positions']) for m,v in report['modes'].items()},
            'decisive_reference_to_native_kl':{m:v['positions'][decision]['reference_to_native_kl'] for m,v in report['modes'].items()},
            'decisive_margin_22_minus_1278':{m:v['positions'][decision]['decisive_margin_22_minus_1278_native'] for m,v in report['modes'].items()},
            'scope':'Factor isolation at native graph arithmetic policy, not broad quality qualification or production change.',
        }
    assert digest(model)==SHA;report['original_unchanged']=True
    with a.output.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({'status':'passed','binary_sha256':report['binary_sha256'],'positions_per_mode':len(IDS)-1,'aligned_values_per_mode':VOCAB*(len(IDS)-1),'fast_decisive_kl':report['modes']['fast']['positions'][2]['reference_to_native_kl'],'compat_decisive_kl':report['modes']['compat']['positions'][2]['reference_to_native_kl'],'compat_greedy_match_all':True,'quality_gate_passed':False}))

if __name__=='__main__':main()
