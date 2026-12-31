#!/usr/bin/env python3
"""Independent actual artifact resource arithmetic plus observed/hypothetical checks."""
import argparse, hashlib, json, math, os, struct, subprocess, tempfile
from pathlib import Path
# Independent raw metadata/table reader from same test directory.
from verify_gguf_defensive_admission import parse
MODELS={
 "tiny":"2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6",
 "dense":"1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9",
 "qwen":"ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e",
 "moe":"3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20",
}
M=1024*1024
def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True)
    for k in MODELS:p.add_argument('--'+k,type=Path,required=False)
    a=p.parse_args();b=a.binary.resolve();results=[]
    if not any(getattr(a,k) for k in MODELS):p.error('at least one model is required')
    def command(path,context,storage,budget,ok=True):
        r=subprocess.run([str(b),'resource-estimate',str(path),str(context),str(storage),str(budget)],capture_output=True,timeout=60)
        assert (r.returncode==0)==ok,(r.returncode,r.stdout,r.stderr)
        return json.loads(r.stdout)
    with tempfile.TemporaryDirectory() as td:
        storage=Path(td)
        for profile,sha in MODELS.items():
            path=getattr(a,profile)
            if path is None:continue
            with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==sha
            with path.open('rb') as f:prefix=f.read(32*M)
            md,ts,*_=parse(prefix)
            hist={};packed=experts=gpu_weights=gpu_buffers=gpu_stage=largest=proj_count=0
            for name,(dims,code,_) in ts.items():
                n=math.prod(dims);size=n*4 if code==0 else n//32*34
                assert code in (0,8),code
                h=hist.setdefault(code,[0,0]);h[0]+=1;h[1]+=size;packed+=size
                if name.endswith('_exps.weight'):experts+=size
                if code==8 and len(dims)==2 and name.endswith('.weight'):
                    proj_count+=1;gpu_weights+=size;gpu_buffers+=size+(dims[0]+dims[1])*4;gpu_stage+=dims[1]*4
                    largest=max(largest,size,dims[0]*4,dims[1]*4)
            if profile=='moe':assert experts>0
            for budget in ('auto','128','4096'):
                r=command(path,128,storage,budget)
                assert r['status']=='estimated' and r['graph_header_validated']
                assert not r['model_digest_verified'] and not r['inference_run'] and not r['runtime_validated'] and not r['network_requests']
                assert r['model_file_bytes']==path.stat().st_size and r['packed_tensor_bytes']==packed and r['expert_packed_bytes']==experts
                assert {i['type']:[i['tensors'],i['packed_bytes']] for i in r['tensor_types']}==hist
                if profile=='tiny':kv=6*128*288*8;rec=0;workspace=16*M
                elif profile=='dense':kv=128*8*512*8;rec=30*3*2048*4;workspace=256*M
                elif profile=='qwen':
                    kv=128*24*2*64*8;rec=0
                    workspace=16*M+(896*20+4864*6+151936*3+128*4)*8
                else:kv=2*6*128*512*4;rec=24*2*2048*4;workspace=2112*M
                c=r['cpu'];assert c['kv_reserved_bytes']==kv and c['recurrent_reserved_bytes']==rec,(profile,c)
                assert c['state_reserved_bytes']==kv+rec and c['scratch_reserved_bytes']==workspace,(profile,c)
                assert c['mapped_weight_reserve_bytes']==(0 if profile=='moe' else path.stat().st_size)
                assert c['host_total_reserve_bytes']==c['mapped_weight_reserve_bytes']+kv+rec+workspace+c['headroom_bytes']
                actual=r['host_observed']['admission_upper_bound_bytes']
                assert c['estimated_fit']==(None if actual is None else actual>=c['host_total_reserve_bytes'])
                assert r['host_observed']['swap_counted_as_ram'] is False and c['observed_peak_rss_bytes'] is None
                d=r['device_scenario'];o=r['device_observed']
                assert d['projection_tensor_count']==proj_count and d['projection_packed_weights_bytes']==gpu_weights
                assert d['resident_projection_device_buffers_bytes']==gpu_buffers and d['resident_host_staging_bytes']==gpu_stage and d['largest_single_buffer_bytes']==largest
                assert not o['physical_execution_verified'] and o['free_vram_bytes'] is None and not d['gpu_execution_admitted']
                assert d['native_projection_graph_candidate']==(profile=='dense')
                if budget!='auto':
                    expected=int(budget)*M
                    assert d['source']=='explicit-hypothetical' and d['budget_bytes']==expected
                    usable=expected-min(expected,max(256*M,expected//10))
                    assert d['usable_budget_bytes']==usable
                    assert d['resident_arithmetic_fit']==(proj_count>0 and gpu_buffers<=usable and largest<=usable)
                    if budget=='128':assert not d['resident_arithmetic_fit'] and not d['hybrid_at_least_one_chunk_each_projection_fits']
                elif o['global_capacity_bytes'] is None:
                    assert d['source']=='unavailable' and d['budget_bytes'] is None and d['resident_arithmetic_fit'] is None
                s=r['storage'];assert s['already_present_logical_model_bytes']==path.stat().st_size
                assert s['additional_full_copy_plus_reserve_bytes']==path.stat().st_size+64*M and not s['storage_bandwidth_measured']
                if os.name=='posix' and Path('/usr/bin/df').exists() and os.uname().sysname=='Linux':
                    assert type(s['target_available_bytes_observed']) is int and s['target_available_bytes_observed']>=0
                    assert s['additional_copy_estimated_fit']==(s['target_available_bytes_observed']>=s['additional_full_copy_plus_reserve_bytes'])
                assert s['medium_kind']=='unknown-not-assumed-ssd'
                assert s['streaming_expert_path_candidate']==(profile=='moe')
                results.append({'profile':profile,'model_sha256':sha,'budget':budget,'cpu_reserved_bytes':c['host_total_reserve_bytes'],'state_bytes':kv+rec,'projection_device_buffers_bytes':gpu_buffers,'driver_status':o['status'],'resident_arithmetic_fit':d['resident_arithmetic_fit'],'storage_available_bytes':s['target_available_bytes_observed'],'gpu_admitted':False,'expert_packed_bytes':experts,'streaming_expert_path_candidate':s['streaming_expert_path_candidate'],'storage_medium':s['medium_kind']})
        if a.tiny is not None:
            assert command(a.tiny,129,storage,'auto',ok=False)['reason']=='unqualified-model-or-context'
            assert command(a.tiny,128,storage,'0',ok=False)['reason']=='invalid-device-budget'
            assert command(a.tiny,0,storage,'auto',ok=False)['reason']=='invalid-context'
        unavailable=command(next(getattr(a,k) for k in MODELS if getattr(a,k) is not None),128,storage/'absent','auto')
        assert unavailable['storage']['target_available_bytes_observed'] is None and unavailable['storage']['additional_copy_estimated_fit'] is None
        print(json.dumps({'status':'pass','profiles':results,'refused_impossible_requests':3 if a.tiny is not None else 0,'unknown_storage_distinct':True,'physical_gpu_claim':False}))
if __name__=='__main__':main()
