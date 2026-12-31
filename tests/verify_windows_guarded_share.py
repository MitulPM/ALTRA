#!/usr/bin/env python3
"""Actual Windows read-share guard under independent cross-process Win32 operations."""
import argparse, ctypes as C, hashlib, json, os, pathlib, shutil, subprocess, tempfile, threading, queue
from ctypes import wintypes as W
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
SIZE=26671328
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    p=argparse.ArgumentParser()
    for k in ("binary","tiny","output"):p.add_argument("--"+k,required=True,type=pathlib.Path)
    a=p.parse_args();assert os.name=="nt" and C.sizeof(C.c_void_p)==8
    b=a.binary.resolve(strict=True);m=a.tiny.resolve(strict=True);assert m.stat().st_size==SIZE and digest(m)==SHA
    k=C.WinDLL("kernel32",use_last_error=True)
    create=k.CreateFileW;create.argtypes=[W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,W.HANDLE];create.restype=W.HANDLE
    close=k.CloseHandle;close.argtypes=[W.HANDLE];close.restype=W.BOOL
    delete=k.DeleteFileW;delete.argtypes=[W.LPCWSTR];delete.restype=W.BOOL
    move=k.MoveFileExW;move.argtypes=[W.LPCWSTR,W.LPCWSTR,W.DWORD];move.restype=W.BOOL
    mapping=k.CreateFileMappingW;mapping.argtypes=[W.HANDLE,C.c_void_p,W.DWORD,W.DWORD,W.DWORD,W.LPCWSTR];mapping.restype=W.HANDLE
    mapview=k.MapViewOfFile;mapview.argtypes=[W.HANDLE,W.DWORD,W.DWORD,W.DWORD,C.c_size_t];mapview.restype=C.c_void_p
    unmap=k.UnmapViewOfFile;unmap.argtypes=[C.c_void_p];unmap.restype=W.BOOL
    invalid=C.c_void_p(-1).value
    READ=0x80000000;WRITE=0x40000000;SHARE_ALL=7;OPEN_EXISTING=3;TRUNCATE_EXISTING=5
    def open_handle(path,access,disposition=OPEN_EXISTING):
        C.set_last_error(0)
        h=create(str(path),access,SHARE_ALL,None,disposition,0x80,None)
        return h,C.get_last_error()
    def run(*args,ok=True):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[-1000:])
        if not ok:assert not r.stdout and b"Windows guarded mapping ready" not in r.stderr
        return r
    prompt=[1,9038,2501];steps=8
    base=[int(x) for x in run("run-ids",m,steps,*prompt).stdout.split()]
    assert base==[263,931,29892,727,471,263,2217,7826]
    # Use only disposable local copies for hostile modifications / lock tests.
    with tempfile.TemporaryDirectory(prefix="altra-win-share-") as td:
        d=pathlib.Path(td);src=d/"disposable-α.gguf";shutil.copyfile(m,src)
        alias=d/"hardlink.gguf";os.link(src,alias)
        replacement=d/"replacement.gguf";shutil.copyfile(m,replacement)
        renamed=d/"renamed.gguf"
        assert digest(src)==SHA
        # A live writable handle conflicts with the new deny-write share.
        writer,_=open_handle(src,WRITE);assert writer not in (0,None,invalid)
        try:run("windows-guarded-run",src,SHA,steps,0,*prompt,ok=False)
        finally:assert close(writer)
        # The documented conflict also covers a surviving writable section,
        # independently of the original writable descriptor.
        writer,_=open_handle(src,READ|WRITE);assert writer not in (0,None,invalid)
        section=mapping(writer,None,4,0,0,None) # PAGE_READWRITE
        assert section not in (0,None,invalid)
        view=mapview(section,2,0,0,4096) # FILE_MAP_WRITE, genuine live writable view
        assert view
        assert close(writer)
        try:run("windows-guarded-run",src,SHA,steps,0,*prompt,ok=False)
        finally:assert unmap(view);assert close(section)
        proc=subprocess.Popen([str(b),"windows-guarded-run",str(src),SHA,str(steps),"5000",*map(str,prompt)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        marks=queue.Queue()
        def reader():
            while True:
                line=proc.stderr.readline()
                marks.put(line)
                if not line or b"Windows guarded mapping ready" in line:return
        threading.Thread(target=reader,daemon=True).start()
        refused={}
        try:
            while True:
                line=marks.get(timeout=45)
                assert line,(proc.poll(),"no ready")
                if b"Windows guarded mapping ready" in line:break
            assert proc.poll() is None
            # Native sharing violation 32 on incompatible opens, including
            # alternate hardlink to the same underlying file object.
            for label,path,disposition in [("write_open",src,OPEN_EXISTING),("truncate_open",src,TRUNCATE_EXISTING),("hardlink_write_open",alias,OPEN_EXISTING)]:
                h,err=open_handle(path,WRITE,disposition)
                if h not in (0,None,invalid):close(h);raise AssertionError((label,"unexpected writer"))
                assert err==32,(label,err);refused[label]=err
            # Ordinary compatible reader remains available.
            readh,err=open_handle(src,READ);assert readh not in (0,None,invalid),(readh,err)
            assert close(readh)
            for label,op in [("delete",lambda:delete(str(src))),("rename",lambda:move(str(src),str(renamed),0)),("replace",lambda:move(str(replacement),str(src),1))]:
                C.set_last_error(0);success=op();err=C.get_last_error()
                assert not success and err in (5,32),(label,success,err)
                refused[label]=err
            assert proc.poll() is None and src.stat().st_size==SIZE and not renamed.exists() and replacement.exists()
            out,err=proc.communicate(timeout=120)
            assert proc.returncode==0,(proc.returncode,err[-1500:],out[:500])
            row=json.loads(out)
            assert row["token_ids"]==base and row["sha256"]==SHA and row["artifact_bytes"]==SIZE
            assert row["share_read_only"] and row["deny_write_delete_handle_live"] and row["mapped_file_identity_exact"]
            assert not row["immutable_snapshot"] and not row["source_modified_by_engine"]
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
        assert digest(src)==digest(alias)==digest(replacement)==SHA
        # Same actual Win32 calls become usable after guard teardown. Write
        # actual changed bytes then restore on the disposable file only.
        writer,_=open_handle(src,WRITE);assert writer not in (0,None,invalid);assert close(writer)
        with src.open("r+b") as f:
            value=f.read(1);f.seek(0);f.write(bytes([value[0]^1]));f.flush()
            f.seek(0);f.write(value);f.flush()
        assert move(str(src),str(renamed),0) and move(str(renamed),str(src),0)
        assert move(str(replacement),str(src),1)
        assert digest(src)==SHA and digest(alias)==SHA
        # Explicit unsupported shapes and wrong actual payload are refused.
        for args in [(src,"0"*64,1,0,1),(src,SHA,0,0,1),(src,SHA,1,5001,1),(src,SHA,1,0,32000),
                     ("relative.gguf",SHA,1,0,1),(str(src)+":stream",SHA,1,0,1)]:run("windows-guarded-run",*args,ok=False)
        with src.open("r+b") as f:f.seek(-1,os.SEEK_END);v=f.read(1);f.seek(-1,os.SEEK_END);f.write(bytes([v[0]^1]))
        run("windows-guarded-run",src,SHA,1,0,1,ok=False)
        with src.open("r+b") as f:f.seek(-1,os.SEEK_END);f.write(v)
        assert digest(src)==SHA
        final=json.loads(run("windows-guarded-run",src,SHA,steps,0,*prompt).stdout)
        assert final==row
    assert digest(m)==SHA
    result={"status":"pass","binary_sha256":digest(b),"original_sha256":SHA,"external_win32_refusals":refused,"existing_writer_refused":True,"existing_writable_mapping_refused":True,"unicode_source_path":True,"compatible_external_reader":True,"guard_release_write_rename_replace_recovered":True,"wrong_payload_and_cli_refusals":7,"exact_native_tokens":base,"retained_file_identity_exact":True,"original_unchanged":True,"immutable_snapshot":False,"cross_platform_or_admin_raw_device_claim":False}
    a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
if __name__=="__main__":main()
