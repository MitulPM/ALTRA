#!/usr/bin/env python3
"""Real Windows x64/ARM64 single-group hard affinity and restricted-child witness."""
import argparse,ctypes,hashlib,json,os,platform,subprocess
from pathlib import Path
from ctypes import wintypes
class GroupAffinity(ctypes.Structure):
    _fields_=[("mask",ctypes.c_size_t),("group",wintypes.WORD),("reserved",wintypes.WORD*3)]

def api():
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    for name,argtypes,restype in (
        ("GetCurrentProcess",[],wintypes.HANDLE),
        ("GetCurrentThread",[],wintypes.HANDLE),
        ("GetActiveProcessorCount",[wintypes.WORD],wintypes.DWORD),
        ("GetActiveProcessorGroupCount",[],wintypes.WORD),
        ("GetProcessAffinityMask",[wintypes.HANDLE,ctypes.POINTER(ctypes.c_size_t),ctypes.POINTER(ctypes.c_size_t)],wintypes.BOOL),
        ("GetProcessGroupAffinity",[wintypes.HANDLE,ctypes.POINTER(wintypes.WORD),ctypes.POINTER(wintypes.WORD)],wintypes.BOOL),
        ("GetThreadGroupAffinity",[wintypes.HANDLE,ctypes.POINTER(GroupAffinity)],wintypes.BOOL),
        ("SetProcessAffinityMask",[wintypes.HANDLE,ctypes.c_size_t],wintypes.BOOL)):
        f=getattr(k,name);f.argtypes=argtypes;f.restype=restype
    return k
def parent_snapshot(k):
    assert k.GetActiveProcessorGroupCount()==1
    proc=k.GetCurrentProcess();thread=k.GetCurrentThread()
    p=ctypes.c_size_t();s=ctypes.c_size_t();assert k.GetProcessAffinityMask(proc,ctypes.byref(p),ctypes.byref(s))
    n=wintypes.WORD(1);g=(wintypes.WORD*1)(65535);assert k.GetProcessGroupAffinity(proc,ctypes.byref(n),g)
    assert n.value==1 and g[0]==0
    t=GroupAffinity();assert ctypes.sizeof(t)==16 and k.GetThreadGroupAffinity(thread,ctypes.byref(t))
    assert t.group==0 and p.value and t.mask and p.value&s.value==p.value and t.mask&p.value==t.mask
    assert s.value.bit_count()==k.GetActiveProcessorCount(65535)
    return {"process":p.value,"system":s.value,"thread":t.mask}
def doctor(exe,sha):
    d=json.loads(subprocess.check_output([str(exe),"doctor","--json"],timeout=30))
    assert d["build"]["sha256"]==sha
    t=d["desktop_cpu_topology"];assert t["available"] and t["processor_groups"]==1
    a=t["process_affinity"];assert a["status"]=="observed-single-group-hard-affinity" and a["group_id"]==0
    assert a["effective_schedulable_cpu_count"] is None and t["allowed_process_cpu_count"] is None and t["quota"] is None
    assert not a["cpu_sets_observed"] and not a["job_cpu_quota_observed"] and not a["host_settings_changed"]
    process,system,thread=[int(a[x]) for x in ("hard_process_mask","hard_system_mask","hard_calling_thread_mask")]
    assert process and thread and process&system==process and thread&process==thread
    assert a["hard_process_cpu_count"]==a["hard_process_cpu_upper_bound"]==process.bit_count()
    assert a["hard_system_cpu_count"]==system.bit_count() and a["hard_calling_thread_cpu_count"]==thread.bit_count()
    return a
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--binary",required=True,type=Path);p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    assert platform.system()=="Windows" and ctypes.sizeof(ctypes.c_size_t)==8
    exe=a.binary.resolve();sha=hashlib.sha256(exe.read_bytes()).hexdigest();k=api()
    original=parent_snapshot(k);assert original["process"].bit_count()>=2,"qualified hosted witness needs multiple inherited CPUs"
    baseline=doctor(exe,sha)
    assert int(baseline["hard_process_mask"])==original["process"] and int(baseline["hard_system_mask"])==original["system"]
    # Only this disposable test process is changed; Windows documents
    # inheritance of process affinity by child processes. Its child is then
    # provably restricted to one nonzero bit, so the calling-thread mask
    # must match that same bit. Finally restore exact original hard mask.
    bit=original["process"]&-original["process"]
    handle=k.GetCurrentProcess()
    try:
        assert k.SetProcessAffinityMask(handle,bit),"restricted process mask refused"
        pinned=parent_snapshot(k);assert pinned["process"]==pinned["thread"]==bit
        restricted=doctor(exe,sha)
        assert int(restricted["hard_process_mask"])==int(restricted["hard_calling_thread_mask"])==bit
        assert int(restricted["hard_system_mask"])==original["system"]
        assert restricted["hard_process_cpu_count"]==restricted["hard_calling_thread_cpu_count"]==1
    finally:
        assert k.SetProcessAffinityMask(handle,original["process"]),"test process affinity restore refused"
    restored=parent_snapshot(k);assert restored["process"]==original["process"] and restored["system"]==original["system"]
    after=doctor(exe,sha);assert int(after["hard_process_mask"])==original["process"]
    result={"schema":1,"kind":"actual-windows-single-group-hard-affinity","passed":True,"binary_sha256":sha,
       "host_process_before":{"process_mask":str(original["process"]),"system_mask":str(original["system"]),"calling_thread_mask":str(original["thread"])},
       "native_normal":baseline,"native_restricted_child":restricted,"native_after_restore":after,"test_process_affinity_restored":True,
       "host_wide_settings_changed":False,"model_or_user_files_modified":False,"multi_group_qualified":False,"cpu_sets_or_job_quota_qualified":False,"physical_core_or_gpu_inferred":False}
    with a.output.open("x") as f:json.dump(result,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
