#!/usr/bin/env python3
"""Actual native same-process mapping fault/lease lifetime with external Linux kernel limits."""
import argparse,hashlib,json,os,platform,re,resource,selectors,shutil,signal,subprocess,sys,tempfile,time
from pathlib import Path
from verify_cancel import live_cancel,completed,MODEL_SHA,EXPECTED

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def snapshot(pid,identity):
    proc=Path(f'/proc/{pid}');dev,ino=identity
    entries=list((proc/'fd').iterdir());fds=0
    for f in entries:
        try:st=f.stat();fds+=int((st.st_dev,st.st_ino)==identity)
        except (FileNotFoundError,PermissionError):continue
    maps=0;mapped_bytes=0
    for line in (proc/'maps').read_text().splitlines():
        columns=line.split(maxsplit=5)
        if len(columns)<5:continue
        major,minor=(int(x,16) for x in columns[3].split(':'))
        if int(columns[4])==ino and os.makedev(major,minor)==dev:
            a,b=(int(x,16) for x in columns[0].split('-'));maps+=1;mapped_bytes+=b-a
    status=(proc/'status').read_text();vm=int(re.search(r'^VmSize:\s+(\d+) kB$',status,re.M)[1])*1024
    return {'total_open_fds':len(entries),'actual_model_open_fds':fds,'actual_model_mapping_regions':maps,'actual_model_mapping_virtual_bytes':mapped_bytes,'virtual_size_bytes':vm}

