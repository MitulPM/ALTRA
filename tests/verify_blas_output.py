#!/usr/bin/env python3
"""Independent actual retained-system CBLAS output-head numerical witness."""
import argparse,ctypes as C,hashlib,json,os,subprocess
from pathlib import Path
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np
from verify_gguf_defensive_admission import parse
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
BLAS=Path('/usr/lib/x86_64-linux-gnu/blas/libblas.so.3.12.1')
BSHA='2b3fdbf8e9daa85ce62e449b9738cad4c8b50ba220342f51501c9ade19670895'
EPS=.002
PROMPTS=[[1],[1,9038,2501],[1,306,1724]]
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(binary,model,result):
    assert digest(model)==SHA and BLAS.is_file() and not BLAS.is_symlink() and BLAS.stat().st_size==505696 and digest(BLAS)==BSHA
    env={k:v for k,v in os.environ.items() if k not in ('LD_PRELOAD','LD_LIBRARY_PATH','LD_AUDIT')}
    # Independently decode every real selected Q8 output block. This is a
    # test-only NumPy materialization, not an ALTRA engine dependency.
    raw=model.read_bytes();_,ts,_,_,base,_=parse(raw);dims,code,off=ts['output.weight']
    assert dims==(288,32000) and code==8
    blocks=np.frombuffer(raw,np.uint8,count=32000*9*34,offset=base+off).reshape(-1,34)
    scales=np.ascontiguousarray(blocks[:,:2]).view('<f2').astype(np.float32)
    matrix=np.ascontiguousarray((blocks[:,2:].view(np.int8).astype(np.float32)*scales).reshape(32000,288))
    assert matrix.nbytes==36864000 and np.isfinite(matrix).all()
    del raw,blocks,scales
    lib=C.CDLL(str(BLAS));gemv=lib.cblas_sgemv
    gemv.argtypes=[C.c_int,C.c_int,C.c_int,C.c_int,C.c_float,C.c_void_p,C.c_int,C.c_void_p,C.c_int,C.c_float,C.c_void_p,C.c_int]
    gemv.restype=None
    def call(*args,extra_env=None):
        return subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=120,env={**env,**(extra_env or {})})
    def ordinary(prompt):
        p=call('run-ids',model,8,*prompt);assert p.returncode==0,p.stderr
        return list(map(int,p.stdout.split()))
    def args(prompt,mode,cap=1024**3,msha=SHA,bsha=BSHA,steps=8):
        return ['tiny-blas-output',model,msha,bsha,cap,steps,mode,*prompt]
    expected_total=None;total_rows=0;max_error=0.0;not_bit_exact=0
    for prompt in PROMPTS:
        baseline=ordinary(prompt)
        if prompt==[1,9038,2501]:assert baseline==[263,931,29892,727,471,263,2217,7826]
        a=call(*args(prompt,'audit'));row={'prompt':prompt,'ordinary_target_ids':baseline,'audit_exit':a.returncode,'audit_stderr':a.stderr.decode(errors='replace')[-1200:]}
        result['actual_cases'].append(row)
        try:receipt=json.loads(a.stdout)
        except ValueError:raise AssertionError(('missing native audit receipt',a.returncode,a.stderr[-1000:]))
        # Persist full raw activation/hash audit even if a strict quality
        # gate fails, never discard or recompute the frozen case.
        row['actual_audit']=receipt
        assert receipt['model_sha256']==SHA and receipt['system_library_sha256']==BSHA
        assert receipt['actual_f32_output_matrix_bytes']==36864000 and receipt['extra_workspace_reserved_bytes']==37369696
        assert receipt['joint_admitted_bytes']-receipt['actual_ready_lease_bytes']==256*1024*1024
        assert receipt['max_logit_tolerance']==EPS and receipt['actual_audit_native_output_comparison'] and not receipt['fallback'] and not receipt['speed_claimed']
        if expected_total is None:expected_total=receipt['joint_admitted_bytes']
        assert receipt['joint_admitted_bytes']==expected_total
        ids=receipt['token_ids'];trace=receipt['trace']
        assert len(trace)==receipt['actual_blas_calls']==len(prompt)+len(ids)-1
        for i,r in enumerate(trace,1):
            x=np.frombuffer(bytes.fromhex(r['activation_f32le_hex']),dtype='<f4').copy()
            assert x.shape==(288,) and np.isfinite(x).all() and r['position']==i
            y=np.zeros(32000,np.float32)
            gemv(101,111,32000,288,1.0,matrix.ctypes.data,288,x.ctypes.data,1,0.0,y.ctypes.data,1)
            assert np.isfinite(y).all()
            exact=hashlib.sha256(y.astype('<f4',copy=False).tobytes()).hexdigest()==r['blas_logits_sha256']
            r['independent_full_blas_logits_exact']=exact
            assert exact,('independent BLAS raw logits mismatch',prompt,i)
            max_error=max(max_error,r['max_abs_logit_error']);not_bit_exact+=r['blas_logits_sha256']!=r['scalar_logits_sha256'];total_rows+=1
        assert a.returncode==0 and receipt['quality_gate'] and all(r['quality_gate'] and r['same_greedy'] and r['max_abs_logit_error']<=EPS for r in trace),('frozen scalar comparison gate failed',prompt)
        assert ids==baseline,('actual BLAS generated ids differ',prompt,ids,baseline)
        # Actual ordinary opt-in (no parallel native comparison) retains
        # exact audited token IDs and explicitly reports no native output.
        r=call(*args(prompt,'ids'));assert r.returncode==0 and list(map(int,r.stdout.split()))==ids,(r.returncode,r.stderr)
        log=[json.loads(x.split('ALTRA tiny-blas-output ',1)[1]) for x in r.stderr.decode().splitlines() if x.startswith('ALTRA tiny-blas-output ')]
        assert len(log)==1 and log[0]['actual_blas_calls']==len(trace) and not log[0]['native_output_projection_executed'] and not log[0]['fallback']
        row['actual_plain_blas_ids']=ids;row['actual_plain_receipt']=log[0]
    assert expected_total is not None
    good=call(*args(PROMPTS[1],'ids',expected_total));assert good.returncode==0 and list(map(int,good.stdout.split()))==ordinary(PROMPTS[1])
    denies=[args(PROMPTS[1],'ids',expected_total-1),args(PROMPTS[1],'ids',msha='0'*64),args(PROMPTS[1],'ids',bsha='0'*64),
            args(PROMPTS[1],'unknown'),args([32000],'ids'),args(PROMPTS[1],'ids',steps=9)]
    for a in denies:
        r=call(*a);assert r.returncode==2 and not r.stdout and b'ALTRA tiny-blas-output ' not in r.stderr
    # A non-existent path in this disposable child's loader environment
    # cannot introduce another library and must cause explicit refusal.
    r=call(*args(PROMPTS[1],'ids'),extra_env={'LD_LIBRARY_PATH':'/altra-nonexistent-loader-test'})
    assert r.returncode==2 and not r.stdout and b'ambient-library-overrides' in r.stderr
    assert digest(BLAS)==BSHA and digest(model)==SHA
    result.update(actual_projection_calls_in_audit=total_rows,independent_full_vocab_raw_logits_exact_rows=total_rows,
                  max_actual_abs_scalar_blas_logit_error=max_error,nonbitexact_scalar_logit_rows=not_bit_exact,
                  exact_budget_replay=True,one_byte_under_refusal=True,refusals=len(denies)+1,source_artifacts_unchanged=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','model','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();b=a.binary.resolve(strict=True);m=a.model.resolve(strict=True)
    r={'schema':1,'binary_sha256':digest(b),'model_sha256':digest(m),'system_library_sha256':BSHA,'declared_abs_logit_tolerance':EPS,'actual_cases':[],'failures':[],'speed_claimed':False,'physical_gpu_claimed':False}
    try:verify(b,m,r);r['qualified']=True
    except Exception as e:r['failures'].append(repr(e));r['qualified']=False
    finally:a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
    raise SystemExit(0 if r['qualified'] else 2)
