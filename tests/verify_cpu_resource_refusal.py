#!/usr/bin/env python3
"""Actual Linux kernel RLIMIT_AS refusal and clean ordinary restart, no OOM kill."""
import argparse, errno, hashlib, json, mmap, os, resource, secrets, subprocess, sys, tempfile
from pathlib import Path
TINY='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
DENSE='1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9'
QWEN='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    assert sys.platform.startswith('linux');p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('tiny',type=Path);p.add_argument('--dense',type=Path);p.add_argument('--qwen',type=Path);a=p.parse_args();b=a.binary.resolve();m=a.tiny.resolve();assert sha(m)==TINY
    with tempfile.TemporaryDirectory(prefix='altra-resource-refusal-') as d:
        d=Path(d);d.chmod(0o700);env={**os.environ,'HOME':str(d),'XDG_CONFIG_HOME':str(d),'XDG_CACHE_HOME':str(d),'XDG_DATA_HOME':str(d),'XDG_STATE_HOME':str(d),'ALTRA_HTTP_TOKEN':secrets.token_hex(32)}
        def invoke(*args,cap=None,code=0):
            def limit():resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
            r=subprocess.run([b,*map(str,args)],capture_output=True,timeout=60,cwd=d,env=env,preexec_fn=limit if cap is not None else None)
            assert r.returncode==code,(args[0],r.returncode,r.stderr[-1500:],r.stdout[-200:]);return r
        cap=256*1024*1024
        diag=json.loads(invoke('doctor','--json',cap=cap).stdout);aspace=diag['process_address_space'];assert aspace['status']=='finite' and aspace['soft_limit_bytes']==cap and 0<aspace['virtual_size_bytes']<cap and aspace['remaining_upper_bound_bytes']==cap-aspace['virtual_size_bytes'];assert diag['host']['available_ram_upper_bound_bytes']<=cap
        def generate(path,digest,mode,token,cap=None,code=0):return invoke('generate','--model',path,'--sha256',digest,'--mode',mode,'--max-tokens','1','--ids',token,cap=cap,code=code)
        denied=generate(m,TINY,'scalar',1,cap=cap,code=2);assert not denied.stdout and b'memory admission refused' in denied.stderr
        serve=invoke('serve-local',m,0,1,cap=cap,code=2);assert not serve.stdout and b'no listener' in serve.stderr and b'HTTP ready' not in serve.stderr
        actual=[]
        for name,path,digest,mode,token in [('dense',a.dense,DENSE,'compat',124894),('qwen',a.qwen,QWEN,'q8zen4',9707)]:
            if path is None:continue
            path=path.resolve();assert sha(path)==digest;strict=512*1024*1024;assert path.stat().st_size>strict
            # Independently verify the real kernel rejects mapping this exact
            # file under the same address-space ceiling. No RAM pressure or
            # system OOM kill is induced; the child exits normally on ENOMEM.
            code='import os,mmap,resource,errno,sys; resource.setrlimit(resource.RLIMIT_AS,(int(sys.argv[2]),int(sys.argv[2]))); f=open(sys.argv[1],"rb");\ntry: mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)\nexcept OSError as e: sys.exit(0 if e.errno==errno.ENOMEM else 3)\nelse: sys.exit(4)'
            rr=subprocess.run([sys.executable,'-c',code,str(path),str(strict)],capture_output=True,timeout=20);assert rr.returncode==0,(rr.returncode,rr.stderr)
            denied=generate(path,digest,mode,token,cap=strict,code=2);assert not denied.stdout and b'admission refused' in denied.stderr
            if name=='qwen':
                service=invoke('serve-local-qwen',path,0,1,cap=strict,code=2);assert not service.stdout and b'no listener' in service.stderr and b'HTTP ready' not in service.stderr
            actual.append({'model':name,'model_sha256':digest,'kernel_mapping_enomem':True,'ordinary_exit':2,'no_generated_output':True});assert sha(path)==digest
        # Unsupported backend/mode and wrong exact artifact digest are distinct
        # from resource refusal. No output or fallback in either case.
        assert not generate(m,TINY,'cuda',1,code=2).stdout
        assert not generate(m,'0'*64,'scalar',1,code=2).stdout
        deadline=invoke('run-ids-cancellable',m,8,'fast',1,1,9038,2501,code=124);assert not deadline.stdout and b'reason=deadline' in deadline.stderr
        retry=invoke('run-ids-cancellable',m,8,'fast',0,1,9038,2501);assert list(map(int,retry.stdout.splitlines()))==[263,931,29892,727,471,263,2217,7826] and b'status=released phase=cleanup' in retry.stderr
        assert not list(d.iterdir()),'default history persisted'
        source=d/'private.ids';source.write_text('1\n');source.chmod(0o600);session=d/'first.altra-session';new=d/'next.altra-session'
        denied=invoke('private-session-start',session,m,TINY,source,1,cap=cap,code=2);assert not denied.stdout and not session.exists()
        first=json.loads(invoke('private-session-start',session,m,TINY,source,1).stdout);rev=sha(session);assert first['revision_sha256']==rev and session.stat().st_mode&0o777==0o600
        assert not invoke('private-session-continue',session,'0'*64,new,m,TINY,source,1,code=2).stdout and not new.exists() and sha(session)==rev
        source.chmod(0o644);assert not invoke('private-session-continue',session,rev,new,m,TINY,source,1,code=2).stdout and not new.exists() and sha(session)==rev
        source.chmod(0o600);continued=json.loads(invoke('private-session-continue',session,rev,new,m,TINY,source,1).stdout);assert continued['previous_revision_sha256']==rev and new.stat().st_mode&0o777==0o600 and sha(session)==rev
        invoke('private-session-erase',new,sha(new));assert not new.exists()
        assert sha(m)==TINY
    print(json.dumps({'status':'passed','binary_sha256':sha(b),'actual_process_address_space':aspace,'tiny_low_limit_refused':True,'actual_large_model_kernel_enomem':actual,'signal_deadline_clean_restart':True,'default_history_absent':True,'private_history_low_budget_no_commit':True,'wrong_revision_and_public_input_refused':True,'explicit_private_recovery_and_erase':True,'originals_unchanged':True,'physical_device_loss_qualified':False,'system_oom_kill_induced':False}))
if __name__=='__main__':main()
