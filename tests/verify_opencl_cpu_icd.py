#!/usr/bin/env python3
"""Actual software CPU OpenCL, NOT physical GPU/automatic fallback."""
import argparse, hashlib, json, os, shutil, struct, subprocess, tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def f32(v):return struct.unpack("<f",struct.pack("<f",v))[0]
def bits(v):return struct.unpack("<I",struct.pack("<f",v))[0]
def sha(v):return hashlib.sha256(v).hexdigest()
def independent_cpu_device(env):
    # Query the actual selected ICD independently in a fresh Python process.
    # Device branding is not an OpenCL contract (PoCL need not prefix names).
    script = r"""
import ctypes as C,json
cl=C.CDLL('libOpenCL.so.1'); U=C.c_uint32; I=C.c_int32; S=C.c_size_t; P=C.c_void_p
cl.clGetPlatformIDs.argtypes=[U,C.POINTER(P),C.POINTER(U)];cl.clGetPlatformIDs.restype=I
cl.clGetDeviceIDs.argtypes=[P,C.c_uint64,U,C.POINTER(P),C.POINTER(U)];cl.clGetDeviceIDs.restype=I
cl.clGetDeviceInfo.argtypes=[P,U,S,P,C.POINTER(S)];cl.clGetDeviceInfo.restype=I
n=U();assert cl.clGetPlatformIDs(0,None,C.byref(n))==0 and n.value==1
platforms=(P*n.value)();assert cl.clGetPlatformIDs(n,platforms,None)==0
k=U();assert cl.clGetDeviceIDs(platforms[0],2,0,None,C.byref(k))==0 and k.value==1
devices=(P*k.value)();assert cl.clGetDeviceIDs(platforms[0],2,k,devices,None)==0
def get(key):
    z=S();assert cl.clGetDeviceInfo(devices[0],key,0,None,C.byref(z))==0 and 0<z.value<=4096
    buf=C.create_string_buffer(z.value);assert cl.clGetDeviceInfo(devices[0],key,z,buf,None)==0
    return buf.raw
def string(key):return get(key).split(b'\0',1)[0].decode('utf8','strict')
print(json.dumps({'device_name':string(0x102b),'driver_version':string(0x102d),'device_type':int.from_bytes(get(0x1000),'little'),'device_version':string(0x102f),'language_version':string(0x103d),'device_local_memory_bytes':int.from_bytes(get(0x1023),'little')}))
"""
    import sys
    return json.loads(subprocess.check_output([sys.executable,'-c',script],env=env,timeout=30))
