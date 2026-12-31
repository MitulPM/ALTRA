#!/usr/bin/env python3
"""Actual fixed native BLAS backend worker isolation and exact recovery."""
import argparse, hashlib, json, os, signal, subprocess, tempfile, time
from pathlib import Path
MODEL='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
BLAS='2b3fdbf8e9daa85ce62e449b9738cad4c8b50ba220342f51501c9ade19670895'
LIB=Path('/usr/lib/x86_64-linux-gnu/blas/libblas.so.3.12.1')
PROMPTS=[[1],[1,9038,2501],[1,306,1724]]
CAP=1024**3

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def verify(binary,model,result):
    assert sha(model)==MODEL and sha(LIB)==BLAS
    build=sha(binary);env={k:v for k,v in os.environ.items() if k not in ('LD_PRELOAD','LD_LIBRARY_PATH','LD_AUDIT')}
    manifest=lambda name,b=build:f'ALTRA_BACKEND_ADAPTER_V1:tiny-cblas-output\nid={name}\nbuild_sha256={b}\nmodel_sha256={MODEL}\nlibrary_sha256={BLAS}\ninput=raw-u64-ids-v1\noutput=full-vocabulary-audit-v1\n'
    def command(m,ids,ms=30000,steps=8,cap=CAP,pin=None):return [str(binary),'extension-backend-run',str(m),pin or sha(m),str(model),str(cap),str(steps),str(ms),*map(str,ids)]
    def call(argv,extra=None):return subprocess.run(argv,env={**env,**(extra or {})},capture_output=True,timeout=120)
    def good(m,ids,steps=8):
        direct=call([str(binary),'tiny-blas-output',str(model),MODEL,BLAS,str(CAP),str(steps),'audit',*map(str,ids)])
        assert direct.returncode==0,direct.stderr
        a=call(command(m,ids,steps=steps));assert a.returncode==0,(a.stdout,a.stderr)
        q=json.loads(a.stdout);assert q['schema']==q['backend_abi']==1 and q['fixed_worker'] and q['process_isolated'] and not q['parent_loaded_backend'] and not q['fallback'] and not q['persistent_request_state']
        assert q['build_sha256']==build and q['manifest_sha256']==sha(m) and q['worker_stdout_sha256']==digest(direct.stdout) and q['worker']==json.loads(direct.stdout)
        assert q['worker']['quality_gate'] and q['worker']['actual_audit_native_output_comparison'] and q['worker']['actual_blas_calls']>=len(ids)
        result['actual_positive_cases'].append({'manifest_sha256':sha(m),'prompt':ids,'actual_worker':q})
        return q
    def bad(a,expected=None,extra=None):
        r=call(a,extra);assert r.returncode==2 and not r.stdout,(a,r.returncode,r.stdout,r.stderr)
        if expected:assert expected in r.stderr,(a,r.stderr)
        result['refusals']+=1
    with tempfile.TemporaryDirectory(prefix='altra-backend-worker-') as td:
        d=Path(td);m=d/'a.manifest';m.write_text(manifest('netlib'));m.chmod(0o600)
        other=d/'b.manifest';other.write_text(manifest('netlib_second'));other.chmod(0o600)
        first=good(m,PROMPTS[0]);good(m,PROMPTS[1]);good(other,PROMPTS[2]);assert first['backend_id']=='netlib' and result['actual_positive_cases'][-1]['actual_worker']['backend_id']=='netlib_second'
        before={p.name:sha(p) for p in d.iterdir()}
        bad(command(m,[1],pin='0'*64),b'manifest');bad(command(m,[1],steps=9),b'bounded-request');bad(command(m,[32000]),b'token-id');bad(command(m,[1],ms=120001),b'bounded-request')
        bad(command(m,[1],cap=1),b'worker-exit-or-truncation');bad(command(m,[1]),b'ambient-library-overrides',{'LD_LIBRARY_PATH':'/altra-nonexistent-loader-test'})
        malformed=[manifest('bad',b='0'*64),manifest('bad')+'command=/bin/sh\n',manifest('bad').replace('input=raw-u64-ids-v1','input=raw-f32-v2'),manifest('bad').replace(BLAS,'0'*64),manifest('bad').replace(MODEL,'0'*64),manifest('A_bad')]
        for i,x in enumerate(malformed):
            p=d/f'bad{i}';p.write_text(x);p.chmod(0o600);bad(command(p,[1]),b'build-pin' if i==0 else b'manifest');p.unlink()
        link=d/'manifest-link';link.symlink_to(m);bad(command(link,[1]),b'manifest');link.unlink()
        # Actual production backend worker timeout (no test-only sleep). Use
        # full admitted populated prefill, then verify clean refusal/recovery.
        long=[1]+[9038,2501]*55
        def observed_child(parent):
            # Some Linux sandbox procfs mounts omit task/children. Use the
            # kernel's PPid status directly, and inspect argv/exe only on
            # a direct child of our own disposable process.
            for proc in Path('/proc').glob('[0-9]*'):
                try:
                    lines=(proc/'status').read_text().splitlines()
                    if f'PPid:\t{parent.pid}' not in lines:continue
                    args=(proc/'cmdline').read_bytes().split(b'\x00')
                    if b'tiny-blas-output' in args and (proc/'exe').resolve()==binary:return int(proc.name)
                except (FileNotFoundError,ProcessLookupError,PermissionError):continue
            return None
        def fault(mode):
            start=time.monotonic();child=None
            with subprocess.Popen(command(m,long,ms=100 if mode=='timeout' else 30000),stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env) as p:
                try:
                    until=start+10
                    while p.poll() is None and time.monotonic()<until:
                        child=observed_child(p)
                        if child is not None:break
                        time.sleep(.0005)
                    assert child is not None,('real native worker not observed',mode,p.poll())
                    # External test-only fault on the actual observed child of
                    # this exact executable, never an artificial plugin hook.
                    if mode=='kill':os.kill(child,signal.SIGKILL)
                    out,err=p.communicate(timeout=15);elapsed=time.monotonic()-start
                    assert p.returncode==2 and not out and (b'timeout' if mode=='timeout' else b'worker-exit-or-truncation') in err,(mode,p.returncode,out,err)
                    # No abandoned child, including a reparented process.
                    for _ in range(200):
                        if not Path(f'/proc/{child}').exists():break
                        time.sleep(.005)
                    assert not Path(f'/proc/{child}').exists(),('worker remains after failure',mode,child)
                    result[mode]={'actual_native_worker_observed':True,'parent_refused_alive':True,'no_output':True,'child_reaped':True,'elapsed_seconds':elapsed}
                finally:
                    if p.poll() is None:p.kill();p.communicate()
                    # Only the independently observed disposable exact child.
                    if child and Path(f'/proc/{child}/cmdline').exists():
                        try:
                            if b'tiny-blas-output' in Path(f'/proc/{child}/cmdline').read_bytes().split(b'\x00') and Path(f'/proc/{child}/exe').resolve()==binary:os.kill(child,signal.SIGKILL)
                        except (FileNotFoundError,ProcessLookupError):pass
        fault('kill');fault('timeout');after=good(m,PROMPTS[0]);assert after==first
        assert {p.name:sha(p) for p in d.iterdir()}==before and sha(model)==MODEL and sha(LIB)==BLAS and sha(binary)==build
        result.update(recovery_exact=True,source_artifacts_unchanged=True,manifest_directory_unchanged=True,direct_worker_matched_full_vocab_projections=sum(c['actual_worker']['worker']['actual_blas_calls'] for c in result['actual_positive_cases']))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','model','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();b=a.binary.resolve(strict=True);m=a.model.resolve(strict=True)
    r={'schema':1,'binary_sha256':sha(b),'model_sha256':sha(m),'system_library_sha256':BLAS,'actual_positive_cases':[],'refusals':0,'failures':[],'speed_claimed':False,'os_sandbox_claimed':False}
    try:verify(b,m,r);r['qualified']=True
    except Exception as e:r['failures'].append(repr(e));r['qualified']=False
    finally:a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
    raise SystemExit(0 if r['qualified'] else 2)
