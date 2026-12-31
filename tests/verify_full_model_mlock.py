#!/usr/bin/env python3
"""Strict actual disposable Linux full-model mlock, not a small-file substitute."""
import argparse,hashlib,json,os,resource,subprocess,time
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
SIZE=26671328;CAP=64*1024**2
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def status(pid):
    return dict(line.split(":",1) for line in Path(f"/proc/{pid}/status").read_text().splitlines() if ":" in line)
def lck(pid):
    val=status(pid)["VmLck"].split();assert len(val)==2 and val[1]=="kB";return int(val[0])*1024
def mappings(pid,model):
    # Read exact file identity by kernel-reported dev/inode rather than path.
    st=model.stat();device=(os.major(st.st_dev),os.minor(st.st_dev));rows=[];cur=None
    for line in Path(f"/proc/{pid}/smaps").read_text().splitlines():
        parts=line.split()
        if len(parts)>=5 and "-" in parts[0] and ":" in parts[3]:
            if cur is not None:rows.append(cur)
            cur=None
            try:
                lo,hi=map(lambda x:int(x,16),parts[0].split("-"));dev=tuple(int(x,16) for x in parts[3].split(":"));inode=int(parts[4])
            except ValueError:continue
            if dev==device and inode==st.st_ino:
                cur={"file_offset_bytes":int(parts[2],16),"mapped_bytes":hi-lo,"locked_kb":None,"has_locked_flag":False}
        elif cur is not None:
            if line.startswith("Locked:"):
                v=line.split();assert v[2]=="kB";cur["locked_kb"]=int(v[1])
            elif line.startswith("VmFlags:"):cur["has_locked_flag"]="lo" in parts[1:]
    if cur is not None:rows.append(cur)
    return sorted(rows,key=lambda r:r["file_offset_bytes"])
