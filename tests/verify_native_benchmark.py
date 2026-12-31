#!/usr/bin/env python3
"""Actual native graph benchmark qualification; no speed or GPU claims."""
import argparse, csv, hashlib, io, json, shutil, subprocess, tempfile, time
from pathlib import Path

TINY='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
QWEN='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('--tiny',type=Path);p.add_argument('--qwen',type=Path);a=p.parse_args();b=a.binary.resolve()
    assert a.tiny or a.qwen
    bsha=digest(b);start=time.monotonic();witness=[]
    def invoke(*args,code=0):
        r=subprocess.run([b,*map(str,args)],capture_output=True,timeout=240)
        assert r.returncode==code,(args,r.returncode,r.stdout[-2000:],r.stderr[-1500:]);return r.stdout
    def reference(path,sha,ids,steps,context,mode):
        return list(map(int,invoke('generate','--model',path,'--sha256',sha,'--max-tokens',steps,'--context',context,'--mode',mode,'--ids',*ids).splitlines()))
    def sample(s,steps,pred):
        assert s['generated_count']==len(pred)==len(s['output_ids']) and s['output_ids']==pred
        assert s['finish_reason'] in ('length','eos')
        if s['finish_reason']=='length':assert len(pred)==steps
        assert len(s['decode_intervals_ns'])==len(pred)-1 and all(x>0 for x in s['decode_intervals_ns'])
        assert s['decode_ns']==sum(s['decode_intervals_ns'])
        assert s['first_token_ready_ns']>=s['state_setup_ns']+s['prefill_ns']>0
        assert s['request_elapsed_ns']>=s['first_token_ready_ns']+s['decode_ns']
        assert s['first_token_from_submission_ns']==s['first_token_ready_ns']+s['model_setup_ns']+s['queue_wait_ns']
        assert s['end_to_end_ns']==s['request_elapsed_ns']+s['model_setup_ns']+s['queue_wait_ns']
        if s['phase']=='cold':assert s['model_setup_ns']>0 and s['queue_wait_ns']==0
        else:assert s['model_setup_ns']==0 and s['queue_wait_ns']>0
    def check(path,kind,sha,mode,ids,steps,context,repeats=2,clients=2,as_csv=False):
        pred=reference(path,sha,ids,steps,context,mode)
        args=['bench-native',kind,path,sha,context,steps,repeats,clients,'json',mode,*ids]
        report=json.loads(invoke(*args))
        assert report['status']=='completed' and report['binary_sha256']==bsha and report['binary_bytes']==b.stat().st_size
        assert report['model_sha256']==sha and report['prompt_ids']==ids and report['prompt_count']==len(ids)
        assert report['context']==context and report['max_output']==steps and report['requested_mode']==mode
        assert report['seed'] is None and report['seed_used'] is False and report['sampler']=='greedy'
        assert report['backend']=='cpu' and report['graph_workers']==1 and report['max_active_graphs']==1
        assert report['repeats']==repeats and report['warm_offered_concurrency']==clients and report['warm_fresh_kv']
        assert report['cold_os_page_cache_controlled'] is False and report['producer_overlap_measured'] is False and report['external_comparison'] is False
        rows=report['samples'];assert len(rows)==repeats*(1+clients)
        for rep in range(repeats):
            group=rows[rep*(1+clients):(rep+1)*(1+clients)]
            assert all(s['repeat']==rep for s in group) and group[0]['phase']=='cold' and all(s['phase']=='warm' for s in group[1:])
            assert sorted(s['client'] for s in group[1:])==list(range(clients))
            for s in group:sample(s,steps,pred)
            if clients==2:assert group[2]['queue_wait_ns']>=group[1]['request_elapsed_ns'],group
        csv_report=None
        if as_csv:
            args[8]='csv';data=invoke(*args).decode('utf-8');csv_rows=list(csv.DictReader(io.StringIO(data)))
            assert len(csv_rows)==len(rows)
            for row in csv_rows:
                assert row['status']=='completed' and row['binary_sha256']==bsha and row['model_sha256']==sha and row['seed']=='' and row['seed_used']=='false'
                assert row['prompt_ids']==';'.join(map(str,ids)) and int(row['prompt_count'])==len(ids)
                assert row['warm_offered_concurrency']==str(clients) and row['max_active_graphs']=='1' and row['cold_os_page_cache_controlled']=='false'
                parsed={k:int(row[k]) for k in ('generated_count','decode_ns','first_token_ready_ns','request_elapsed_ns','state_setup_ns','prefill_ns','first_token_from_submission_ns','end_to_end_ns','model_setup_ns','queue_wait_ns')}
                parsed.update({'phase':row['phase'],'finish_reason':row['finish_reason'],'output_ids':list(map(int,row['output_ids'].split(';'))),'decode_intervals_ns':list(map(int,row['decode_intervals_ns'].split(';'))) if row['decode_intervals_ns'] else []})
                sample(parsed,steps,pred)
            csv_report=csv_rows
        witness.append({'kind':kind,'prompt_ids':ids,'steps':steps,'context':context,'native_exact_output':pred,'json':report,'csv':csv_report})
    if a.tiny:
        assert digest(a.tiny)==TINY
        check(a.tiny,'tiny',TINY,'scalar',[1],4,128,repeats=2,clients=2,as_csv=True)
        check(a.tiny,'tiny',TINY,'fast',[1,9038,2501,263,931],3,128,repeats=1,clients=1)
        with tempfile.TemporaryDirectory() as d:
            bad=Path(d)/'tampered.gguf';shutil.copyfile(a.tiny,bad)
            with bad.open('r+b') as f:f.write(b'F')
            refused=json.loads(invoke('bench-native','tiny',bad,TINY,128,1,1,1,'json','scalar',1,code=2))
            assert refused['status']=='refused-or-inconsistent' and refused['samples']==[]
        for invalid in ('129','0'):
            assert not invoke('bench-native','tiny',a.tiny,TINY,invalid,1,1,1,'json','scalar',1,code=2)
        assert digest(a.tiny)==TINY
    if a.qwen:
        assert digest(a.qwen)==QWEN
        check(a.qwen,'qwen2',QWEN,'q8zen4',[9707],3,16,repeats=2,clients=2,as_csv=True)
        check(a.qwen,'qwen2',QWEN,'q8zen4',[9707,271,9707,271,9707,271],2,32,repeats=1,clients=1)
        assert not invoke('bench-native','qwen2',a.qwen,QWEN,128,17,1,1,'json','q8zen4',9707,code=2)
        assert digest(a.qwen)==QWEN
    print(json.dumps({'status':'passed','binary_sha256':bsha,'actual_model_lanes':witness,'actual_sample_count':sum(len(w['json']['samples'])+len(w['csv'] or []) for w in witness),'wall_elapsed_ms':round((time.monotonic()-start)*1000),'no_performance_comparison':True,'cold_disk_cache_controlled':False,'max_active_native_graphs':1,'originals_unchanged':True}))

if __name__=='__main__':main()