def verify(binary,model,result,*,mapping_only=False):
    assert platform.system()=='Linux' and platform.machine()=='x86_64' and sha(model)==MODEL_SHA
    original_model=sha(model);original_binary=sha(binary);size=model.stat().st_size
    assert 16<<20<size<64<<20
    with tempfile.TemporaryDirectory(prefix='altra-session-map-fault-') as td:
        root=Path(td);root.chmod(0o700);src=root/'disposable.gguf';shutil.copyfile(model,src);src.chmod(0o400)
        st=src.stat();identity=(st.st_dev,st.st_ino);env={'HOME':str(root),'PATH':'/usr/bin:/bin','LC_ALL':'C','XDG_CACHE_HOME':str(root/'cache')}
        p=subprocess.Popen([str(binary),'host-session-map-fault',str(src),MODEL_SHA],cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
        sel=selectors.DefaultSelector();sel.register(p.stderr,selectors.EVENT_READ);pending=bytearray();old_limit=None
        def phase(name):
            end=time.monotonic()+15
            while time.monotonic()<end:
                if b'\n' in pending:
                    raw,_,rest=pending.partition(b'\n');pending[:]=rest
                    if b'ALTRA map-fault stage=' in raw:
                        result['observed_phase_markers'].append(raw.decode());assert f'stage={name}'.encode() in raw,(name,raw);return raw
                    continue
                if not sel.select(.05):
                    if p.poll() is not None:break
                    continue
                raw=os.read(p.stderr.fileno(),4096)
                if not raw:break
                pending.extend(raw);assert len(pending)<65536
            raise AssertionError(('missing native phase',name,p.poll(),bytes(pending)[-1000:]))
        def ack(b):assert p.stdin.write(b)==1;p.stdin.flush()
        try:
            phase('baseline');base=snapshot(p.pid,identity);result['before_attempt']=base;assert base['actual_model_open_fds']==base['actual_model_mapping_regions']==0
            ack(b'P');r=phase('reserved');assert f'bytes={size} ready=0'.encode() in r
            reserved=snapshot(p.pid,identity);result['reserved_before_kernel_fault']=reserved;assert reserved['actual_model_open_fds']==1 and reserved['actual_model_mapping_regions']==0
            old_limit=resource.prlimit(p.pid,resource.RLIMIT_AS);soft=reserved['virtual_size_bytes']+(4<<20)
            assert old_limit[0]==resource.RLIM_INFINITY or old_limit[0]>soft
            resource.prlimit(p.pid,resource.RLIMIT_AS,(soft,old_limit[1]));assert resource.prlimit(p.pid,resource.RLIMIT_AS)==(soft,old_limit[1])
            result['actual_child_only_address_space_limit']={'original_soft':old_limit[0],'original_hard':old_limit[1],'limited_soft':soft,'current_virtual_bytes':reserved['virtual_size_bytes'],'headroom_bytes':soft-reserved['virtual_size_bytes'],'model_bytes':size}
            ack(b'M');r=phase('map-refused');assert b'errno=12' in r
            denied=snapshot(p.pid,identity);result['after_kernel_enomem']=denied;assert denied['actual_model_open_fds']==denied['actual_model_mapping_regions']==0 and denied['total_open_fds']==base['total_open_fds']
            resource.prlimit(p.pid,resource.RLIMIT_AS,old_limit);assert resource.prlimit(p.pid,resource.RLIMIT_AS)==old_limit;old_limit=None;result['child_original_limit_restored']=True
            ack(b'R');phase('recovered');recovered=snapshot(p.pid,identity);result['same_process_recovered']=recovered;assert recovered['actual_model_open_fds']==1 and recovered['actual_model_mapping_regions']>=1 and recovered['actual_model_mapping_virtual_bytes']>=size
            # Atomic replacement of disposable path, never modifying or
            # truncating the live former inode, independent source identity.
            replacement=root/'replacement';replacement.write_bytes(b'disposable replacement');os.replace(replacement,src);assert src.stat().st_ino!=identity[1]
            before_retire=snapshot(p.pid,identity);assert before_retire['actual_model_open_fds']==1 and before_retire['actual_model_mapping_regions']>=1
            ack(b'S');r=phase('retired-active');assert b'readers=1 new_reader_refused=true' in r and f'bytes={size}'.encode() in r
            retained=snapshot(p.pid,identity);result['retired_active_reader']=retained;assert retained['actual_model_open_fds']==1 and retained['actual_model_mapping_regions']>=1 and retained['actual_model_mapping_virtual_bytes']==recovered['actual_model_mapping_virtual_bytes']
            ack(b'U');phase('all-released');final=snapshot(p.pid,identity);result['after_release']=final;assert final['actual_model_open_fds']==final['actual_model_mapping_regions']==0 and final['total_open_fds']==base['total_open_fds']
            ack(b'F');p.stdin.close();p.stdin=None;out,err=p.communicate(timeout=15);result['native_exit']=p.returncode;result['native_final_stderr_sha256']=hashlib.sha256(err).hexdigest();assert p.returncode==0,(err,out)
            receipt=json.loads(out);result['native_receipt']=receipt;assert receipt=={'schema':1,'actual_native_mmap_enomem_after_reservation':True,'same_process_recovery':True,'source_replacement_refused':True,'active_reader_retirement_deferred':True,'new_reader_refused':True,'ledger_zero_after_release':True,'model_sha256':MODEL_SHA,'partial_model_published':False}
            assert src.read_bytes()==b'disposable replacement' and not (root/'cache').exists()
        finally:
            sel.close()
            if old_limit is not None and p.poll() is None:
                try:resource.prlimit(p.pid,resource.RLIMIT_AS,old_limit)
                except OSError:pass
            if p.poll() is None:p.kill();p.wait(timeout=5)
            for pipe in (p.stdin,p.stdout,p.stderr):
                if pipe and not pipe.closed:pipe.close()
    # Actual existing production cancellable generation loading signal and
    # independent ordinary complete recovery. No test-only loading sleeps.
    if not mapping_only:
        interrupted=live_cancel(binary,model,'loading',signal.SIGTERM,['1','9038','2501']);result['interrupted_loading_actual']=interrupted
        assert interrupted['status']=='cooperative_cancel' and interrupted['tokens']==[] and interrupted['exit']==143
    result['loading_cancellation_qualified']=not mapping_only
    recovery=completed(binary,model);result['actual_generation_after_mapping_lifecycle' if mapping_only else 'actual_generation_after_interruption']=recovery;assert recovery['status']=='completed' and recovery['tokens']==EXPECTED
    # Previously qualified sealed-copy hostile source path is independent
    # from uncooperative default mmap writers; prove exact current binary.
    sealed=subprocess.run([sys.executable,Path(__file__).with_name('verify_sealed_mapping.py'),binary,model],capture_output=True,timeout=120)
    result['kernel_sealed_actual_exit']=sealed.returncode;assert sealed.returncode==0,sealed.stderr[-1000:];result['kernel_sealed_actual']=json.loads(sealed.stdout)
    assert result['kernel_sealed_actual']['actual_kernel_seal_mask']==15 and result['kernel_sealed_actual']['hostile_disposable_original_mutation_survived'] and result['kernel_sealed_actual']['original_model_unchanged']
    assert sha(model)==original_model and sha(binary)==original_binary;result.update(original_artifacts_unchanged=True,actual_default_active_hostile_truncation_attempted=False,physical_device_failure_claimed=False)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for k in ('binary','model','output'):a.add_argument('--'+k,type=Path,required=True)
    a.add_argument('--mapping-only',action='store_true',help='qualify mapping lifecycle separately; cancellation remains an independent gate')
    q=a.parse_args();b=q.binary.resolve(strict=True);m=q.model.resolve(strict=True);r={'schema':1,'binary_sha256':sha(b),'model_sha256':sha(m),'observed_phase_markers':[],'failures':[],'scope':'mapping-lifecycle' if q.mapping_only else 'mapping-lifecycle-and-loading-cancellation'}
    try:verify(b,m,r,mapping_only=q.mapping_only);r['qualified']=True
    except Exception as e:
        import traceback
        r['failures'].append(repr(e));r['failure_traceback']=traceback.format_exc();r['qualified']=False
    finally:q.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
    raise SystemExit(0 if r['qualified'] else 2)