def observed_full(rows,page):
    # Exact contiguous mmap coverage from offset0, including final page rounding;
    # VmFlags and smaps Locked both strengthen actual whole-span proof.
    cursor=0
    for row in rows:
        if not row["has_locked_flag"] or row["locked_kb"] is None or row["locked_kb"]*1024<row["mapped_bytes"] or row["file_offset_bytes"]!=cursor:return False
        cursor+=row["mapped_bytes"]
    return cursor==((SIZE+page-1)//page)*page
def verify(binary,model,result):
    assert os.environ.get("ALTRA_DISPOSABLE_MLOCK_WITNESS")=="1" and os.geteuid()!=0
    assert Path("/.dockerenv").exists(),"disposable Docker scope required"
    assert model.stat().st_size==SIZE and sha(model)==SHA
    initial={"model_sha256":sha(model),"binary_sha256":sha(binary),"uid":os.geteuid(),"rlimit":list(resource.getrlimit(resource.RLIMIT_MEMLOCK)),"parent_vmlck_bytes":lck("self")}
    result.update(initial)
    assert initial["rlimit"]==[CAP,CAP],"private container limit not granted"
    s=status("self");caps={k:int(s[k].strip(),16) for k in ("CapEff","CapPrm","CapBnd","CapAmb")}
    assert all(x==0 for x in caps.values()) and s["NoNewPrivs"].strip()=="1"
    result.update(capabilities=caps,no_new_privs=True,host_rlimit_mutated=False)
    page=os.sysconf("SC_PAGESIZE");assert page in (4096,16384,65536)
    rounded=((SIZE+65535)//65536)*65536;physical_round=((SIZE+page-1)//page)*page
    opts=["--model",model,"--sha256",SHA,"--context",128,"--max-tokens",32,"--mode","scalar","--threads",1]
    raw=["--ids",1,9038,2501]
    def cli(mode,limit=None):
        def prepare():
            if limit is not None:resource.setrlimit(resource.RLIMIT_MEMLOCK,(limit,limit))
        r=subprocess.run([str(binary),"generate",*map(str,opts),"--load-mode",mode,*map(str,raw)],preexec_fn=prepare,capture_output=True,timeout=120)
        return r
    base=cli("mmap");assert base.returncode==0 and base.stdout
    exact_ids=list(map(int,base.stdout.split()));assert exact_ids[:8]==[263,931,29892,727,471,263,2217,7826]
    result["ordinary_exact_ids"]=exact_ids
    refusals=[]
    for cap in (0,rounded-1):
        r=cli("mlock",cap);refusals.append({"hard_soft_memlock_bytes":cap,"exit":r.returncode,"stdout_bytes":len(r.stdout),"stderr_sha256":hashlib.sha256(r.stderr).hexdigest(),"specific_limit_refusal":b"RLIMIT_MEMLOCK" in r.stderr})
        assert r.returncode==2 and not r.stdout and b"RLIMIT_MEMLOCK" in r.stderr
    result["refusals"]=refusals
    p=subprocess.Popen([str(binary),"generate",*map(str,opts),"--load-mode","mlock",*map(str,raw)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    best=0;full=None;observations=0;deadline=time.monotonic()+120
    try:
        limits=resource.prlimit(p.pid,resource.RLIMIT_MEMLOCK);assert limits==(CAP,CAP)
        result["native_child_memlock_hard_soft"]=list(limits)
        while p.poll() is None and time.monotonic()<deadline:
            try:
                n=lck(p.pid);best=max(best,n);observations+=1
                if n>=physical_round and full is None:
                    rows=mappings(p.pid,model)
                    if observed_full(rows,page):full={"vmlck_bytes":n,"exact_file_mapping":rows}
            except (FileNotFoundError,ProcessLookupError,KeyError):pass
            time.sleep(.004)
        if p.poll() is None:
            p.kill();p.communicate();raise AssertionError("actual mlock generation timeout")
        out,err=p.communicate(timeout=5)
        result.update(native_exit=p.returncode,native_stdout_bytes=len(out),native_stderr_sha256=hashlib.sha256(err).hexdigest(),native_stdout_sha256=hashlib.sha256(out).hexdigest(),max_independent_vmlck_bytes=best,observations=observations,independent_full_mapping=full)
        assert p.returncode==0 and out==base.stdout,"actual native mlock output held"
        assert full is not None and best>=physical_round,"independent full locked mapping not observed"
        receipts=[json.loads(x.split(b"ALTRA manual-memory-state ",1)[1]) for x in err.splitlines() if x.startswith(b"ALTRA manual-memory-state ")]
        assert len(receipts)==1;receipt=receipts[0]
        assert receipt["effective_load_mode"]=="mlock" and receipt["requested_load_mode"]=="mlock" and receipt["actual_locked_delta_bytes"]>=SIZE and receipt["actual_locked_delta_bytes"]<=best
        assert receipt["fit_enforced"] and not receipt["fallback_occurred"] and receipt["effective_vram_bytes"]==0
        result.update(native_receipt=receipt,native_locked_generation_exact_ids=list(map(int,out.split())),native_process_exited=True)
    finally:
        if p.poll() is None:p.kill();p.communicate()
    assert initial["parent_vmlck_bytes"]==lck("self") and resource.getrlimit(resource.RLIMIT_MEMLOCK)==(CAP,CAP) and sha(model)==SHA and sha(binary)==initial["binary_sha256"]
    result.update(passed=True,unchanged_caller_and_artifacts=True,full_model_mlock_qualified=True,post_exit_explicit_unlock_independently_observed=False,no_gpu_or_speed_claim=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--binary",type=Path,required=True);p.add_argument("--tiny",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    result={"schema":1,"kind":"actual-disposable-linux-full-tiny-model-mlock","passed":False,"full_model_mlock_qualified":False}
    try:verify(a.binary.resolve(),a.tiny.resolve(),result)
    except Exception as e:
        result["held_type"]=type(e).__name__;result["held_reason"]=str(e) if isinstance(e,AssertionError) else "independent OS/process witness failed"
        raise
    finally:
        with a.output.open("x") as f:json.dump(result,f,indent=2);f.write("\n")
        print(json.dumps(result,sort_keys=True),flush=True)
