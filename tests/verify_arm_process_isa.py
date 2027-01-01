#!/usr/bin/env python3
"""Compare the native ARM process guard to Linux UAPI header facts."""
import argparse,hashlib,json,platform,subprocess
from pathlib import Path
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
IDS=[263,931,29892,727,471,263,2217,7826]
PROFILES=('neon','dotprod','i8mm','sve','sve2','bf16')
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(a):
    b=digest(a.binary)
    def call(*args):
        return subprocess.run([a.binary,*map(str,args)],capture_output=True,timeout=30)
    if a.wrong_target:
        assert not(platform.system()=='Linux' and platform.machine()=='aarch64')
        for name in PROFILES:
            r=call('arm-process-isa-check',name)
            assert r.returncode==2 and not r.stderr
            x=json.loads(r.stdout);assert not x['available'] and not x['admitted'] and x['features'] is None and not x['model_mapped']
        return {'binary_sha256':b,'wrong_target_refusals':len(PROFILES),'qualified_arm64':False}
    assert platform.system()=='Linux' and platform.machine()=='aarch64'
    assert a.probe and a.model and digest(a.model)==SHA
    o=json.loads(subprocess.check_output([a.probe],timeout=10))
    feat=o['features'];assert feat['fp'] and feat['neon']
    rows=[]
    for name in PROFILES:
        r=call('arm-process-isa-check',name);x=json.loads(r.stdout)
        expected=feat[name] and (name!='sve2' or feat['sve'])
        assert r.returncode==(0 if expected else 2) and not r.stderr
        assert x['available'] and x['admitted']==expected and x['features']==feat and x['hwcap']==o['hwcap'] and x['hwcap2']==o['hwcap2']
        assert not x['model_mapped'] and not x['optional_kernel_execution_qualified'] and not x['sve_vector_length_qualified']
        rows.append({'name':name,'expected':expected,'exit':r.returncode})
    bad=call('arm-process-isa-check','unsupported')
    assert bad.returncode==2 and not bad.stdout
    outputs={}
    for verb in ('run-ids','run-ids-fast'):
        r=call(verb,a.model,8,1,9038,2501);assert r.returncode==0
        ids=list(map(int,r.stdout.splitlines()));assert ids==IDS
        outputs[verb]=ids
    assert digest(a.model)==SHA and digest(a.binary)==b
    return {'schema':1,'binary_sha256':b,'independent_probe_sha256':digest(a.probe),'model_sha256':SHA,'kernel_uapi':o,'actual_profile_decisions':rows,'actual_native_generation':outputs,'unknown_profile_refused':True,'no_optional_kernel_execution_claim':True,'qualified_arm64_process_observation':True}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--probe',type=Path);p.add_argument('--model',type=Path);p.add_argument('--output',type=Path);p.add_argument('--wrong-target',action='store_true');a=p.parse_args();r=run(a);s=json.dumps(r,sort_keys=True,indent=2)+'\n'
    if a.output:a.output.write_text(s)
    print(s,end='')
