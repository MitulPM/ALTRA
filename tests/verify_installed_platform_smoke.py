#!/usr/bin/env python3
"""Actual manual portable install, Unicode/read-only GGUF, sparse >4GiB read-at."""
import argparse,ctypes,hashlib,json,os,platform,shutil,stat,struct,subprocess,tempfile
from pathlib import Path

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
IDS=[263,931,29892,727,471,263,2217,7826]
# Non-BMP, combining marks and non-Latin paths, no reserved NTFS characters.
DIR="ALTRA-नमस्ते-東京-😀-cafe\u0301"
WINDOWS=platform.system()=="Windows"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(exe,args,env,code=0):
    p=subprocess.run([str(exe),*map(str,args)],capture_output=True,env=env,timeout=120)
    assert p.returncode==code,(args[0],p.returncode,p.stderr.decode("utf-8",errors="replace")[:1200])
    if code and args[0]!="verify-model":assert p.stdout==b"",("refusal emitted unexpected successful payload",p.stdout[:200])
    return p.stdout
def win_api():
    from ctypes import wintypes
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    for name,argtypes,restype in (
        ("DeviceIoControl",[wintypes.HANDLE,wintypes.DWORD,wintypes.LPVOID,wintypes.DWORD,wintypes.LPVOID,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),wintypes.LPVOID],wintypes.BOOL),
        ("GetFileAttributesW",[wintypes.LPCWSTR],wintypes.DWORD),
        ("GetCompressedFileSizeW",[wintypes.LPCWSTR,ctypes.POINTER(wintypes.DWORD)],wintypes.DWORD)):
        f=getattr(k,name);f.argtypes=argtypes;f.restype=restype
    return k
def mark_sparse(path,f):
    if not WINDOWS:return
    import msvcrt
    from ctypes import wintypes
    k=win_api();actual=wintypes.DWORD()
    # FSCTL_SET_SPARSE, no output/input buffers. Do not extend file until
    # sparse state is verified, preventing a many-GiB real allocation.
    assert k.DeviceIoControl(msvcrt.get_osfhandle(f.fileno()),0x000900C4,None,0,None,0,ctypes.byref(actual),None),"native filesystem refused sparse marking"
    attr=k.GetFileAttributesW(str(path));assert attr!=0xffffffff and attr&0x200,"FILE_ATTRIBUTE_SPARSE_FILE absent"
def allocation(path):
    if WINDOWS:
        from ctypes import wintypes
        k=win_api();high=wintypes.DWORD();ctypes.set_last_error(0)
        low=k.GetCompressedFileSizeW(str(path),ctypes.byref(high))
        assert low!=0xffffffff or ctypes.get_last_error()==0,"cannot establish sparse allocated size"
        return (high.value<<32)+low
    assert hasattr(path.stat(),"st_blocks"),"physical allocation unavailable"
    return path.stat().st_blocks*512
def readonly(path):
    path.chmod(stat.S_IREAD if WINDOWS else 0o444)
    if WINDOWS:
        attrs=win_api().GetFileAttributesW(str(path));assert attrs!=0xffffffff and attrs&1,"readonly file attribute missing"
    else:assert path.stat().st_mode&0o222==0
def portable_install(binary,model,root):
    private=root/DIR;private.mkdir(mode=0o700)
    exe=private/("altra.exe" if WINDOWS else "altra")
    shutil.copyfile(binary,exe)
    if not WINDOWS:exe.chmod(0o555)
    dest=private/"módèle-モデル-🧠.gguf";shutil.copyfile(model,dest);readonly(dest)
    return private,exe,dest
