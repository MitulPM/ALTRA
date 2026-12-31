#!/usr/bin/env python3
"""Actual Linux inherited-affinity native independent two-partition draft."""
import argparse,hashlib,json,os,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
MODE='q4k-converted-ffn-down'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(binary,target):
    assert digest(target)==SHA
    before=os.sched_getaffinity(0);cpus=sorted(before)[:2];assert len(cpus)==2
    affinity=','.join(map(str,cpus))
    def cli(*args,ok=True,scope=affinity):
        r=subprocess.run(['taskset','-c',scope,str(binary),*map(str,args)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[-1000:],r.stdout[-500:])
        if not ok:assert not r.stdout and b'ALTRA draft-state ' not in r.stderr and b'ALTRA draft-worker-final ' not in r.stderr
        return r
    topo=json.loads(cli('cpu-topology').stdout)
    assert topo['allowed_cpus']==cpus and topo['allowed_logical_cores']==2
    prompt=[1,9038,2501];steps=8
    expected=list(map(int,cli('generate','--model',target,'--sha256',SHA,'--context',128,'--max-tokens',steps,'--ids',*prompt).stdout.split()))
    assert expected==[263,931,29892,727,471,263,2217,7826]
    results=[]
    with tempfile.TemporaryDirectory(prefix='altra-draft-workers-') as d:
        d=Path(d);draft=d/'draft.gguf'
        receipt=json.loads(cli('tiny-draft-convert',target,SHA,draft).stdout);dsha=digest(draft)
        assert receipt['draft_sha256']==dsha and receipt['profile']==MODE
        def arguments(mode,dtype,workers,cap=1024**3,trace=True):
            return ['generate','--model',target,'--sha256',SHA,'--context',128,'--max-tokens',steps,
                    '--spec-type','separate','--draft-model',draft,'--draft-sha256',dsha,'--draft-depth',4,
                    '--draft-device','cpu','--draft-kv',dtype,'--draft-context',11,'--draft-threads',workers,
                    '--draft-quant',mode,'--trace','true' if trace else 'false','--ram-limit',cap,'--ids',*prompt]
        def marker(res,key,required=True):
            line=[json.loads(l[len(key):]) for l in res.stderr.decode().splitlines() if l.startswith(key)]
            assert len(line)==int(required),(key,res.stderr[-1000:]);return line[0] if line else None
        def witness(mode,dtype):
            serial=cli(*arguments(mode,dtype,1));parallel=cli(*arguments(mode,dtype,2))
            s=[json.loads(x) for x in serial.stdout.splitlines()];p=[json.loads(x) for x in parallel.stdout.splitlines()]
            assert s[1:]==p[1:],(mode,dtype,s,p)
            assert p[0]['threads']==2 and p[0]['target_threads']==1 and s[0]['threads']==1
            assert p[0]['extra_draft_workspace_reserved_bytes']==524288
            assert p[0]['joint_admitted_bytes']-s[0]['joint_admitted_bytes']==524288
            assert p[0]['draft_state_bytes']==s[0]['draft_state_bytes'] and p[-1]['token_ids']==expected
            assert not p[-1]['speed_claimed'] and not p[-1]['fallback_occurred']
            if mode==MODE:assert p[-1]['proposed_tokens']==8 and p[-1]['accepted_tokens']==8
            else:assert p[-1]['proposed_tokens']==10 and p[-1]['accepted_tokens']==7 and p[-1]['mismatch_windows']==1
            assert marker(serial,'ALTRA draft-worker-final ',False) is None
            m=marker(parallel,'ALTRA draft-worker-final ')
            n=len(prompt)+sum(max(0,len(e['proposed_ids'])-1) for e in p[1:-1])+steps-1
            assert m['draft_workers']==2 and m['target_workers']==1 and m['task_pool_width']>=2
            assert m['successful_draft_positions']==n and m['actual_projection_matvecs']==43*n and m['actual_projection_rows']==49856*n and m['actual_joined_partitions']==86*n
            assert m['actual_q4_k_matvecs']==(6*n if mode==MODE else 0) and m['actual_q8_matvecs']==(37*n if mode==MODE else 43*n) and m['actual_f32_matvecs']==0
            assert m['sampled_partition_thread_observations']==2*(1+n) and m['unknown_partition_thread_observations']==0
            assert m['distinct_observed_os_worker_threads']>=2,m
            assert m['extra_draft_workspace_reserved_bytes']==524288 and not m['physical_simultaneity_measured'] and not m['host_settings_changed'] and not m['speed_claimed'] and not m['fallback']
            assert marker(parallel,'ALTRA draft-state ')['draft_threads']==2
            if dtype!='f32':
                assert marker(serial,'ALTRA draft-kv-final ')==marker(parallel,'ALTRA draft-kv-final ')
            row={'quant':mode,'draft_sha256':dsha,'draft_kv':dtype,'actual_proposed':p[-1]['proposed_tokens'],'actual_accepted':p[-1]['accepted_tokens'],
                 'mismatch_windows':p[-1]['mismatch_windows'],'actual_target_ids':expected,'exact_complete_serial_vs_two_worker_proposal_confidence_and_commit_trace':True,
                 'one_worker_joint_bytes':s[0]['joint_admitted_bytes'],'two_worker_joint_bytes':p[0]['joint_admitted_bytes'],'dispatch':m}
            results.append(row);return row
        for dtype in ('f32','f16','bf16'):witness(MODE,dtype)
        cap=results[1]['two_worker_joint_bytes']
        plain=cli(*arguments(MODE,'f16',2,cap,False));assert list(map(int,plain.stdout.split()))==expected
        assert marker(plain,'ALTRA draft-worker-final ')['actual_joined_partitions']>0
        r=cli(*arguments(MODE,'f16',2,cap-1),ok=False);assert b'joint-memory-admission' in r.stderr
        r=cli(*arguments(MODE,'f16',2),ok=False,scope=str(cpus[0]));assert b'draft-workers-affinity-budget-before-model-map' in r.stderr
        r=cli(*arguments(MODE,'f16',3),ok=False);assert b'draft-threads-unqualified' in r.stderr
        assert digest(draft)==dsha;draft.unlink()
        raw=bytearray(target.read_bytes());_,ts,_,_,base,_=parse(raw);dims,code,offset=ts['output.weight'];assert dims==(288,32000) and code in (0,8)
        width=288*4 if code==0 else 288//32*34;offset=base+offset+expected[1]*width
        raw[offset:offset+width]=bytes(width);draft.write_bytes(raw);del raw;dsha=digest(draft)
        for dtype in ('f32','f16','bf16'):witness('q8-header-exact',dtype)
        assert digest(draft)==dsha
    assert digest(target)==SHA and os.sched_getaffinity(0)==before
    return {'schema':1,'binary_sha256':digest(binary),'target_sha256':SHA,'observed_inherited_affinity_cpu_count':len(cpus),
            'actual_worker_runs':results,'exact_two_worker_budget_untraced':True,'one_byte_under_refusal':True,'one_cpu_affinity_refusal_before_map':True,
            'invalid_worker_count_refused':True,'source_unchanged':True,'caller_affinity_unchanged':True,'physical_simultaneity_claimed':False,'speed_claimed':False}
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','target','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();r=verify(a.binary.resolve(),a.target.resolve())
    a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
