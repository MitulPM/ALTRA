#!/usr/bin/env python3
"""Native x86 process capability gate versus public glibc feature macros."""
import argparse,hashlib,json,os,platform,subprocess
from pathlib import Path
PROFILES={
'avx512':{'avx','avx2','avx512f','avx512dq','avx512bw','avx512vl'},
'avx512-vnni':{'avx','avx2','avx512f','avx512dq','avx512bw','avx512vl','avx512_vnni'},
'avx-vnni':{'avx','avx2','avx_vnni'},
'amx':{'amx_bf16','amx_tile','amx_int8'}}
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(b,probe):
    assert platform.system()=='Linux' and platform.machine()=='x86_64'
    base={k:v for k,v in os.environ.items() if k!='GLIBC_TUNABLES' and not k.startswith('LD_')}
    rows=[]
    for name,env in [('ordinary',base),('masked-avx512',{**base,'GLIBC_TUNABLES':'glibc.cpu.hwcaps=-AVX512F,-AVX512DQ,-AVX512BW,-AVX512VL,-AVX512_VNNI'})]:
        oracle=json.loads(subprocess.check_output([probe],env=env,timeout=10))
        present={k for k,v in oracle.items() if v['present']}
        active={k for k,v in oracle.items() if v['active']}
        if name=='masked-avx512':assert 'avx512f' not in active
        profiles=[]
        for k,wanted in PROFILES.items():
            r=subprocess.run([b,'x86-extended-isa-check',k],env=env,capture_output=True,timeout=10)
            x=json.loads(r.stdout);missing=wanted-(present&active);expected=not missing and k!='amx'
            assert x['available'] and x['admitted']==expected and r.returncode==(0 if expected else 2)
            assert set(x['present_features'])==present and set(x['glibc_active_features'])==active and set(x['missing_features'])==missing
            assert not x['amx_thread_permission_qualified'] and not x['optional_kernel_execution_qualified'] and not x['model_mapped']
            profiles.append({'profile':k,'decision':x['admitted'],'missing':sorted(missing),'exit':r.returncode})
        rows.append({'scope':name,'independent_oracle':oracle,'profiles':profiles})
    r=subprocess.run([b,'x86-extended-isa-check','unknown'],capture_output=True,timeout=10)
    assert r.returncode==2 and not r.stdout
    return {'schema':1,'binary_sha256':sha(b),'independent_probe_sha256':sha(probe),'cases':rows,'unknown_refusal':True,'amx_permission_qualified':False,'no_optional_instruction_execution_claim':True,'qualified_process_observation':True}
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','probe','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();s=json.dumps(verify(a.binary,a.probe),sort_keys=True,indent=2)+'\n';a.output.write_text(s);print(s,end='')