def verify(a):
    assert platform.system() in ("Linux","Darwin","Windows")
    binary=a.binary.resolve();model=a.tiny.resolve();binsha=sha(binary);assert sha(model)==SHA
    source_before={str(x):{"sha256":sha(x),"size":x.stat().st_size,"mtime_ns":x.stat().st_mtime_ns} for x in (binary,model)}
    scratch=getattr(a,"scratch_root",None)
    if scratch is not None:
        scratch=scratch.resolve(strict=True);assert scratch.is_dir()
    with tempfile.TemporaryDirectory(prefix="altra-installed-platform-",dir=scratch) as temp:
        root=Path(temp);private,exe,dest=portable_install(binary,model,root)
        home=root/"home";home.mkdir();cache=root/"cache";cache.mkdir();sentinel=cache/"owner-file";sentinel.write_bytes(b"keep")
        env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","ALTRA_HTTP_TOKEN","BLOOD_RT_GUARD","BLOOD_RT_SCRUB")}
        env.update({"HOME":str(home),"USERPROFILE":str(home),"LOCALAPPDATA":str(home),"XDG_CACHE_HOME":str(cache)})
        assert sha(exe)==binsha and sha(dest)==SHA
        before_model=dest.stat()
        huge=private/"界-大きい-😀.gguf"
        try:
            assert run(exe,["version"],env).decode().strip()=="ALTRA 0.0.1 (development build)"
            d=json.loads(run(exe,["doctor","--json","--model",dest],env))
            assert d["build"]["sha256"]==binsha and d["model"]["artifact"]["sha256"]==SHA and not d["model"]["loaded"]
            assert not d["opencl"]["execution_tested"] and not d["qualification"]["gpu_execution_tested"]
            run(exe,["verify-model",dest,SHA],env)
            bad=json.loads(run(exe,["verify-model",dest,"0"*64],env,2));assert bad["expected_match"] is False and bad["runtime_validated"] is False and bad["sha256"]==SHA
            ids=list(map(int,run(exe,["run-ids",dest,"8","1","9038","2501"],env).split()));assert ids==IDS
            # Genuine bounded nonmodel sparse fixture with sentinel spanning
            # the 2**32 tensor-relative boundary; only read selected ranges.
            n=(1<<32)+8;name=b"large-f32";header=b"GGUF"+struct.pack("<IQQ",3,1,0)
            header+=struct.pack("<Q",len(name))+name+struct.pack("<IQIQ",1,n//4,0,0);header+=bytes((-len(header))%32)
            sentinel_bytes=b"highBOUNDARY"
            assert len(sentinel_bytes)==12
            # Measure a bounded *closed-file* probe. Some filesystems
            # preallocate extents while open; Apple documents delayed
            # zero-fill on non-sparse HFS+. Never extend a nonsparse file
            # based on OS name or on allocation before close.
            with huge.open("xb") as f:
                mark_sparse(huge,f);f.write(header)
                f.seek(len(header)+(16<<20));f.write(b"P");f.flush();os.fsync(f.fileno())
            probe_logical=huge.stat().st_size;probe_allocated=allocation(huge)
            sparse_available=probe_allocated<1024*1024 and probe_logical==len(header)+(16<<20)+1
            initial_probe={"method":"seek-write","logical_bytes":probe_logical,"allocated_bytes":probe_allocated,"sparse":sparse_available}
            probe_method="seek-write";alternate_probe=None
            # On Darwin only, try a second genuinely bounded closed-file
            # extension strategy before deciding the volume cannot provide
            # holes. Neither strategy extends beyond 16 MiB without proof.
            if platform.system()=="Darwin":
                huge.unlink();probe_method="truncate-write"
                with huge.open("xb") as f:
                    f.write(header);f.truncate(len(header)+(16<<20)+1);f.seek(len(header)+(16<<20));f.write(b"P");f.flush();os.fsync(f.fileno())
                probe_logical=huge.stat().st_size;probe_allocated=allocation(huge)
                sparse_available=probe_allocated<1024*1024 and probe_logical==len(header)+(16<<20)+1
                alternate_probe={"method":probe_method,"logical_bytes":probe_logical,"allocated_bytes":probe_allocated,"sparse":sparse_available}
                if not sparse_available and initial_probe["sparse"]:
                    huge.unlink();probe_method="seek-write"
                    with huge.open("xb") as f:
                        f.write(header);f.seek(len(header)+(16<<20));f.write(b"P");f.flush();os.fsync(f.fileno())
                    probe_logical=huge.stat().st_size;probe_allocated=allocation(huge)
                    sparse_available=probe_allocated<1024*1024 and probe_logical==len(header)+(16<<20)+1
            actual=[];allocated=None;logical=None;refusals=0;darwin_extension_steps=0
            if sparse_available:
                # Keep a conservative independent guard against filling a
                # runner with an unexpected nonsparse allocation (>4GiB).
                # Linux tmpfs can have less free, so only demand this guard
                # on Darwin, where the previous sparse probe failed.
                if platform.system()=="Darwin":
                    sparse_available=shutil.disk_usage(private).free>(5<<30)
            if sparse_available and platform.system()=="Darwin":
                # Expand in at most 64 MiB steps, closing and measuring each.
                # If holes unexpectedly stop being sparse, refuse before the
                # next step instead of risking a physical multi-GiB write.
                # Zero markers are never part of a nonzero expected sentinel.
                stop=len(header)+(1<<32)-4
                while huge.stat().st_size<stop:
                    end=min(stop,huge.stat().st_size+(64<<20))
                    with huge.open("r+b") as f:
                        if probe_method=="truncate-write":f.truncate(end)
                        else:f.seek(end-1);f.write(b"\0")
                        f.flush();os.fsync(f.fileno())
                    darwin_extension_steps+=1
                    if huge.stat().st_size!=end or allocation(huge)>=1024*1024:
                        sparse_available=False;break
            if sparse_available:
                with huge.open("r+b") as f:
                    f.seek(len(header)+(1<<32)-4);f.write(sentinel_bytes);f.flush();os.fsync(f.fileno())
                allocated=allocation(huge);assert huge.stat().st_size==len(header)+n and allocated<1024*1024,(allocated,huge.stat().st_size)
                readonly(huge);before_huge=huge.stat()
                for at,data in (((1<<32)-8,b"\0"*4),((1<<32)-4,sentinel_bytes),(1<<32,sentinel_bytes[4:])):
                    observed=json.loads(run(exe,["inspect-tensor-range",huge,name.decode(),at,len(data)],env))
                    assert observed=={"schema":1,"tensor":"large-f32","tensor_bytes":n,"tensor_relative_offset":at,"absolute_file_offset":len(header)+at,
                      "bytes_read":len(data),"sha256":hashlib.sha256(data).hexdigest(),"full_tensor_verified":False,"generation_admitted":False}
                    actual.append(observed)
                for at,count in ((n-1,2),(n,1),(1<<32,0),(1<<64,1)):
                    run(exe,["inspect-tensor-range",huge,name.decode(),at,count],env,2);refusals+=1
                after_huge=huge.stat();logical=after_huge.st_size
                assert after_huge.st_size==before_huge.st_size and after_huge.st_mtime_ns==before_huge.st_mtime_ns and allocation(huge)==allocated
            else:
                # This is an explicit partial capability receipt for a
                # Darwin runner, not success of the >4GiB range test.
                assert platform.system()=="Darwin",("filesystem sparse capability unavailable",probe_logical,probe_allocated)
                readonly(huge)
            after_model=dest.stat()
            assert before_model.st_size==after_model.st_size and before_model.st_mtime_ns==after_model.st_mtime_ns and sha(dest)==SHA and sha(exe)==binsha
            assert sentinel.read_bytes()==b"keep" and list(cache.iterdir())==[sentinel] and not list(home.iterdir())
            assert source_before=={str(x):{"sha256":sha(x),"size":x.stat().st_size,"mtime_ns":x.stat().st_mtime_ns} for x in (binary,model)}
            return {"schema":1,"kind":"actual-installed-platform-smoke","passed":sparse_available,"core_passed":True,"system":platform.system(),"arch":platform.machine(),
              "binary_sha256":binsha,"model_sha256":SHA,"actual_native_output_ids":ids,"manual_private_install":True,"archive_package_install_claim":False,
              "unicode_path_categories":["non-BMP","combining-mark","CJK","Devanagari"],"unicode_binary_model_path_verified":True,"unicode_binary_model_sparse_path_verified":sparse_available,"read_only_model_and_sparse":sparse_available,"read_only_model":True,
              "observed_opencl_status":d["opencl"]["status"],"gpu_execution_tested":False,"native_cpu_reference_generation":True,"physical_gpu_driver_absence_qualified":False,
              "sparse_probe_initial":initial_probe,"sparse_probe_alternate":alternate_probe,"darwin_guarded_extension_steps":darwin_extension_steps,"sparse_extension_method":probe_method if sparse_available else None,
              "sparse_probe_logical_bytes":probe_logical,"sparse_probe_allocated_bytes":probe_allocated,"large_sparse_range_qualified":sparse_available,"large_sparse_file_logical_bytes":logical,"large_sparse_file_allocated_bytes":allocated,"large_sparse_tensor_bytes":n if sparse_available else None,
              "actual_range_probes":actual,"range_boundary_refusals":refusals,"wrong_digest_refused":True,"source_and_private_cache_unchanged":True,
              "unsupported_physical_isa_execution_refusal_qualified":False,"cross_os_qualification_claim":False}
        finally:
            # Windows readonly files must be made deletable in disposable
            # copy alone; never change original uploaded or local model.
            for p in (dest,huge):
                if p.exists():p.chmod(stat.S_IWRITE|stat.S_IREAD if WINDOWS else 0o600)
            if exe.exists() and not WINDOWS:exe.chmod(0o700)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--binary",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--scratch-root",type=Path,help="explicit disposable verification volume root")
    a=p.parse_args();result=verify(a)
    with a.output.open("x") as f:json.dump(result,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(result,sort_keys=True))
