#!/usr/bin/env python3
"""Actual native Mac Accelerate output against independent SDK CBLAS consumer."""
import argparse,hashlib,json,os,platform,struct,subprocess
from pathlib import Path
from verify_gguf_defensive_admission import parse
MODEL='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
PROMPTS=[[1],[1,9038,2501],[1,306,1724]];EPS=.002;CAP=1024**3

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def verify(binary,model,oracle,result):
    assert platform.system()=='Darwin' and platform.machine()=='arm64' and sha(model)==MODEL
    env={k:v for k,v in os.environ.items() if not k.startswith(('DYLD_','VECLIB_'))}
    def call(*args,extra=None,stdin=None):return subprocess.run([str(x) for x in args],input=stdin,env={**env,**(extra or {})},capture_output=True,timeout=120)
    ref=call(oracle,'identity');result['oracle_identity_exit']=ref.returncode;assert ref.returncode==0,ref.stderr
    ref=json.loads(ref.stdout);result['independent_c_identity']=ref;assert ref['cblas_int_bytes']==4 and ref['system_path_admitted']
    ident=call(binary,'tiny-accelerate-info');result['native_identity_exit']=ident.returncode;result['native_identity_stderr']=ident.stderr.decode(errors='replace')[:1000];assert ident.returncode==0,ident.stderr
    ident=json.loads(ident.stdout);result['actual_native_identity']=ident
    uuid,build=ident['macho_uuid'],ident['os_build'];assert ref['macho_uuid']==uuid and ref['os_build']==build and ident['image_file_sha256'] is None and not ident['blas_executed'] and not ident['model_mapped']
    raw=model.read_bytes();_,tensors,_,_,base,_=parse(raw);dims,code,off=tensors['output.weight'];assert dims==(288,32000) and code==8;del raw
    def args(ids,kind,cap=CAP,msha=MODEL,u=uuid,b=build,steps=8):return [binary,'tiny-accelerate-output',model,msha,u,b,cap,steps,kind,*ids]
    rows=0;worst=0.;nonbit=0;expected_cap=None
    def ordinary(ids):
        a=call(binary,'run-ids',model,8,*ids);assert a.returncode==0,a.stderr;return list(map(int,a.stdout.split()))
    for ids in PROMPTS:
        expected=ordinary(ids);a=call(*args(ids,'audit'));row={'prompt':ids,'ordinary_native_ids':expected,'audit_exit':a.returncode,'audit_stderr':a.stderr.decode(errors='replace')[:1000]};result['actual_cases'].append(row)
        actual=json.loads(a.stdout);row['actual_audit']=actual
        assert actual['macho_uuid']==uuid and actual['os_build']==build and actual['model_sha256']==MODEL and actual['image_file_sha256'] is None
        assert actual['actual_f32_output_matrix_bytes']==36864000 and actual['extra_workspace_reserved_bytes']==36864000+67108864 and actual['framework_workspace_reserve_estimate_bytes']==67108864 and actual['max_logit_tolerance']==EPS and actual['joint_admitted_bytes']-actual['actual_ready_lease_bytes']==256*1024*1024
        assert not actual['speed_claimed'] and not actual['physical_gpu_claimed'] and not actual['fallback'] and actual['actual_audit_native_output_comparison']
        if expected_cap is None:expected_cap=actual['joint_admitted_bytes']
        assert expected_cap==actual['joint_admitted_bytes']
        trace=actual['trace'];assert len(trace)==actual['actual_accelerate_calls']==len(ids)+len(actual['token_ids'])-1
        activations=b''.join(bytes.fromhex(x['activation_f32le_hex']) for x in trace);assert len(activations)==len(trace)*288*4
        c=call(oracle,'project',model,base+off,stdin=activations);assert c.returncode==0 and len(c.stdout)==len(trace)*32000*4,(c.returncode,c.stderr)
        for i,t in enumerate(trace):
            assert t['position']==i+1;t['independent_full_accelerate_logits_exact']=digest(c.stdout[i*128000:(i+1)*128000])==t['blas_logits_sha256']
            worst=max(worst,t['max_abs_logit_error']);nonbit+=t['blas_logits_sha256']!=t['scalar_logits_sha256'];rows+=1
        assert all(t['independent_full_accelerate_logits_exact'] for t in trace),('independent CBLAS full raw difference',ids)
        assert a.returncode==0 and actual['quality_gate'] and all(t['quality_gate'] and t['same_greedy'] and t['max_abs_logit_error']<=EPS for t in trace),('frozen native scalar comparison',ids)
        assert actual['token_ids']==expected,('native exact greedy IDs',ids)
        plain=call(*args(ids,'ids'));assert plain.returncode==0 and list(map(int,plain.stdout.split()))==expected,(plain.returncode,plain.stderr)
        receipt=[json.loads(x.split('ALTRA tiny-accelerate-output ',1)[1]) for x in plain.stderr.decode().splitlines() if x.startswith('ALTRA tiny-accelerate-output ')];assert len(receipt)==1 and receipt[0]['actual_accelerate_calls']==len(trace) and not receipt[0]['native_output_projection_executed'] and not receipt[0]['fallback'];row['actual_plain_receipt']=receipt[0]
    good=call(*args(PROMPTS[1],'ids',cap=expected_cap));assert good.returncode==0 and list(map(int,good.stdout.split()))==ordinary(PROMPTS[1])
    bad=[args([1],'ids',cap=expected_cap-1),args([1],'ids',msha='0'*64),args([1],'ids',u=('1' if uuid[0]!='1' else '2')*32),args([1],'ids',b='BAD123'),args([1],'ids',steps=9),args([32000],'ids'),args([1],'bad')]
    for q in bad:
        r=call(*q);assert r.returncode==2 and not r.stdout and b'ALTRA tiny-accelerate-output ' not in r.stderr
    for overrides in ({'DYLD_FRAMEWORK_PATH':'/altra-nonexistent-framework-test'},{'VECLIB_MAXIMUM_THREADS':'1'}):
        r=call(*args([1],'ids'),extra=overrides);assert r.returncode==2 and not r.stdout and b'ambient-loader-or-thread-overrides' in r.stderr
    assert sha(model)==MODEL and sha(binary)==result['binary_sha256'] and sha(oracle)==result['oracle_sha256'];result.update(actual_projection_rows=rows,independent_full_vocab_raw_rows_exact=rows,max_actual_scalar_logit_error=worst,nonbitexact_scalar_rows=nonbit,exact_cap_replay=True,one_byte_under_refused=True,refusals=len(bad)+2,source_artifacts_unchanged=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();
    for k in ('binary','model','oracle','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();b=a.binary.resolve(strict=True);m=a.model.resolve(strict=True);o=a.oracle.resolve(strict=True)
    r={'schema':1,'binary_sha256':sha(b),'model_sha256':sha(m),'oracle_sha256':sha(o),'declared_abs_logit_tolerance':EPS,'actual_cases':[],'failures':[],'speed_claimed':False,'physical_gpu_claimed':False}
    try:verify(b,m,o,r);r['qualified']=True
    except Exception as e:r['failures'].append(repr(e));r['qualified']=False
    finally:a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
    raise SystemExit(0 if r['qualified'] else 2)
