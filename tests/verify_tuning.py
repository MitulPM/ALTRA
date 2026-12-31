#!/usr/bin/env python3
"""Real bounded CPU tune measurements; no fabricated eligible performance."""
import argparse, hashlib, json, os, platform, statistics, subprocess, tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('model',type=Path);a=p.parse_args()
b=str(a.binary.resolve());m=str(a.model.resolve());sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
with open(m,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==sha
binary_sha=hashlib.file_digest(Path(b).open('rb'),'sha256').hexdigest()
def cli(*args,code=0):
    r=subprocess.run([b,*map(str,args)],capture_output=True,timeout=180)
    assert r.returncode==code,(args[:3],r.returncode,r.stderr[-1200:],r.stdout[-500:]);return r

def j(*args,code=0):return json.loads(cli(*args,code=code).stdout)
def digest(file):return hashlib.file_digest(file.open('rb'),'sha256').hexdigest()
def tree(path):return {str(f.relative_to(path)):digest(f) for f in path.rglob('*') if f.is_file()}
results=[]
with tempfile.TemporaryDirectory(prefix='altra-tune-') as td:
    root=Path(td);reg=root/'registry';profile=root/'scalar.altra-profile'
    profile.write_text('ALTRA_PROFILE_V1\nmode=scalar\nthreads=1\ncontext=128\nmax-tokens=3\n');profile.chmod(0o600)
    cli('profiles-init',reg)
    created=j('profiles-import',reg,'work',profile)['revision_sha256']
    bound=j('profiles-bind',reg,'work',created,m,sha,'batch')['revision_sha256']
    original=tree(reg);original_profile=j('profiles-show',reg,'work')['record']['profile']
    assert 'mode=scalar\n' in original_profile
    def stable_registry():assert tree(reg)==original,'unexpected mutation of registry or history'
    for mode in ['fast']+(['q8a'] if platform.machine() in ('x86_64','AMD64') else []):
        args=[reg,'work',bound,m,sha,mode,3]
        plan=j('tune-plan',*args);p=plan['plan'];assert p['model_sha256']==sha and p['binary_sha256']==binary_sha and p['base_revision_sha256']==bound
        assert p['candidate']==mode and p['baseline']=='scalar' and p['paired_trials']==3 and p['prompts_per_trial']==2
        assert not plan['inference_run'] and not plan['profile_mutated'] and not p['auto_apply'];stable_registry()
        cert=root/f'{mode}.altra-tune.json';actual=cli('tune-run',*args,cert);raw=cert.read_bytes();c=json.loads(raw)
        assert raw==actual.stdout and cert.stat().st_mode&0o777==0o600 and c['plan']==p
        assert c['scalar_repeatable'] and c['candidate_repeatable']
        s=c['scalar_compute_ns'];v=c['candidate_compute_ns'];assert len(s)==len(v)==3 and min(s+v)>0
        assert c['scalar_median_ns']==statistics.median(s) and c['candidate_median_ns']==statistics.median(v)
        quality=(c['scalar_all_step_state_logits_sha256']==c['candidate_all_step_state_logits_sha256'] and c['scalar_output_sha256']==c['candidate_output_sha256'])
        wins=sum(y*100<x*95 for x,y in zip(s,v));assert c['paired_wins_over_five_percent']==wins
        eligible=quality and statistics.median(v)*100<statistics.median(s)*95 and wins>1
        assert c['exact_state_logits_and_output']==quality and c['decision']==('verified-benefit' if eligible else 'quality-mismatch' if not quality else 'no-verified-benefit')
        assert c['recommendation']==(mode if eligible else 'scalar') and not c['auto_apply'] and not c['whole_model_quality_certified']
        assert cli('tune-compare',cert,digest(cert),m).stdout==raw
        stable_registry();cli('tune-run',*args,cert,code=2);assert cert.read_bytes()==raw;stable_registry()
        cli('tune-plan',reg,'work','0'*64,m,sha,mode,3,code=2)
        cli('tune-run',reg,'work',bound,m,sha,mode,99,root/'over-budget.altra-tune.json',code=2)
        assert not (root/'over-budget.altra-tune.json').exists();stable_registry()
        # Stale/current revision, wrong cert digest and nonexistent source cases
        # must never mutate the real disposable registry.
        cli('tune-apply',reg,'work',created,cert,digest(cert),m,code=2)
        cli('tune-apply',reg,'work',bound,cert,'0'*64,m,code=2)
        cli('tune-apply',reg,'work',bound,cert,digest(cert),root/'missing-model',code=2);stable_registry()
        applied=False;rolled=False;fresh_refused=False
        if not eligible:
            r=cli('tune-apply',reg,'work',bound,cert,digest(cert),m,code=2);assert b'registry unchanged' in r.stderr
            cli('tune-rollback',reg,'work',bound,cert,digest(cert),code=2);stable_registry()
            # Deliberately forged canonical certificate fixture: exact SHA alone
            # isn't authenticity. Fresh actual requalification must still refuse
            # if the genuine candidate's state/logits differ, regardless of
            # claimed timings and supplied digest. No manufactured success.
            if not quality:
                f=json.loads(raw);f['candidate_compute_ns']=[max(1,x//2) for x in s];f['candidate_median_ns']=statistics.median(f['candidate_compute_ns'])
                f['paired_wins_over_five_percent']=3;f['candidate_all_step_state_logits_sha256']=f['scalar_all_step_state_logits_sha256'];f['candidate_output_sha256']=f['scalar_output_sha256'];f['candidate_repeatable']=True;f['scalar_repeatable']=True;f['exact_state_logits_and_output']=True;f['decision']='verified-benefit';f['recommendation']=mode
                forged=root/f'forged-{mode}.altra-tune.json';forged.write_text(json.dumps(f,separators=(',',':'))+'\n');forged.chmod(0o600)
                assert j('tune-compare',forged,digest(forged),m)['decision']=='verified-benefit'
                refused=cli('tune-apply',reg,'work',bound,forged,digest(forged),m,code=2)
                assert b'fresh exact quality/benefit not reproduced' in refused.stderr;stable_registry();fresh_refused=True
        else:
            # Only a genuinely eligible certificate can reach this path; actual
            # fresh requalification may legitimately still refuse noisy speed.
            r=subprocess.run([b,'tune-apply',str(reg),'work',bound,str(cert),digest(cert),m],capture_output=True,timeout=180)
            if r.returncode==0:
                applied=True;rev=json.loads(r.stdout)['revision_sha256'];current=j('profiles-show',reg,'work')['record']['profile'];assert current==original_profile.replace('mode=scalar\n',f'mode={mode}\n')
                baseline=cli('generate','--model',m,'--sha256',sha,'--context',128,'--max-tokens',3,'--mode','scalar','--ids',1,9038,2501).stdout
                assert cli('generate','--named-profile',reg,'work',rev,'--model',m,'--ids',1,9038,2501).stdout==baseline
                cli('tune-apply',reg,'work',bound,cert,digest(cert),m,code=2)
                ret=j('tune-rollback',reg,'work',rev,cert,digest(cert));assert ret['revision_sha256']!=bound
                assert j('profiles-show',reg,'work')['record']['profile']==original_profile;rolled=True
                assert cli('generate','--named-profile',reg,'work',ret['revision_sha256'],'--model',m,'--ids',1,9038,2501).stdout==baseline
                bound=ret['revision_sha256'];original=tree(reg)
            else:
                assert r.returncode==2 and b'fresh exact quality/benefit not reproduced' in r.stderr;stable_registry()
        results.append({'mode':mode,'scalar_compute_ns':s,'candidate_compute_ns':v,'quality_exact':quality,'decision':c['decision'],'observed_speedup':statistics.median(s)/statistics.median(v),'actual_apply':applied,'actual_rollback':rolled,'fresh_forgery_refused':fresh_refused,'certificate_sha256':digest(cert)})
print(json.dumps({'status':'passed','binary_sha256':binary_sha,'exact_model_sha256':sha,'actual_tuning_candidates':results,'verified_profile_cas_and_no_unqualified_mutation':True,'certificate_private_new_only':True,'successful_apply_and_rollback_observed':any(r['actual_apply'] and r['actual_rollback'] for r in results)}))
