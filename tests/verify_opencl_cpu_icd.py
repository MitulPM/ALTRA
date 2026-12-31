#!/usr/bin/env python3
"""Actual software CPU OpenCL, NOT physical GPU/automatic fallback."""
import argparse, hashlib, json, os, shutil, struct, subprocess, tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def f32(v):return struct.unpack("<f",struct.pack("<f",v))[0]
def bits(v):return struct.unpack("<I",struct.pack("<f",v))[0]
def sha(v):return hashlib.sha256(v).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("binary",type=Path);p.add_argument("tiny",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args();b=a.binary.resolve();m=a.tiny.resolve();raw=m.read_bytes()
    assert sha(raw)==SHA and os.uname().machine=="x86_64"
    md,ts,_,_,base,_=parse(raw);dims,code,off=ts["blk.0.attn_q.weight"];assert dims==(288,288) and code==8
    w=raw[base+off:base+off+612]
    def oracle(sign):
        result=[]
        for row in range(2):
            y=0.0
            for block,x in [(0,2.0*sign),(1,-2.0*sign)]:
                at=row*306+block*34
                scale,q=struct.unpack_from("<eb",w,at)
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
        assert got["device_name"].startswith("pthread-") and got["driver_version"]
        assert got["reported_global_memory_bytes"]>=got["reported_max_allocation_bytes"]>=1152
        assert got["model_sha256"]==SHA and got["packed_sha256"]==sha(w)
        assert got["tensor"]=="blk.0.attn_q.weight" and (got["rows"],got["cols"])==(2,288)
        assert got["first_raw_f32_bits"]==oracle(1) and got["second_raw_f32_bits"]==oracle(-1)
        assert got["successful_dispatches"]==2 and got["device_buffer_bytes"]==1772 and got["host_staging_bytes"]==8
        assert all(got[k] for k in ("native_cpu_reference_exact","bad_shape_preserved_output","under_budget_refused","all_release_statuses_successful"))
        # A second complete open/dispatch/close cycle; no stale queue reuse.
        assert json.loads(call("opencl-cpu-q8-audit",m,SHA).stdout)==got
        no_icd={**env,"OCL_ICD_VENDORS":str(empty)}
        assert not call("opencl-cpu-q8-audit",m,SHA,ok=False,e=no_icd).stdout
        assert not call("opencl-cpu-q8-audit",m,"0"*64,ok=False).stdout
        assert sha(m.read_bytes())==SHA
    receipt={**got,"status":"passed","official_ubuntu_packages":packages,"pocl_icd_config_sha256":sha(pinned.read_bytes()),
             "binary_sha256":sha(b.read_bytes()),"independent_python_raw_f32_exact":True,"repeat_after_release_exact":True,
             "no_icd_wrong_pin_refused":True,"gpu_qualification_refused_with_cpu_icd":True,"source_unchanged":True}
    wire=json.dumps(receipt,sort_keys=True);print(wire)
    if a.output:a.output.write_text(wire+"\n")
if __name__=="__main__":main()
