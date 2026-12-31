#!/usr/bin/env python3
"""Hosted macOS-only sparse offset qualification, no system configuration changes."""
import argparse,hashlib,json,os,platform,plistlib,re,shutil,stat,subprocess,sys,tempfile
from pathlib import Path
from verify_installed_platform_smoke import sha

MAX_BACKING=128<<20
MIN_FREE=7<<30
DEV=re.compile(r'/dev/disk\d+\Z')
VOL='ALTRA-EPHEMERAL-OFFSET'
def receipt_file(p):return json.loads(p.read_text())
def bounded_call(argv,timeout=60):return subprocess.run([str(x) for x in argv],stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
def call_receipt(r):return {'exit':r.returncode,'stdout_sha256':hashlib.sha256(r.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(r.stderr).hexdigest()}
def backing(p):
    s=p.lstat();assert stat.S_ISREG(s.st_mode) and not p.is_symlink()
    return {'file_bytes':s.st_size,'allocated_bytes':s.st_blocks*512}
def bounded_backing(p):
    b=backing(p);assert b['file_bytes']<=MAX_BACKING and b['allocated_bytes']<=MAX_BACKING,b
    return b

def verify(a):
    assert platform.system()=='Darwin' and platform.machine()=='arm64' and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_OS')=='macOS'
    runner=Path(os.environ['RUNNER_TEMP']).resolve(strict=True);assert runner.is_dir()
    binary=a.binary.resolve(strict=True);model=a.tiny.resolve(strict=True);assert binary.is_relative_to(runner) and model.is_relative_to(runner)
    assert binary.is_file() and model.is_file() and not a.binary.is_symlink() and not a.tiny.is_symlink()
    result={'schema':1,'kind':'actual-hosted-macos-sparse-apfs-offset','system':'Darwin','arch':'arm64','binary_sha256':sha(binary),'model_sha256':sha(model),'qualified':False,'host_filesystem_qualified':False,'mounted_apfs_image_qualified':False,'physical_gpu_driver_absence_qualified':False,'unsupported_physical_isa_execution_refusal_qualified':False,'large_physical_allocation_allowed':False,'system_configuration_changed':False}
    # Own entire disposable directory. Never recursively remove a mounted
    # volume; detach only exact image identity then prove absence first.
    root=Path(tempfile.mkdtemp(prefix='altra-apfs-offset-',dir=runner));mount=root/'mount';image=root/'offset.sparseimage';devices_expected=None;attempted_attach=False
    def run_existing(name,scratch):
        out=root/f'{name}.json'
        p=bounded_call([sys.executable,Path(__file__).with_name('verify_installed_platform_smoke.py'),'--binary',binary,'--tiny',model,'--output',out,'--scratch-root',scratch],180)
        result[name+'_command']=call_receipt(p)
        if p.returncode or not out.is_file():return None
        r=receipt_file(out);assert r['binary_sha256']==result['binary_sha256'] and r['model_sha256']==result['model_sha256'] and r['system']=='Darwin' and r['arch']=='arm64'
        return r
    def tracked_devices():
        # hdiutil info plist is only used to identify the exact disposable
        # image we own, not to enumerate or detach any unrelated disk.
        p=bounded_call(['/usr/bin/hdiutil','info','-plist']);assert p.returncode==0
        found=[]
        for row in plistlib.loads(p.stdout).get('images',[]):
            path=row.get('image-path')
            if not isinstance(path,str) or Path(path).resolve()!=image.resolve():continue
            for entity in row.get('system-entities',[]):
                dev=entity.get('dev-entry')
                if isinstance(dev,str) and DEV.fullmatch(dev):found.append(dev)
        assert len(set(found))<=8
        return sorted(set(found))
    try:
        host=run_existing('host_volume',root);result['host_volume']=host
        if host is None or not host.get('core_passed'):result['status']='host_core_failed';return result
        if host.get('large_sparse_range_qualified'):
            result.update(qualified=True,host_filesystem_qualified=True,status='host_volume_qualified');return result
        if shutil.disk_usage(runner).free<MIN_FREE:result['status']='blocked_disposable_image_free_space';return result
        mount.mkdir(mode=0o700)
        # Apple-documented sparse APFS disk image (6 GiB logical only). The
        # backing file is bounded before attach, after mount, and after the
        # native sparse probe; no raw image or full-volume allocation path.
        p=bounded_call(['/usr/bin/hdiutil','create','-type','SPARSE','-fs','APFS','-size','6g','-volname',VOL,image],120)
        result['create']=call_receipt(p)
        if p.returncode or not image.is_file():result['status']='blocked_sparse_image_create';return result
        result['backing_after_create']=bounded_backing(image)
        attempted_attach=True
        p=bounded_call(['/usr/bin/hdiutil','attach','-plist','-nobrowse','-noautoopen','-mountpoint',mount,image],90)
        result['attach']=call_receipt(p)
        if p.returncode:result['status']='blocked_sparse_image_attach';return result
        rows=plistlib.loads(p.stdout).get('system-entities',[])
        mounted=[x for x in rows if x.get('mount-point')==str(mount)]
        disks=[x['dev-entry'] for x in rows if isinstance(x.get('dev-entry'),str) and DEV.fullmatch(x['dev-entry'])]
        assert len(mounted)==1 and 1<=len(disks)<=8 and mount.is_mount() and not mount.is_symlink()
        devices_expected=sorted(set(disks));assert tracked_devices()==devices_expected
        info=bounded_call(['/usr/sbin/diskutil','info','-plist',mount]);result['diskutil']=call_receipt(info);assert info.returncode==0
        d=plistlib.loads(info.stdout);fstype=d.get('FilesystemType',d.get('TypeBundle'))
        assert isinstance(fstype,str) and fstype.lower()=='apfs' and d.get('MountPoint')==str(mount)
        result['actual_filesystem']='apfs';result['backing_after_attach']=bounded_backing(image)
        # The installed test verifies a closed 16 MiB sparse probe on this
        # exact mounted volume before extending to the 4 GiB boundary.
        actual=run_existing('mounted_apfs',mount);result['mounted_apfs']=actual
        result['backing_after_native_probe']=bounded_backing(image)
        if actual is None or not actual.get('core_passed') or not actual.get('large_sparse_range_qualified'):
            result['status']='held_mounted_apfs_native_probe';return result
        assert actual['large_sparse_file_logical_bytes']>(1<<32) and 0<actual['large_sparse_file_allocated_bytes']<(1<<20) and len(actual['actual_range_probes'])==3 and actual['range_boundary_refusals']==4
        assert actual['read_only_model_and_sparse'] and actual['unicode_binary_model_sparse_path_verified'] and actual['native_cpu_reference_generation'] and not actual['gpu_execution_tested']
        result.update(qualified=True,mounted_apfs_image_qualified=True,status='mounted_apfs_image_qualified');return result
    except Exception as e:
        result.update(qualified=False,status='held_disposable_apfs_witness',failure_type=type(e).__name__,failure_sha256=hashlib.sha256(str(e).encode()).hexdigest());return result
    finally:
        detached=True
        if attempted_attach:
            try:
                devices=tracked_devices()
                if devices_expected is not None:assert set(devices)<=set(devices_expected)
                # Detach the exact mounted volume first; if partial attach
                # left devices but no mount, detach only exact image-owned
                # devices still present in hdiutil's fresh verified listing.
                actions=[]
                if devices and mount.is_mount():
                    q=bounded_call(['/usr/bin/hdiutil','detach',mount],60);actions.append(call_receipt(q))
                for dev in devices:
                    if dev not in tracked_devices():continue
                    q=bounded_call(['/usr/bin/hdiutil','detach',dev],60);actions.append(call_receipt(q))
                result['detach_actions']=actions
                detached=not tracked_devices() and not mount.is_mount()
            except Exception:detached=False
        result['disposable_image_detached']=detached
        if detached:
            try:shutil.rmtree(root);result['disposable_directory_removed']=not root.exists()
            except Exception:result['disposable_directory_removed']=False
        else:result['disposable_directory_removed']=False
        if not detached or not result['disposable_directory_removed']:
            result.update(qualified=False,host_filesystem_qualified=False,mounted_apfs_image_qualified=False,status='held_cleanup_not_verified')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('binary','tiny','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();r=verify(a)
    with a.output.open('x') as f:json.dump(r,f,indent=2,sort_keys=True);f.write('\n')
    print(json.dumps(r,sort_keys=True));raise SystemExit(0 if r['qualified'] else 2)
