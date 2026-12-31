#!/usr/bin/env python3
"""Actual lower-only desktop priority on disposable installed Tiny CLI."""
import argparse,ctypes,hashlib,json,os,platform,queue,shutil,subprocess,tempfile,threading
from pathlib import Path
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
class Win:
    def __init__(self):
        from ctypes import wintypes as w
        self.w=w;self.k=ctypes.WinDLL('kernel32',use_last_error=True)
        def fn(name,args,result):
            f=getattr(self.k,name);f.argtypes=args;f.restype=result;return f
        self.thread=fn('GetCurrentThread',[],w.HANDLE)
        self.process=fn('GetCurrentProcess',[],w.HANDLE)
        self.priority=fn('GetThreadPriority',[w.HANDLE],ctypes.c_int)
        self.cls=fn('GetPriorityClass',[w.HANDLE],w.DWORD)
        self.open_thread=fn('OpenThread',[w.DWORD,w.BOOL,w.DWORD],w.HANDLE)
        self.open_process=fn('OpenProcess',[w.DWORD,w.BOOL,w.DWORD],w.HANDLE)
        self.resume=fn('ResumeThread',[w.HANDLE],w.DWORD)
        self.close=fn('CloseHandle',[w.HANDLE],w.BOOL)
        self.snap=fn('CreateToolhelp32Snapshot',[w.DWORD,w.DWORD],w.HANDLE)
        class Entry(ctypes.Structure):
            _fields_=[('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ThreadID',w.DWORD),('th32OwnerProcessID',w.DWORD),('tpBasePri',w.LONG),('tpDeltaPri',w.LONG),('dwFlags',w.DWORD)]
        self.Entry=Entry
        self.first=fn('Thread32First',[w.HANDLE,ctypes.POINTER(Entry)],w.BOOL)
        self.next=fn('Thread32Next',[w.HANDLE,ctypes.POINTER(Entry)],w.BOOL)
    def tids(self,pid):
        snap=self.snap(4,0);assert snap and snap!=ctypes.c_void_p(-1).value
        try:
            e=self.Entry();e.dwSize=ctypes.sizeof(e);ids=[]
            ok=self.first(snap,ctypes.byref(e))
            while ok:
                if e.th32OwnerProcessID==pid:ids.append(int(e.th32ThreadID))
                e.dwSize=ctypes.sizeof(e);ok=self.next(snap,ctypes.byref(e))
            return ids
        finally:assert self.close(snap)
    def caller(self):
        return {'priority':int(self.priority(self.thread())),'class':int(self.cls(self.process()))}
    def before(self,pid):
        tids=self.tids(pid);assert len(tids)==1,tids
        th=self.open_thread(0x0040|0x0002,False,tids[0]);ph=self.open_process(0x1000,False,pid)
        assert th and ph
        return th,ph,tids[0],{'priority':int(self.priority(th)),'class':int(self.cls(ph))}
