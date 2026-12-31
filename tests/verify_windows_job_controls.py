#!/usr/bin/env python3
"""Actual Windows x64 immediate Job Object limits on suspended disposable children."""
import argparse,ctypes as C,hashlib,json,os,platform,shutil,subprocess,tempfile
from ctypes import wintypes as W
from pathlib import Path
from verify_desktop_priority import Win
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
EXPECTED=[263,931,29892,727,471,263,2217,7826];MIB=1024**2
class Basic(C.Structure):
    _fields_=[('PerProcessUserTimeLimit',C.c_int64),('PerJobUserTimeLimit',C.c_int64),('LimitFlags',W.DWORD),('MinimumWorkingSetSize',C.c_size_t),('MaximumWorkingSetSize',C.c_size_t),('ActiveProcessLimit',W.DWORD),('Affinity',C.c_size_t),('PriorityClass',W.DWORD),('SchedulingClass',W.DWORD)]
class IO(C.Structure):
    _fields_=[(x,C.c_uint64) for x in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
class Extended(C.Structure):
    _fields_=[('BasicLimitInformation',Basic),('IoInfo',IO),('ProcessMemoryLimit',C.c_size_t),('JobMemoryLimit',C.c_size_t),('PeakProcessMemoryUsed',C.c_size_t),('PeakJobMemoryUsed',C.c_size_t)]
class Cpu(C.Structure):_fields_=[('ControlFlags',W.DWORD),('CpuRate',W.DWORD)]
class Private(C.Structure):
    _fields_=[('cb',W.DWORD),('PageFaultCount',W.DWORD)]+[(k,C.c_size_t) for k in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage','PrivateUsage')]
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
class JobApi:
    def __init__(self):
        self.win=Win();self.k=self.win.k
        def fn(n,a,r):f=getattr(self.k,n);f.argtypes=a;f.restype=r;return f
        self.create=fn('CreateJobObjectW',[C.c_void_p,W.LPCWSTR],W.HANDLE)
        self.set=fn('SetInformationJobObject',[W.HANDLE,C.c_int,C.c_void_p,W.DWORD],W.BOOL)
        self.query=fn('QueryInformationJobObject',[W.HANDLE,C.c_int,C.c_void_p,W.DWORD,C.POINTER(W.DWORD)],W.BOOL)
        self.assign=fn('AssignProcessToJobObject',[W.HANDLE,W.HANDLE],W.BOOL)
        self.isjob=fn('IsProcessInJob',[W.HANDLE,W.HANDLE,C.POINTER(W.BOOL)],W.BOOL)
        self.mem=fn('K32GetProcessMemoryInfo',[W.HANDLE,C.c_void_p,W.DWORD],W.BOOL)
        self.open_process=self.win.open_process;self.close=self.win.close;self.resume=self.win.resume
        assert C.sizeof(Basic)==64 and C.sizeof(IO)==48 and C.sizeof(Extended)==144 and Extended.ProcessMemoryLimit.offset==112 and Extended.JobMemoryLimit.offset==120 and C.sizeof(Private)==80 and Private.PrivateUsage.offset==72 and C.sizeof(Cpu)==8
    def inside(self,proc,job=None):
        val=W.BOOL();assert self.isjob(proc,job,C.byref(val)),C.get_last_error();return bool(val.value)
    def get(self,job,kind,t):
        v=t();n=W.DWORD();ok=self.query(job,kind,C.byref(v),C.sizeof(v),C.byref(n));return v,int(n.value),bool(ok),0 if ok else C.get_last_error()
    def static(self,job):
        m,ml,ok,me=self.get(job,9,Extended);c,cl,cok,ce=self.get(job,15,Cpu)
        return {'memory_query_ok':ok,'memory_return_bytes':ml,'memory_errno':me,'limit_flags':int(m.BasicLimitInformation.LimitFlags) if ok else None,'process_limit':int(m.ProcessMemoryLimit) if ok and m.BasicLimitInformation.LimitFlags&256 else None,'job_limit':int(m.JobMemoryLimit) if ok and m.BasicLimitInformation.LimitFlags&512 else None,'cpu_query_ok':cok,'cpu_return_bytes':cl,'cpu_errno':ce,'cpu_flags':int(c.ControlFlags) if cok else None,'cpu_value':int(c.CpuRate) if cok else None}
    def memory_peaks(self,job):
        m,n,ok,err=self.get(job,9,Extended);assert ok and n==144,(n,err);return {'job':int(m.PeakJobMemoryUsed),'process':int(m.PeakProcessMemoryUsed)}
    def private(self,proc):
        x=Private();x.cb=C.sizeof(x);assert self.mem(proc,C.byref(x),C.sizeof(x)),C.get_last_error();return int(x.PrivateUsage)
    def parent(self):
        proc=self.win.process();inside=self.inside(proc)
        return {'in_job':inside,'immediate_static':self.static(None) if inside else None}

def verify(binary,model,result):
    assert platform.system()=='Windows' and platform.machine().lower() in ('amd64','x86_64') and C.sizeof(C.c_size_t)==8 and sha(model)==SHA
    a=JobApi();original=a.parent();result['parent_before']=original;binsha=sha(binary)
    with tempfile.TemporaryDirectory(prefix='altra-job-installed-') as d:
        root=Path(d);installed=root/'altra.exe';shutil.copyfile(binary,installed);assert sha(installed)==binsha
        baseline=subprocess.run([installed,'windows-job-probe'],capture_output=True,timeout=30);assert baseline.returncode==0,(baseline.returncode,baseline.stderr);normal=json.loads(baseline.stdout);result['ordinary_inherited_job_observation']=normal
        assert normal['membership'] in ('in-job','not-in-job') and not normal['bare_metal_inferred'] and not normal['ancestor_limits_observed']
        if normal['membership']=='not-in-job':assert normal['cpu_rate_control'] is None and normal['memory_limits'] is None and normal['immediate_job_admission_bound_bytes'] is None
        opts=['--model',model,'--sha256',SHA,'--max-tokens',8,'--ids',1,9038,2501]
        def owned(job,argv,parent_case):
            row={'operation':argv[0]};parent_case['actual_children'].append(row)
            p=subprocess.Popen([str(installed),*map(str,argv)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=0x00000004)
            th=ph=None
            try:
                # Assign only our exact still-suspended fresh child. Never
                # request breakaway or change any inherited ancestor job.
                ph=a.open_process(0x0100|0x0001|0x0400|0x1000,False,p.pid);assert ph
                tids=a.win.tids(p.pid);assert len(tids)==1,tids;th=a.win.open_thread(0x0002,False,tids[0]);assert th
                row['inherited_job_before_assignment']=a.inside(ph)
                assigned=a.assign(job,ph);row['assignment_succeeded']=bool(assigned);row['assignment_errno']=0 if assigned else C.get_last_error();assert assigned,row
                assert a.inside(ph,job) and a.inside(ph);row['independent_exact_owned_job_membership']=True;row['independent_suspended_private_commit_bytes']=a.private(ph)
                row['independent_job_before_run']=a.static(job);assert a.resume(th)==1
                out,err=p.communicate(timeout=90);row.update(exit=p.returncode,stdout_sha256=hashlib.sha256(out).hexdigest(),stderr_sha256=hashlib.sha256(err).hexdigest(),stderr=err.decode(errors='replace')[-1200:]);row['independent_job_peak_after_run']=a.memory_peaks(job)
                return p.returncode,out,err,row
            finally:
                if p.poll() is None:p.kill();p.wait(timeout=10)
                for h in (th,ph):
                    if h:assert a.close(h)
                p.stdout.close();p.stderr.close()
        def run_case(name,pcap,jcap,rate,admit):
            row={'case':name,'requested_process_commit_limit_bytes':pcap,'requested_job_commit_limit_bytes':jcap,'requested_hard_cpu_rate_per_10000':rate,'actual_children':[]};result['cases'].append(row)
            job=a.create(None,None);assert job
            try:
                ext=Extended();ext.BasicLimitInformation.LimitFlags=0x2000|(256 if pcap else 0)|(512 if jcap else 0);ext.ProcessMemoryLimit=pcap or 0;ext.JobMemoryLimit=jcap or 0
                assert a.set(job,9,C.byref(ext),C.sizeof(ext)),C.get_last_error()
                cpu=Cpu(5,rate);ok=a.set(job,15,C.byref(cpu),C.sizeof(cpu));row['cpu_rate_set_success']=bool(ok);row['cpu_rate_set_errno']=0 if ok else C.get_last_error()
                independent=a.static(job);row['independent_owned_job']=independent
                assert independent['memory_query_ok'] and independent['memory_return_bytes']==144 and independent['process_limit']==pcap and independent['job_limit']==jcap
                if ok:assert independent['cpu_query_ok'] and independent['cpu_return_bytes']==8 and independent['cpu_flags']==5 and independent['cpu_value']==rate
                rc,out,err,w=owned(job,['windows-job-probe'],row);assert rc==0,(rc,err);native=json.loads(out);row['actual_native_probe']=native
                assert native['membership']=='in-job' and not native['bare_metal_inferred'] and not native['ancestor_limits_observed'] and not native['host_settings_changed'] and not native['reservation_guaranteed']
                mem=native['memory_limits'];assert mem['process_commit_limit_bytes']==pcap and mem['job_commit_limit_bytes']==jcap and mem['current_aggregate_job_commit_bytes'] is None and mem['limit_flags']==independent['limit_flags']
                private=native['process_private_commit_bytes'];assert isinstance(private,int) and private>0
                assert 0<mem['peak_job_commit_used_bytes']<=w['independent_job_peak_after_run']['job'] and mem['peak_process_commit_used_bytes']<=w['independent_job_peak_after_run']['process']
                bound=[]
                if pcap:bound.append(max(0,pcap-private))
                if jcap:bound.append(max(0,jcap-max(mem['peak_job_commit_used_bytes'],private)))
                assert native['immediate_job_admission_bound_bytes']==min(bound)
                if ok:
                    assert native['cpu_rate_control']=={'mode':'hard-cap','control_flags':5,'cpu_rate_per_10000':rate,'weight':None,'min_rate_per_10000':None,'max_rate_per_10000':None,'relative_to_parent_or_system':True,'effective_absolute_cpu_quota':None}
                rc,out,err,_=owned(job,['doctor','--json'],row);assert rc==0,(rc,err);doc=json.loads(out)
                assert doc['build']['sha256']==binsha and doc['desktop_cpu_topology']['quota'] is None and doc['desktop_cpu_topology']['job_controls']['membership']=='in-job'
                assert doc['desktop_cpu_topology']['job_controls']['memory_limits']['process_commit_limit_bytes']==pcap and doc['desktop_cpu_topology']['job_controls']['memory_limits']['job_commit_limit_bytes']==jcap
                if ok:assert doc['desktop_cpu_topology']['job_controls']['cpu_rate_control']['cpu_rate_per_10000']==rate
                host=doc['host']['available_ram_upper_bound_bytes'];assert isinstance(host,int) and host>=0 and host<=min([x for x in (pcap,jcap) if x is not None]);row['actual_doctor_admission_bound']=host
                rc,out,err,_=owned(job,['plan',model,11],row);plan=json.loads(out);row['actual_native_plan']=plan
                assert plan['estimated_fit']==admit and rc==(0 if admit else 2) and plan['headroom_bytes']==256*MIB
                rc,out,err,_=owned(job,['generate',*opts],row)
                if admit:assert rc==0 and list(map(int,out.split()))==EXPECTED;row['actual_output_ids']=EXPECTED
                else:assert rc==2 and not out and b'Conservative memory admission refused.' in err;row['actual_admission_refused_no_tokens']=True
                return bool(ok)
            finally:assert a.close(job);row['owned_job_closed']=True
        cpu1=run_case('process-cap',256*MIB,512*MIB,2500,False)
        cpu2=run_case('aggregate-cap',None,256*MIB,4000,False)
        cpu3=run_case('fresh-recovery',768*MIB,1024*MIB,5000,True)
        result['memory_admission_refusal_and_recovery']=True;result['actual_hard_cpu_rate_qualified']=cpu1 and cpu2 and cpu3
        # CPU cap unavailability on this genuinely nested runner is a held
        # outcome, never silently replaced by a simulated job or breakaway.
        assert cpu1 and cpu2 and cpu3,'actual CPU job hard-cap assignment unsupported'
        assert sha(model)==SHA and sha(installed)==binsha and sha(binary)==binsha
    after=a.parent();result['parent_after']=after;assert after==original;result.update(parent_job_controls_unchanged=True,source_artifacts_unchanged=True,physical_gpu_claimed=False,ancestor_limits_qualified=False,cpu_enforcement_timing_claimed=False)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','model','output'):p.add_argument('--'+k,type=Path,required=True)
    q=p.parse_args();b=q.binary.resolve(strict=True);m=q.model.resolve(strict=True);r={'schema':1,'binary_sha256':sha(b),'model_sha256':sha(m),'cases':[],'failures':[]}
    try:verify(b,m,r);r['qualified']=True
    except Exception as e:r['failures'].append(repr(e));r['qualified']=False
    finally:q.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
    raise SystemExit(0 if r['qualified'] else 2)
