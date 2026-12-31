#!/usr/bin/env python3
"""Actual generic Linux x86-64 process guard and optional older QEMU CPUs."""
import argparse,hashlib,json,os,re,shutil,subprocess,tempfile
from pathlib import Path
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
QEMU_PACKAGE_SHA='5bb397f66063efa349f6fd5cb3b68cd96f29edd0994e4ba5115cf0859a716bf0'
EXPECTED=[263,931,29892,727,471,263,2217,7826]
PROFILES={}
PROFILES['baseline']=set('fpu cx8 cmov mmx fxsr sse sse2 syscall lm'.split())
PROFILES['sse4']=PROFILES['baseline']|set('sse3 ssse3 cx16 sse4_1 sse4_2 popcnt'.split())
PROFILES['avx']=PROFILES['sse4']|set('xsave osxsave avx'.split())
PROFILES['avx2']=PROFILES['avx']|{'avx2'}
PROFILES['v3']=PROFILES['avx2']|set('fma f16c bmi1 bmi2 movbe lahf_lm lzcnt'.split())
MODELS={'qemu64':'baseline','Nehalem':'sse4','SandyBridge':'avx','Haswell':'v3'}
AVX_FEATURES={'avx','fma','f16c','avx2'}
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(binary,probe,model,qemu=None,package=None,optimized=None):
    assert sha(model)==SHA
    env={k:v for k,v in os.environ.items() if not (k.startswith('QEMU_') or k.startswith('LD_') or k=='GLIBC_TUNABLES')}
    env['LC_ALL']='C'
    result={'schema':1,'binary_sha256':sha(binary),'declared_build_profile':'generic' if qemu else 'current-test-binary-not-inferred','independent_cpuid_probe_sha256':sha(probe),'model_sha256':SHA,
            'scope':'user-mode-emulated Linux x86-64 not physical CPU' if qemu else 'current Linux x86-64 process only',
            'physical_hardware_qualified':False,'optimized_direct_startup_guard':False,'actual_runs':[],'failures':[]}
    if qemu:
        assert package and sha(package)==QEMU_PACKAGE_SHA
        result.update(qemu_sha256=sha(qemu),qemu_package_sha256=sha(package),
                      qemu_version=subprocess.check_output([str(qemu),'--version'],text=True,env=env).splitlines()[0],
                      optimized_binary_sha256=sha(optimized) if optimized else None)
        assert 'version 8.2.2' in result['qemu_version']
    def fail(model_name,reason):
        result['failures'].append({'cpu_model':model_name,'reason':reason})
    def call(prefix,exe,args=(),extra_env=None,timeout=180):
        try:
            p=subprocess.run([*prefix,str(exe),*map(str,args)],capture_output=True,text=True,timeout=timeout,env={**env,**(extra_env or {})})
            return {'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr[-1500:]}
        except subprocess.TimeoutExpired:
            return {'exit':None,'stdout':'','stderr':'qualification timeout'}
    def payload(r):
        try:return json.loads(r['stdout'])
        except (ValueError,TypeError):return None
    with tempfile.TemporaryDirectory(prefix='altra-isa-installed-') as d:
        d=Path(d);installed=d/'altra';shutil.copyfile(binary,installed);installed.chmod(0o500);assert sha(installed)==sha(binary)
        actual_model=d/'tiny.gguf';shutil.copyfile(model,actual_model);actual_model.chmod(0o400);assert sha(actual_model)==SHA
        for name,expected_profile in (MODELS.items() if qemu else [('local',None)]):
            prefix=[str(qemu),'-cpu',name,'-L','/'] if qemu else []
            independent=call(prefix,probe);cpuid=payload(independent)
            row={'cpu_model':name,'expected_profile':expected_profile,'independent_cpuid':cpuid,'independent_exit':independent['exit'],
                 'independent_stderr':independent['stderr'],'actual_guards':{},'generation':{},'optimized_launched':False}
            result['actual_runs'].append(row)
            if independent['exit']!=0 or not cpuid:
                fail(name,'independent controlled CPUID not available');continue
            present=set(cpuid['present_features']);xcr=cpuid['xcr0'];avx_active=xcr is not None and xcr&6==6
            independently_usable=present if avx_active else present-AVX_FEATURES
            row['independent_avx_xcr0_active']=avx_active
            if qemu:
                # A name is not feature evidence. Require the expected
                # documented model floor and lack of the next feature where
                # appropriate; TCG limitations remain explicit failures.
                if not PROFILES[expected_profile]<=independently_usable:
                    fail(name,'emulator does not expose expected floor: '+','.join(sorted(PROFILES[expected_profile]-independently_usable)))
                next_feature={'baseline':'sse4_1','sse4':'avx','avx':'avx2'}.get(expected_profile)
                if next_feature in present:fail(name,'emulator unexpectedly exposes next feature '+next_feature)
            for policy,required in PROFILES.items():
                check=call(prefix,installed,('process-isa-check',policy));p=payload(check)
                row['actual_guards'][policy]={'exit':check['exit'],'receipt':p,'stderr':check['stderr']}
                if check['exit'] not in (0,2) or not p or not p.get('available'):
                    fail(name,policy+' process guard could not start or read active ISA');continue
                if set(p['present_features'])!=present:
                    fail(name,policy+' glibc process feature presence differs from actual independent CPUID')
                usable=set(p['usable_features'])
                if not usable<=independently_usable:
                    fail(name,policy+' unsafe active feature despite CPUID/XCR0')
                admitted=required<=usable
                if p['admitted']!=admitted or set(p['missing_features'])!=required-usable or check['exit']!=(0 if admitted else 2):
                    fail(name,policy+' inconsistent native admission/refusal')
                if not required<=independently_usable and admitted:
                    fail(name,policy+' unsupported ISA admitted')
                if p['model_mapped'] or p['kernel_procfs_used'] or p['physical_execution_qualified'] or p['optimized_binary_startup_guard']:
                    fail(name,policy+' overclaimed guard')
            if qemu and not (row['actual_guards'].get(expected_profile,{}).get('receipt') or {}).get('admitted',False):
                fail(name,'expected process floor was not admitted')
            for verb in ('run-ids','run-ids-fast'):
                r=call(prefix,installed,(verb,actual_model,8,1,9038,2501))
                try:ids=[int(t) for t in r['stdout'].split()]
                except ValueError:ids=None
                row['generation'][verb]={'exit':r['exit'],'token_ids':ids,'stderr':r['stderr']}
                if r['exit']!=0 or ids!=EXPECTED:fail(name,verb+' generic installed exact inference failed (including possible illegal instruction)')
            if optimized and row['actual_guards'].get('v3',{}).get('exit')==0 and PROFILES['v3']<=independently_usable:
                row['optimized_launched']=True
                r=call(prefix,optimized,('run-ids',actual_model,8,1,9038,2501))
                try:ids=[int(t) for t in r['stdout'].split()]
                except ValueError:ids=None
                row['optimized_generation']={'exit':r['exit'],'token_ids':ids,'stderr':r['stderr']}
                if r['exit']!=0 or ids!=EXPECTED:fail(name,'guard-admitted optimized build failed')
            else:row['optimized_refusal_scope']='external caller omitted launch; not an optimized executable startup claim'
        if not qemu:
            # Safe local active-feature masking belongs to glibc only; raw
            # CPUID remains the same and the process guard must refuse AVX.
            r=call([],installed,('process-isa-check','avx'),{'GLIBC_TUNABLES':'glibc.cpu.hwcaps=-AVX,-AVX2,-FMA,-F16C'})
            p=payload(r);result['actual_glibc_masked_avx']={'exit':r['exit'],'receipt':p}
            if r['exit']!=2 or not p or p.get('admitted') or 'avx' not in (p.get('missing_features') or []):
                fail('local','explicit process-only active AVX masking not refused')
        assert sha(installed)==sha(binary) and sha(actual_model)==SHA and sha(model)==SHA
    result['all_qualified']=not result['failures']
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','probe','model','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('qemu','package','optimized'):p.add_argument('--'+k,type=Path)
    a=p.parse_args()
    def path(x):return x.resolve(strict=True) if x is not None else None
    r=verify(path(a.binary),path(a.probe),path(a.model),path(a.qemu),path(a.package),path(a.optimized))
    a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
    raise SystemExit(0 if r['all_qualified'] else 2)
