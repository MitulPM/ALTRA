#!/usr/bin/env python3
"""Strictly bind existing installed/floor/ISA witnesses to one native lane."""
import argparse, hashlib, json, os, platform, subprocess, sys
from pathlib import Path
from verify_installed_platform_smoke import sha, SHA, IDS
TARGETS={'linux-x64':('Linux','x86_64','amd64'),'linux-arm64':('Linux','aarch64','arm64'),
         'macos-arm64':('Darwin','arm64',None),'windows-x64':('Windows','AMD64',None)}
def require(cond,msg):
    if not cond:raise ValueError(msg)
def read(p):
    require(p is not None and p.is_file(),'missing observed receipt')
    return json.loads(p.read_text())
def smoke_gate(r,binary,target):
    system,machine,_=TARGETS[target]
    require(r['system']==system and r['arch'].lower()==machine.lower(),'wrong OS or architecture')
    require(r['binary_sha256']==binary and r['model_sha256']==SHA,'wrong installed identity')
    for k in ('passed','core_passed','manual_private_install','unicode_binary_model_path_verified',
              'unicode_binary_model_sparse_path_verified','read_only_model_and_sparse','read_only_model',
              'large_sparse_range_qualified','native_cpu_reference_generation','wrong_digest_refused',
              'source_and_private_cache_unchanged'):
        require(r.get(k) is True,'missing installed gate: '+k)
    require(r['actual_native_output_ids']==IDS and r['large_sparse_file_logical_bytes']>2**32,'incorrect native IDs or offset')
    require(0<r['large_sparse_file_allocated_bytes']<2**20 and len(r['actual_range_probes'])==3 and r['range_boundary_refusals']==4,'sparse proof incomplete')
    n=(1<<32)+8;header=r['large_sparse_file_logical_bytes']-n
    require(r['large_sparse_tensor_bytes']==n and 32<=header<=256,'bad sparse geometry')
    expected=[((1<<32)-8,b"\0"*4),((1<<32)-4,b"highBOUNDARY"),(1<<32,b"BOUNDARY")]
    for actual,(at,data) in zip(r['actual_range_probes'],expected):
        require(actual=={'schema':1,'tensor':'large-f32','tensor_bytes':n,'tensor_relative_offset':at,'absolute_file_offset':header+at,
                        'bytes_read':len(data),'sha256':hashlib.sha256(data).hexdigest(),'full_tensor_verified':False,'generation_admitted':False},'sparse byte witness mismatch')
    require(r['gpu_execution_tested'] is False and r['physical_gpu_driver_absence_qualified'] is False and
            r['unsupported_physical_isa_execution_refusal_qualified'] is False,'overclaimed hardware evidence')
    return {'installed_receipt_verified':True,'installed_native_ids':r['actual_native_output_ids'],
            'sparse_logical_bytes':r['large_sparse_file_logical_bytes'],'sparse_allocated_bytes':r['large_sparse_file_allocated_bytes'],
            'range_boundary_refusals':r['range_boundary_refusals']}
def floor_gate(r,binary,target):
    require(r.get('qualified') is True and r['binary_sha256']==binary and r['model_sha256']==SHA,'floor identity or success mismatch')
    require(r['arch']==TARGETS[target][2] and r['actual_exact_ids']==IDS and r.get('driverless_explicit_gpu_refusal') is True,'driverless native results absent')
    require(r['actual_bookworm_libc']=='2.36' and r['actual_bullseye_libc']=='2.31' and r['actual_old_loader_exit']!=0,'floor positive/negative incomplete')
    require(r['physical_gpu_qualified'] is False and r['physical_cpu_floor_qualified'] is False and r['kernel_floor_qualified'] is False,'overclaimed physical floor')
    if target=='linux-x64':
        m=r['process_isa']['glibc_active_avx_mask_refusal']
        require(m['admitted'] is False and 'avx' in m['missing_features'],'missing active ISA refusal')
    return {'driverless_cpu_userspace_verified':True,'explicit_gpu_refusal_verified':True,'positive_libc':'2.36','negative_libc':'2.31'}
