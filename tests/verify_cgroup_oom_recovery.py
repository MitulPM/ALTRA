#!/usr/bin/env python3
"""Actual kernel OOM victim in dedicated 2-GiB cgroup; never run on host."""
import hashlib,json,os,pathlib,secrets,signal,stat,subprocess,sys,tempfile,time
import verify_durable_queue as d
CAP=2*1024**3
CG=pathlib.Path('/sys/fs/cgroup')
def read(name):return (CG/name).read_text().strip()
def events():return {k:int(v) for k,v in (x.split() for x in read('memory.events').splitlines())}
def digest(path):return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
def insist_isolated():
    # Exact provisioning checks precede spawning an allocator or any pressure.
    assert os.getpid()==1 and pathlib.Path('/.dockerenv').exists()
    assert pathlib.Path('/proc/self/cgroup').read_text().strip()=='0::/'
    assert read('memory.max')==str(CAP) and read('memory.swap.max')=='0' and read('memory.oom.group')=='0'
    assert set(x.name for x in pathlib.Path('/sys/class/net').iterdir())=={'lo'}
    assert 'memory' in read('cgroup.controllers').split()
def main(binary,tiny,qwen,out):
    insist_isolated()
    binary,tiny,qwen,out=map(pathlib.Path,(binary,tiny,qwen,out))
    assert not out.exists() and digest(tiny)==d.v.TINY_SHA and digest(qwen)==d.v.QWEN_SHA
    binary_sha=digest(binary); initial=events(); report={'scope':'disposable Docker private cgroup v2; real kernel OOM, forced controlled fault not spontaneous normal workload','binary_sha256':binary_sha,'tiny_sha256':d.v.TINY_SHA,'qwen_sha256':d.v.QWEN_SHA,'memory_max':CAP,'swap_max':0,'oom_group':0,'events_initial':initial,'passed':False}
    def save():out.write_text(json.dumps(report,indent=2)+'\n')
    save()
    spec=d.audit();d.v.SPEC=spec;d.v.checker.SPEC=spec
    keys={x:secrets.token_hex(32) for x in ('admin','a','b')}
    with tempfile.TemporaryDirectory(prefix='altra-oom-') as tmp:
        cat=pathlib.Path(tmp)/'catalog'; history=pathlib.Path(tmp)/'history';history.mkdir(mode=0o700)
        for args in [('catalog-init',cat),('catalog-add-reference',cat,'tiny',tiny,d.v.TINY_SHA),('catalog-add-reference',cat,'qwen',qwen,d.v.QWEN_SHA)]:
            d.v.checker.call(binary,*args)
        oracle=list(map(int,subprocess.check_output([str(binary),'run-ids',str(tiny),'3','1'],timeout=60).split()))
        q=d.Durable(binary,cat,tiny,qwen,history,keys);hog=None
        try:
            assert q.submit(1,[1])[0]==200
            a=q.wait(1,'complete');assert a['token_ids']==oracle
            before={p.name:p.read_bytes() for p in history.glob('*.altra-session')}
            assert len(before)==1 and all(stat.S_IMODE((history/n).stat().st_mode)==0o600 for n in before)
            assert all(k.encode() not in raw for k in keys.values() for raw in before.values())
            # Native victim has two admitted real model mappings. Freeze only after
            # an actual active request has been observed, not before native dispatch.
            target=pathlib.Path(f'/proc/{q.child.pid}')
            (target/'oom_score_adj').write_text('1000')
            assert (target/'oom_score_adj').read_text().strip()=='1000'
            assert q.submit(2,[9707]*56,16,alias='qwen',role='b')[0]==200
            active=q.wait(2,'active','b');assert active['token_ids']==[]
            os.kill(q.child.pid,signal.SIGSTOP)
            end=time.monotonic()+2
            while time.monotonic()<end:
                if any(x.startswith('State:') and '\tT' in x for x in (target/'status').read_text().splitlines()):break
                time.sleep(.005)
            else:raise AssertionError('victim not frozen')
            assert {p.name:p.read_bytes() for p in history.glob('*.altra-session')}==before
            baseline=events();assert baseline['oom_kill']==initial['oom_kill']
            report.update({'prior_completed_ids':oracle,'actual_active_before_fault':active['state'],'active_output_ids':active['token_ids'],'victim_frozen':True,'victim_oom_score_adj':1000,'before_fault_events':baseline,'before_fault_memory_current':int(read('memory.current'))});save()
            # Allocate and dirty a bounded 2 GiB + 32MiB maximum inside this
            # exact cgroup. The allocator never signals the service. The
            # supervisor stops it as soon as a victim or event is observed.
            program='import time\na=[]\nfor i in range(65):\n x=bytearray(32*1024*1024)\n for p in range(0,len(x),4096):x[p]=1\n a.append(x);time.sleep(.02)\ntime.sleep(20)\n'
            hog=subprocess.Popen([sys.executable,'-c',program],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            end=time.monotonic()+40
            while time.monotonic()<end:
                if q.child.poll() is not None or events()['oom_kill']>baseline['oom_kill']:break
                if hog.poll() is not None:break
                time.sleep(.01)
            # The pressure helper is the only other disposable process that may
            # be killed by this cgroup. Account for its actual exit rather than
            # assuming exactly one victim (S65 observed two kernel kills).
            helper_terminate_sent=hog.poll() is None
            if helper_terminate_sent:hog.terminate()
            helper_exit=hog.wait(timeout=5);hog=None
            q.child.wait(timeout=10)
            after=events();kill_delta=after['oom_kill']-baseline['oom_kill'];oom_delta=after['oom']-baseline['oom']
            accounted_kernel_victims=int(q.child.returncode==-signal.SIGKILL)+int(helper_exit==-signal.SIGKILL)
            report.update({'victim_exit':q.child.returncode,'helper_exit':helper_exit,'helper_sigterm_sent':helper_terminate_sent,'accounted_kernel_victims':accounted_kernel_victims,'after_fault_events':after,'oom_kill_delta':kill_delta,'oom_delta':oom_delta});save()
            assert q.child.returncode==-signal.SIGKILL and kill_delta==accounted_kernel_victims and kill_delta in (1,2) and oom_delta>=kill_delta and after.get('oom_group_kill',0)==baseline.get('oom_group_kill',0)
            assert {p.name:p.read_bytes() for p in history.glob('*.altra-session')}==before
            report['no_incomplete_commit']=True;save()
        finally:
            if hog and hog.poll() is None:hog.terminate();hog.wait(timeout=5)
            if q.child.poll() is None:os.kill(q.child.pid,signal.SIGCONT)
            q.close()
        # Restart same native service on same immutable local catalog/history.
        r=d.Durable(binary,cat,tiny,qwen,history,keys)
        try:
            assert r.result(1)[1]['token_ids']==oracle and r.result(1,'b')[0]==404 and r.result(1,'admin')[0]==403
            assert r.result(2,'b')[0]==404 and r.result(2,'a')[0]==404
            assert r.status()['dispatches']==0 and {p.name:p.read_bytes() for p in history.glob('*.altra-session')}==before
            assert r.submit(3,[1],role='b')[0]==200
            b=r.wait(3,'complete','b');assert b['token_ids']==oracle
            assert r.result(3,'a')[0]==404
            assert r.req(d.v.B+'stop',{},role='admin')[0]==200;r.finish(0)
        finally:r.close()
        rotated=d.Durable(binary,cat,tiny,qwen,history,{**keys,'a':secrets.token_hex(32)})
        try:
            assert rotated.result(1)[0]==404 and rotated.result(3,'b')[1]['token_ids']==oracle
            assert rotated.req(d.v.B+'stop',{},role='admin')[0]==200;rotated.finish(0)
        finally:rotated.close()
        files=list(history.glob('*.altra-session'));assert len(files)==2
        assert all(stat.S_IMODE(p.stat().st_mode)==0o600 and all(k.encode() not in p.read_bytes() for k in keys.values()) for p in files)
        assert all(digest(p)==h for p,h in ((binary,binary_sha),(tiny,d.v.TINY_SHA),(qwen,d.v.QWEN_SHA)))
        report.update({'passed':True,'restart_exact_completed_and_fresh_ids':oracle,'cleared_interrupted_request':True,'no_redispatch':True,'owner_isolation_and_rotated_key_refusal':True,'private_records':2,'artifacts_unchanged':True,'final_events':events()});save()
    print(json.dumps(report),flush=True)
if __name__=='__main__':main(*sys.argv[1:])