def verify(binary,model,rows,failures):
    assert sha(model)==SHA
    system=platform.system()
    assert (system=='Windows' and platform.machine().lower() in ('amd64','x86_64')) or (system=='Darwin' and platform.machine()=='arm64')
    win=Win() if system=='Windows' else None
    caller=win.caller() if win else {'nice':os.getpriority(os.PRIO_PROCESS,0)}
    # 96-token prefill makes live kernel observation robust without a
    # test-only engine sleep, latch, injected priority or output fixture.
    prompt=[1,9038,2501]*32;n=32
    with tempfile.TemporaryDirectory(prefix='altra-priority-installed-') as d:
        d=Path(d);installed=d/('altra.exe' if win else 'altra');shutil.copyfile(binary,installed)
        if not win:installed.chmod(0o500)
        assert sha(installed)==sha(binary)
        opts=['--model',model,'--sha256',SHA,'--mode','scalar','--context',128,'--max-tokens',n,'--threads',1,'--ids',*prompt]
        def cli(*args,ok=True,initial=0):
            kwargs={}
            if not win and initial:kwargs['preexec_fn']=lambda:os.nice(initial)
            r=subprocess.run([str(installed),*map(str,args)],capture_output=True,timeout=180,**kwargs)
            assert r.returncode==(0 if ok else 2),(args[0],r.returncode,r.stderr[-1000:],r.stdout[:100])
            if not ok:assert not r.stdout and b'ALTRA cpu-priority-applied ' not in r.stderr
            return r
        baseline=cli('generate',*opts).stdout
        ids=list(map(int,baseline.split()));assert len(ids)>0
        ordinary=cli('generate','--model',model,'--sha256',SHA,'--mode','scalar','--context',128,'--max-tokens',8,'--threads',1,'--ids',1,9038,2501).stdout
        assert list(map(int,ordinary.split()))==[263,931,29892,727,471,263,2217,7826]
        cases=[('win-below-normal',0,-1),('win-lowest',0,-2)] if win else [('nice+3',0,3),('nice+5',2,5)]
        for mode,initial,delta in cases:
            row={'requested':mode};rows.append(row)
            kwargs={'creationflags':0x00000004} if win else {'preexec_fn':lambda:os.nice(initial)}
            proc=subprocess.Popen([str(installed),'cpu-policy-run','inherit','1','inherit',mode,'cpu','cpu',*map(str,opts)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,**kwargs)
            handles=None;reader=None;lines=[];events=queue.Queue()
            try:
                if win:
                    th,ph,tid,before=win.before(proc.pid);handles=(th,ph)
                    assert before['priority']==0 and before['class'] in (0x20,0x4000,0x40),before
                    assert win.resume(th)==1
                else:
                    before={'nice':os.getpriority(os.PRIO_PROCESS,proc.pid)}
                    assert before['nice']==caller['nice']+initial
                row['independent_before']=before
                def consume():
                    for line in iter(proc.stderr.readline,b''):
                        lines.append(line)
                        if line.startswith(b'ALTRA cpu-priority-applied '):events.put(line)
                    events.put(None)
                reader=threading.Thread(target=consume,daemon=True);reader.start()
                applied_line=events.get(timeout=90);assert applied_line is not None, b''.join(lines)[-1000:]
                applied=json.loads(applied_line.split(b'ALTRA cpu-priority-applied ',1)[1]);row['applied']=applied
                if win:
                    observed={'priority':int(win.priority(th)),'class':int(win.cls(ph))}
                    assert applied['scope']=='calling-thread-windows-x64-tiny-scalar' and applied['tid']==tid
                    assert applied['before_thread_priority']==before['priority'] and applied['effective_thread_priority']==delta==observed['priority']
                    assert applied['process_priority_class']==before['class']==observed['class']
                    assert applied['get_thread_priority_and_process_class_verified'] and not applied['other_threads_or_processes_targeted']
                else:
                    observed={'nice':os.getpriority(os.PRIO_PROCESS,proc.pid)}
                    observed['ps_nice']=int(subprocess.check_output(['ps','-o','nice=','-p',str(proc.pid)],text=True).strip())
                    want=before['nice']+delta
                    assert applied['scope']=='calling-process-macos-arm64-tiny-scalar' and applied['whole_cli_process_scope']
                    assert applied['before_nice']==before['nice'] and applied['effective_nice']==observed['nice']==observed['ps_nice']==want
                    assert applied['getpriority_verified'] and not applied['other_processes_targeted']
                assert not applied['host_settings_changed'] and not applied['fallback'];row['independent_after']=observed
                proc.wait(timeout=180);reader.join(timeout=10);assert not reader.is_alive()
                out=proc.stdout.read();row['exit']=proc.returncode
                assert proc.returncode==0 and out==baseline,(proc.returncode,b''.join(lines)[-1000:],out)
                done=[json.loads(l.split(b'ALTRA cpu-priority-complete ',1)[1]) for l in lines if l.startswith(b'ALTRA cpu-priority-complete ')]
                assert len(done)==1 and done[0]['verified_after_generation'] and not done[0]['restore_attempted'] and done[0]['expires_with_cli_process']
                if win:
                    assert done[0]['tid']==tid and done[0]['effective_thread_priority']==delta and done[0]['process_priority_class']==before['class']
                else:assert done[0]['effective_nice']==observed['nice']
                row['completed']=done[0];row['actual_token_ids']=ids
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
                if reader:reader.join(timeout=5)
                if handles:
                    for h in handles:assert win.close(h)
                proc.stdout.close();proc.stderr.close()
        denied=0
        invalid=['win-high','win-normal','win-idle','nice+1','win-lowest+1'] if win else ['nice-1','nice+0','nice+20','nice+01','high','nice+-2','win-lowest']
        for mode in invalid:cli('cpu-policy-run','inherit',1,'inherit',mode,'cpu','cpu',*opts,ok=False);denied+=1
        valid=cases[0][0]
        for affinity,workers,numa,backend,device,options in [
            ('0',1,'inherit','cpu','cpu',opts),('inherit',2,'inherit','cpu','cpu',opts),
            ('inherit',1,'spread','cpu','cpu',opts),('inherit',1,'inherit','gpu','cpu',opts),
            ('inherit',1,'inherit','cpu','gpu',opts),
            ('inherit',1,'inherit','cpu','cpu',['fast' if x=='scalar' else x for x in opts]),
            ('inherit',1,'inherit','cpu','cpu',['0'*64 if x==SHA else x for x in opts])]:
            cli('cpu-policy-run',affinity,workers,numa,valid,backend,device,*options,ok=False);denied+=1
        if not win:
            cli('cpu-policy-run','inherit',1,'inherit','nice+2','cpu','cpu',*opts,ok=False,initial=18-caller['nice']);denied+=1
        assert (win.caller() if win else {'nice':os.getpriority(os.PRIO_PROCESS,0)})==caller
        assert sha(installed)==sha(binary) and sha(model)==SHA
    return {'actual_output_ids':ids,'short_ordinary_ids':[263,931,29892,727,471,263,2217,7826],'refusals':denied,'caller_priority_unchanged':True,
            'source_unchanged':True,'physical_performance_claimed':False,'engine_global_power_plan_changed':False}
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','model','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();binary=a.binary.resolve(strict=True);model=a.model.resolve(strict=True);rows=[];failures=[]
    result={'schema':1,'binary_sha256':sha(binary),'model_sha256':sha(model),'platform':platform.system(),'architecture':platform.machine(),'actual_cases':rows,'failures':failures}
    try:result.update(verify(binary,model,rows,failures));result['qualified']=True
    except Exception as e:
        failures.append(repr(e));result['qualified']=False
    finally:a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['qualified'] else 2)
