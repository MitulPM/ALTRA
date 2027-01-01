#!/usr/bin/env python3
"""Reconcile real pinned container outputs with the exact generic ELF."""
import argparse,hashlib,importlib.util,json,platform,re,subprocess
from pathlib import Path
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load_contract():
    p=Path(__file__).resolve().parents[1]/'scripts/package-deb.py'
    s=importlib.util.spec_from_file_location('deb_packager',p)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m.elf_contract
def verify(a):
    expected_machine={'amd64':('x86_64','Advanced Micro Devices X86-64','/lib64/ld-linux-x86-64.so.2'),'arm64':('aarch64','AArch64','/lib/ld-linux-aarch64.so.1')}
    machine,elf,interp=expected_machine[a.arch]; assert platform.machine()==machine
    contract=load_contract()(a.binary,elf,interp)
    # RELR is architecture/linker-specific; numeric ABI and RELR binding were
    # strictly validated by elf_contract. Never infer an older tested userspace.
    if a.arch=='amd64':
        assert contract['required_libc6_minimum']=='2.36' and contract['relr']
    else:
        assert contract['required_libc6_minimum']==('2.36' if contract['relr'] else '2.34')
    numeric=[tuple(map(int,n[6:].split('.'))) for n in contract['libc_version_needs'] if re.fullmatch(r'GLIBC_\d+(?:\.\d+)+',n)]
    assert numeric and max(numeric)==(2,34),numeric
    assert (a.positive/'libc.txt').read_text().strip()=='glibc 2.36'
    assert (a.negative/'libc.txt').read_text().strip()=='glibc 2.31'
    h=sha(a.binary);model_sha=sha(a.model);assert model_sha=='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
    host_kernel=platform.release()
    for d in (a.positive,a.negative):
        assert (d/'isolation.txt').read_text().strip()=='container checks passed'
        assert (d/'machine.txt').read_text().strip()==machine and (d/'kernel.txt').read_text().strip()==host_kernel
        assert (d/'hashes.txt').read_text().splitlines()==[h+'  /inputs/altra',model_sha+'  /inputs/tiny.gguf']
    doctor=json.loads((a.positive/'doctor.json').read_text());assert doctor['build']['sha256']==h and not doctor['model']['loaded']
    ids=list(map(int,(a.positive/'ids.txt').read_text().split()));assert ids==[263,931,29892,727,471,263,2217,7826]
    assert int((a.positive/'gpu.exit').read_text())==2 and not (a.positive/'gpu.out').stat().st_size
    stderr=(a.negative/'loader.err').read_text();missing=re.findall(r"version [`'](GLIBC_(?:[0-9.]+|ABI_DT_RELR))' not found",stderr)
    assert missing and set(missing)<=set(contract['libc_version_needs']),stderr
    assert int((a.negative/'loader.exit').read_text())!=0 and not (a.negative/'loader.out').stat().st_size
    isa=None
    if a.arch=='amd64':
        b=json.loads((a.positive/'isa-baseline.json').read_text());m=json.loads((a.positive/'isa-masked.json').read_text())
        assert b.get('admitted') and not m.get('admitted') and 'avx' in m.get('missing_features',[]) and int((a.positive/'isa-masked.exit').read_text())==2
        isa={'baseline':b,'glibc_active_avx_mask_refusal':m}
    return {'qualified':True,'arch':a.arch,'binary_sha256':h,'model_sha256':model_sha,'elf_contract':contract,'numeric_glibc_floor':'2.34','declared_elf_minimum':contract['required_libc6_minimum'],'glibc_floor_reason':'DT_RELR/GLIBC_ABI_DT_RELR=2.36' if contract['relr'] else 'numeric GLIBC_2.34; no ELF RELR binding','minimum_tested_positive_userspace':'2.36','actual_bookworm_libc':'2.36','actual_bullseye_libc':'2.31','actual_exact_ids':ids,'driverless_explicit_gpu_refusal':True,'actual_missing_glibc_versions':sorted(set(missing)),'actual_old_loader_exit':int((a.negative/'loader.exit').read_text()),'same_observed_runner_kernel':host_kernel,'kernel_floor_qualified':False,'physical_gpu_qualified':False,'physical_cpu_floor_qualified':False,'process_isa':isa}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('binary','model','positive','negative','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=['amd64','arm64'],required=True);a=p.parse_args()
    out={'qualified':False,'kind':'exact-disposable-debian-userspace-floor'}
    try:out.update(verify(a))
    except BaseException as e:out.update(error_type=type(e).__name__,error=str(e)[:1200]);raise
    finally:
        with a.output.open('x') as f:json.dump(out,f,sort_keys=True,indent=2);f.write('\n')
        print(json.dumps(out,sort_keys=True))