def main():
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("tiny",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args();b=a.binary.resolve();m=a.tiny.resolve();raw=m.read_bytes()
    assert sha(raw)==SHA and os.uname().machine=="x86_64"
    md,ts,_,_,base,_=parse(raw);dims,code,off=ts["blk.0.attn_q.weight"];assert dims==(288,288) and code==8
    w=raw[base+off:base+off+612]
    def oracle(sign, matrix=w, rows=2):
        result=[]
        for row in range(rows):
            y=0.0
            for block,x in [(0,2.0*sign),(1,-2.0*sign)]:
                at=row*306+block*34
                scale,q=struct.unpack_from("<eb",matrix,at)
                y=f32(y+f32(f32(scale*q)*x))
            result.append(bits(y))
        return result
    packages={}
    for name,version in (("pocl-opencl-icd","5.0-2.1build3"),("libpocl2t64","5.0-2.1build3"),("libpocl2-common","5.0-2.1build3"),("ocl-icd-libopencl1","2.3.2-1build1")):
        found=subprocess.check_output(["dpkg-query","-W","-f=${Version}",name],text=True)
        assert found==version,(name,found);packages[name]=found
    pinned=Path("/etc/OpenCL/vendors/pocl.icd")
    assert pinned.is_file() and not pinned.is_symlink() and b"libpocl" in pinned.read_bytes()
    with tempfile.TemporaryDirectory(prefix="altra-opencl-cpu-") as td:
        d=Path(td);active=d/"active";empty=d/"empty";active.mkdir();empty.mkdir()
        shutil.copyfile(pinned,active/"pocl.icd")
        env={**os.environ,"OCL_ICD_VENDORS":str(active),"POCL_DEVICES":"pthread","POCL_KERNEL_CACHE":"0","POCL_CACHE_DIR":str(d/"cache"),"POCL_MAX_PTHREAD_COUNT":"2"}
        env.pop("OCL_ICD_FILENAMES",None)
        def call(*args,ok=True,e=env):
            r=subprocess.run([str(b),*map(str,args)],env=e,capture_output=True,timeout=120)
            assert (r.returncode==0)==ok,(args,r.returncode,r.stdout[:500],r.stderr[:1000]);return r
        # Explicit CPU ICD paths are not exposed as GPU capability by native engine.
        gpu=json.loads(call("gpu-qualify",ok=False).stdout)
        assert gpu=={"schema":1,"status":"hardware-unavailable","platforms":1,"devices":0,"fixture_passed":False}
        got=json.loads(call("opencl-cpu-q8-audit",m,SHA).stdout)
        assert got["backend"]=="opencl-software-cpu-diagnostic" and got["device_type"]==2
        assert not got["physical_gpu_executed"] and not got["automatic_fallback"]
        independent=independent_cpu_device(env)
        assert independent["device_type"]==2 and independent["device_name"] and independent["driver_version"]
        assert all(got[k]==independent[k] for k in ("device_name","driver_version","device_type")),(got,independent)
        assert got["reported_global_memory_bytes"]>=got["reported_max_allocation_bytes"]>=1152
        assert got["model_sha256"]==SHA and got["packed_sha256"]==sha(w)
        assert got["tensor"]=="blk.0.attn_q.weight" and (got["rows"],got["cols"])==(2,288)
        assert got["first_raw_f32_bits"]==oracle(1) and got["second_raw_f32_bits"]==oracle(-1)
        # Independently decode both actual four-row ranges, first GPU-prefix
        # and CPU-suffix overlapped, second controlled serial.
        ranges = raw[base+off:base+off+2448]
        expected_hybrid = oracle(1,ranges,8) + oracle(-1,ranges,8)
        assert got["hybrid_resident_raw_f32_bits"] == expected_hybrid
        assert got["hybrid_resident_admissions"] == 2 and got["hybrid_resident_dispatches"] == 4
        assert got["hybrid_resident_device_bytes"] == 3544 and got["hybrid_resident_host_bytes"] == 32
        assert got["hybrid_resident_context_reuses"] == 1 and got["hybrid_resident_program_reuses"] == 1
        assert got["hybrid_stable_index_preserved"] is True
        assert got["ordered_q8_hybrid_equal"] is True and got["ordered_q8_oversized_refused"] is True
        # Preserve the raw driver's reporting behavior explicitly. PoCL 5.0+debian
        # can report zero for automatic locals despite its separately checked
        # device capacity and required workgroup shape. No GPU gate is relaxed.
        local_reports=got["ordered_q8_kernel_local_report_bytes"]
        known_pocl=(independent["driver_version"]=="5.0+debian" and independent["device_version"].startswith("OpenCL 3.0 PoCL HSTR: ") and independent["language_version"]=="OpenCL C 1.2 PoCL")
        assert independent["device_local_memory_bytes"]>=1024
        assert len(local_reports)==2 and all(type(x) is int and 0<=x<=independent["device_local_memory_bytes"] and (x>=1024 or (x==0 and known_pocl)) for x in local_reports)
        def ordered_oracle(matrix, rows, cols):
            result=[]
            for phase in range(3):
                xs=[0.0 if phase==2 and i%5==0 else ((i*17+phase*11)%63-31)/32 for i in range(cols)]
                for row in range(rows):
                    total=0.0
                    for block in range(cols//32):
                        at=(row*(cols//32)+block)*34
                        scale=struct.unpack_from("<e",matrix,at)[0]
                        vals=struct.unpack_from("<32b",matrix,at+2)
                        dot=0.0
                        for i,q in enumerate(vals):
                            dot=f32(dot+f32(q*xs[block*32+i]))
                        total=f32(total+f32(scale*dot))
                    result.append(bits(total))
            return result
        assert got["ordered_q8_dense_288_bits"]==ordered_oracle(ranges,8,288)
        expanded=b"".join(ranges[((block*17+row*31)%72)*34:((block*17+row*31)%72)*34+34]
                          for row in range(2) for block in range(256))
        assert got["ordered_q8_dense_8192_bits"]==ordered_oracle(expanded,2,8192)

        assert got["successful_dispatches"]==2 and got["device_buffer_bytes"]==1772 and got["host_staging_bytes"]==8
        assert all(got[k] for k in ("native_cpu_reference_exact","bad_shape_preserved_output","under_budget_refused","all_release_statuses_successful"))
        # A second complete open/dispatch/close cycle; no stale queue reuse.
        assert json.loads(call("opencl-cpu-q8-audit",m,SHA).stdout)==got
        no_icd={**env,"OCL_ICD_VENDORS":str(empty)}
        assert not call("opencl-cpu-q8-audit",m,SHA,ok=False,e=no_icd).stdout
        assert not call("opencl-cpu-q8-audit",m,"0"*64,ok=False).stdout
        assert sha(m.read_bytes())==SHA
    receipt={**got,"status":"passed","official_ubuntu_packages":packages,"pocl_icd_config_sha256":sha(pinned.read_bytes()),
             "binary_sha256":sha(b.read_bytes()),"independent_python_raw_f32_exact":True,"independent_cl_device_info":independent,"repeat_after_release_exact":True,
             "no_icd_wrong_pin_refused":True,"gpu_qualification_refused_with_cpu_icd":True,"source_unchanged":True}
    wire=json.dumps(receipt,sort_keys=True);print(wire)
    if a.output:a.output.write_text(wire+"\n")
if __name__=="__main__":main()