def isa_gate(r,binary):
    require(r.get('all_qualified') is True and r['binary_sha256']==binary and r['model_sha256']==SHA and r['failures']==[],'ISA identity or verdict mismatch')
    require(r['declared_build_profile']=='generic' and r['physical_hardware_qualified'] is False and r['optimized_direct_startup_guard'] is False,'overclaimed ISA scope')
    require(len(r['actual_runs'])==4 and len({x['cpu_model'] for x in r['actual_runs']})==4,'missing emulated CPU model')
    for row in r['actual_runs']:
        require(row['independent_exit']==0 and row['actual_guards'][row['expected_profile']]['receipt']['admitted'] is True,'missing independent CPU evidence')
        require(all(row['generation'][verb]['exit']==0 and row['generation'][verb]['token_ids']==IDS for verb in ('run-ids','run-ids-fast')),'wrong emulated output')
        require(row['optimized_launched'] is False,'unexpected optimized binary launch')
    require(any(g['exit']==2 and g['receipt']['admitted'] is False and g['receipt']['missing_features'] for row in r['actual_runs'] for g in row['actual_guards'].values()),'no actual unsupported ISA refusal')
    return {'controlled_qemu_old_cpu_models':len(r['actual_runs']),'controlled_unsupported_isa_refused':True,'physical_cpu_floor_verified':False}
def main(a):
    source=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    require(source==os.environ.get('GITHUB_SHA'),'checkout is not exact run revision')
    machine,arch,_=TARGETS[a.target];require(platform.system()==machine and platform.machine().lower()==arch.lower(),'wrong host')
    h=sha(a.binary);require(sha(a.model)==SHA,'wrong official model')
    r=read(a.smoke);out={'schema':1,'target':a.target,'source_revision':source,'binary_sha256':h,'model_sha256':SHA,
                        'physical_gpu_driver_absence_verified':False,'physical_gpu_execution_verified':False,'physical_old_cpu_verified':False}
    if a.target=='macos-arm64':
        require(r['qualified'] is True and r['binary_sha256']==h and r['model_sha256']==SHA and r['disposable_image_detached'] is True and r['disposable_directory_removed'] is True and r['system_configuration_changed'] is False,'macOS sparse cleanup/identity held')
        if r['host_filesystem_qualified']:
            r=r['host_volume'];out['sparse_filesystem_scope']='actual native host volume'
        else:
            require(r['mounted_apfs_image_qualified'] is True and r['actual_filesystem']=='apfs','missing actual APFS')
            r=r['mounted_apfs'];out['sparse_filesystem_scope']='owned disposable mounted APFS'
    out.update(smoke_gate(r,h,a.target))
    if a.target.startswith('linux-'):
        out.update(floor_gate(read(a.floor),h,a.target))
    else:
        out.update(driverless_cpu_userspace_verified=False,explicit_gpu_refusal_verified=False,driver_state='unknown; native CPU execution only')
    if a.target=='linux-x64':out.update(isa_gate(read(a.isa),h))
    require(sha(a.binary)==h and sha(a.model)==SHA,'source identity changed')
    out['qualified']=True
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--target',required=True,choices=TARGETS)
    for name in ('binary','model','smoke','output'):p.add_argument('--'+name,type=Path,required=True)
    for name in ('floor','isa'):p.add_argument('--'+name,type=Path)
    a=p.parse_args();out={'schema':1,'target':a.target,'qualified':False}
    try:
        out=main(a)
    except Exception as e:
        # Fixed diagnostic only; no raw paths, environment or credentials.
        out['failure_type']=type(e).__name__;raise
    finally:
        with a.output.open('x') as f:f.write(json.dumps(out,sort_keys=True,indent=2)+'\n')
        print(json.dumps(out,sort_keys=True))
