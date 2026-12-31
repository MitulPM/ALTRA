#!/usr/bin/env python3
"""Independent actual OS topology/ISA observation against native doctor."""
import argparse,collections,ctypes,hashlib,json,platform,struct,subprocess
from pathlib import Path

WINDOWS_X64={"sse2":10,"sse3":13,"cx16":14,"xsave":17,"ssse3":36,"sse4_1":37,"sse4_2":38,"avx":39,"avx2":40,"avx512f":41}
WINDOWS_ARM64={"neon":19,"armv8":29,"crypto":30,"crc32":31,"lse":34,"dotprod":43}
MAC_X64={"sse2":"hw.optional.sse2","sse4_2":"hw.optional.sse4_2","avx":"hw.optional.avx1_0","avx2":"hw.optional.avx2_0","avx512f":"hw.optional.avx512f"}
MAC_ARM64={"arm64":"hw.optional.arm64","neon":"hw.optional.neon","dotprod":"hw.optional.arm.FEAT_DotProd","lse":"hw.optional.arm.FEAT_LSE"}
def mac_value(key):
    p=subprocess.run(["/usr/sbin/sysctl","-n",key],capture_output=True,timeout=5)
    if p.returncode:return None
    return int(p.stdout.strip())
def mac_feature(key):
    v=mac_value(key);return bool(v) if v in (0,1) else None
def mac_expected(arm):
    logical=mac_value("hw.logicalcpu");physical=mac_value("hw.physicalcpu");levels=mac_value("hw.nperflevels")
    assert logical and physical and 0<physical<=logical
    groups=None
    if levels and 0<levels<=4:
        values=[{"index":i,"logical_cpus":mac_value(f"hw.perflevel{i}.logicalcpu"),"physical_cores":mac_value(f"hw.perflevel{i}.physicalcpu")} for i in range(levels)]
        if all(x["logical_cpus"] is not None and x["physical_cores"] is not None for x in values):
            if sum(x["logical_cpus"] for x in values)==logical and sum(x["physical_cores"] for x in values)==physical:
                groups=values
    return {"scope":"macos-os-reported-active-system-topology","logical_cpus":logical,"physical_cores":physical,"performance_levels":groups,
            "reported_features":{k:mac_feature(v) for k,v in (MAC_ARM64 if arm else MAC_X64).items()},"process_translated":mac_feature("sysctl.proc_translated")}
def windows_expected(arm):
    from ctypes import wintypes
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    active=k.GetActiveProcessorCount;active.argtypes=[wintypes.WORD];active.restype=wintypes.DWORD
    group=k.GetActiveProcessorGroupCount;group.argtypes=[];group.restype=wintypes.WORD
    topology=k.GetLogicalProcessorInformationEx;topology.argtypes=[ctypes.c_int,ctypes.c_void_p,ctypes.POINTER(wintypes.DWORD)];topology.restype=wintypes.BOOL
    feature=k.IsProcessorFeaturePresent;feature.argtypes=[wintypes.DWORD];feature.restype=wintypes.BOOL
    numa=k.GetNumaHighestNodeNumber;numa.argtypes=[ctypes.POINTER(wintypes.DWORD)];numa.restype=wintypes.BOOL
    count=active(65535);groups=group();assert count and groups
    # Independent variable-length query first, then allocate exact returned
    # length instead of sharing ALTRA's bounded buffer implementation.
    size=wintypes.DWORD(0);assert not topology(0,None,ctypes.byref(size))
    assert 0<size.value<=1024*1024
    buf=ctypes.create_string_buffer(size.value);assert topology(0,buf,ctypes.byref(size))
    raw=buf.raw[:size.value];cursor=0;cls=collections.Counter();masks=collections.defaultdict(int)
    physical=0;logical=0
    while cursor<len(raw):
        relation,length=struct.unpack_from("<II",raw,cursor);assert relation==0 and length==48
        flags,eff=struct.unpack_from("<BB",raw,cursor+8);numgroups=struct.unpack_from("<H",raw,cursor+30)[0]
        mask,groupid=struct.unpack_from("<QH",raw,cursor+32);assert numgroups==1 and mask and groupid<groups and not masks[groupid]&mask
        assert bool(flags&1)==(mask.bit_count()>1)
        masks[groupid]|=mask;logical+=mask.bit_count();physical+=1;cls[eff]+=1;cursor+=length
    assert cursor==len(raw) and logical==count and active(65535)==count and group()==groups
    nid=wintypes.DWORD();ok=numa(ctypes.byref(nid));highest=nid.value if ok else None
    return {"scope":"windows-os-reported-active-system-topology","logical_cpus":logical,"physical_cores":physical,"processor_groups":groups,
            "efficiency_classes":[{"efficiency_class":e,"physical_cores":n} for e,n in sorted(cls.items())],
            "numa_highest_node_id":highest,"reported_features":{k:bool(feature(v)) for k,v in (WINDOWS_ARM64 if arm else WINDOWS_X64).items()}}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--binary",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();exe=a.binary.resolve();sha=hashlib.sha256(exe.read_bytes()).hexdigest()
    host=platform.system();arch=platform.machine().lower();arm=arch in ("arm64","aarch64")
    assert host in ("Windows","Darwin","Linux")
    report=json.loads(subprocess.check_output([str(exe),"doctor","--json"],timeout=30))
    assert report["build"]["sha256"]==sha and not report["opencl"]["execution_tested"]
    topology=report["desktop_cpu_topology"]
    if host=="Linux":assert topology is None;expected=None
    else:
        expected=windows_expected(arm) if host=="Windows" else mac_expected(arm)
        assert topology["available"] is True,topology
        assert all(topology[k]==v for k,v in expected.items()),(topology,expected)
        for key in ("numa_node_count","allowed_process_cpu_count","quota","energy_uj","compiled_profile"):assert topology[key] is None
        assert topology["isa_execution_qualified"] is False and topology["gpu_execution_qualified"] is False
    result={"schema":1,"kind":"actual-desktop-native-cpu-topology","passed":True,"binary_sha256":sha,"system":host,"process_arch":arch,"native":topology,"independent_os_observation":expected,"qualified_full_isa":False,"physical_hardware_inferred":False,"gpu_execution_qualified":False}
    with a.output.open("x") as f:json.dump(result,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
