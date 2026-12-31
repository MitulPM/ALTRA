#!/usr/bin/env python3
"""Actual repeated native CPU kernel calibration, durable exact-case readback."""
import hashlib,json,os,statistics,subprocess,sys,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def verify(binary,tiny,qwen):
    def call(*args,ok=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=120)
        assert (p.returncode==0)==ok,(args[:3],p.returncode,p.stdout[:200],p.stderr[-1000:])
        if not ok:assert not p.stdout
        return p.stdout
    def read_tensors(p):
        with p.open("rb") as f:return parse(f.read(16*1024*1024))[1]
    t=read_tensors(tiny);q=read_tensors(qwen)
    name="token_embd.weight";assert t[name][1]==8
    q4="blk.0.ffn_down.weight";assert t[q4][0][0]%256==0
    td= digest(tiny);qd=digest(qwen);bd=digest(binary)
    assert td=="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
    assert qd=="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
    cases=[(tiny,td,name,64,1,"decode-matvec","scalar",t[name]),(tiny,td,name,64,1,"decode-matvec","simd",t[name]),(tiny,td,name,256,1,"decode-matvec","simd",t[name]),(tiny,td,name,64,1,"prefill-batch4","tiled",t[name]),(tiny,td,name,256,1,"prefill-batch4","tiled-simd",t[name]),(qwen,qd,name,32,1,"decode-matvec","simd",q[name])]
    # The native guard is authoritative. Actual multi-worker evidence is
    # required on this known nine-CPU cloud fixture, not inferred.
    assert len(os.sched_getaffinity(0))>=2
    cases.append((tiny,td,name,256,2,"decode-matvec","parallel",t[name]))
    rows=[];dispatches=[]
    with tempfile.TemporaryDirectory(prefix="altra-calibration") as d:
        root=Path(d)
        derived=root/"derived-q4.gguf"
        call("requantize-gguf",tiny,derived,td,12,"allow-lossy",q4)
        dh=digest(derived);dt=read_tensors(derived);assert dt[q4][1]==12
        cases.extend([(derived,dh,q4,32,1,"decode-matvec","scalar",dt[q4]),(derived,dh,q4,32,1,"prefill-batch4","tiled",dt[q4])])
        for i,(model,sha,tensor,n,workers,phase,mode,desc) in enumerate(cases):
            path=root/f"{i}.altra-cpu-calibration.json"
            cmd=("calibrate-cpu-matrix",model,sha,tensor,n,workers,phase,mode,path)
            raw=call(*cmd);assert path.read_bytes()==raw and path.stat().st_mode&0o777==0o600
            receipt=json.loads(raw);p=receipt["payload"];k=p["key"]
            assert receipt["payload_sha256"]==hashlib.sha256(json.dumps(p,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
            assert k["model_sha256"]==sha and k["binary_sha256"]==bd and len(k["observed_hardware_sha256"])==64 and k["observed_isa"] and k["sampled_at"]
            assert (k["tensor"],k["rows"],k["workers"],k["phase"],k["mode"],k["width"],k["ggml_type"])==(tensor,n,workers,phase,mode,desc[0][0],desc[1])
            assert p["repeats"]==5 and p["warmup_pairs"]==1 and p["alternating_order"] and p["numeric_match"] and not p["auto_apply"]
            assert not p["whole_model_qualified"] and not p["gpu_qualified"]
            for kind in ("reference","candidate"):
                v=p[f"{kind}_ns"];assert len(v)==5 and all(type(x) is int and x>0 for x in v)
                assert (min(v),statistics.median(v),max(v))==(p[f"{kind}_min_ns"],p[f"{kind}_p50_ns"],p[f"{kind}_max_ns"])
            fast=mode!="scalar" and max(p["candidate_ns"])<min(p["reference_ns"])*.95
            expected=mode if fast else p["reference_mode"];assert p["selected"]==expected
            check=("check-cpu-matrix",path,model,tensor,n,workers,phase,mode,desc[0][0])
            result=json.loads(call(*check));assert result["exact_key_match"] and result["selected"]==expected
            assert result["receipt_sha256"]==hashlib.sha256(raw).hexdigest() and result["historical_samples_only"] and not result["auto_apply"]
            expected_cost=statistics.median(p["candidate_ns"] if fast else p["reference_ns"])
            assert result["cost_p50_ns"]==expected_cost
            run=("execute-cpu-matrix",path,hashlib.sha256(raw).hexdigest(),model,tensor,n,workers,phase,mode,desc[0][0])
            observed=json.loads(call(*run));assert observed["key"]==k and observed["receipt_sha256"]==run[2]
            assert observed["kind"]=="native-calibrated-cpu-operator-dispatch" and observed["selected"]==expected
            assert observed["selected_candidate"]==fast and observed["cost_samples_ns"]==p["candidate_ns" if fast else "reference_ns"]
            assert observed["cost_p50_ns"]==expected_cost and observed["actual_elapsed_ns"]>0
            assert observed["output_values"]==n*(4 if phase=="prefill-batch4" else 1)
            assert observed["live_numeric_parity"] and not observed["whole_graph_scheduler_consumed"] and not observed["physical_gpu_claimed"]
            assert len(observed["output_f32le_sha256"])==64 and len(observed["reference_f32le_sha256"])==64
            if mode!="simd" or not fast:assert observed["output_f32le_sha256"]==observed["reference_f32le_sha256"]
            repeat=json.loads(call(*run));assert repeat["output_f32le_sha256"]==observed["output_f32le_sha256"]
            wrong=list(run);wrong[2]="0"*64;call(*wrong,ok=False)
            wrong=list(run);wrong[5]=n+1;call(*wrong,ok=False)
            dispatches.append(observed)

            call(*cmd,ok=False);assert path.read_bytes()==raw
            mismatched=list(check);mismatched[4]=n+1;call(*mismatched,ok=False)
            rows.append(receipt)
        first=root/"0.altra-cpu-calibration.json"; before=first.read_bytes()
        # Tamper raw samples, stale model, explicit invalid width and permission.
        receipt=json.loads(before);receipt["payload"]["reference_ns"][0]+=1
        first.write_text(json.dumps(receipt,separators=(",",":"))+"\n")
        c=("check-cpu-matrix",first,tiny,name,64,1,"decode-matvec","scalar",t[name][0][0])
        call(*c,ok=False);first.write_bytes(before)
        live=("execute-cpu-matrix",first,hashlib.sha256(before).hexdigest(),tiny,name,64,1,"decode-matvec","scalar",t[name][0][0])
        badtime=json.loads(before);badtime["payload"]["key"]["sampled_at"]="2000-01-01T00:00:00Z"
        badtime["payload_sha256"]=hashlib.sha256(json.dumps(badtime["payload"],separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        stale=json.dumps(badtime,separators=(",",":"),ensure_ascii=False).encode()+b"\n"
        first.write_bytes(stale);x=list(live);x[2]=hashlib.sha256(stale).hexdigest();call(*x,ok=False);first.write_bytes(before)
        affinity=sorted(os.sched_getaffinity(0))
        one=subprocess.run(["taskset","-c",str(affinity[0]),str(binary),*map(str,live)],capture_output=True,timeout=60)
        assert one.returncode==2 and not one.stdout

        call("check-cpu-matrix",first,qwen,name,64,1,"decode-matvec","scalar",t[name][0][0],ok=False)
        first.chmod(0o644);call(*c,ok=False);first.chmod(0o600)
        bad=root/"bad.altra-cpu-calibration.json"
        call("calibrate-cpu-matrix",derived,dh,q4,32,1,"decode-matvec","simd",bad,ok=False);assert not bad.exists()
        call("calibrate-cpu-matrix",tiny,td,name,64,2,"prefill-batch4","tiled",bad,ok=False);assert not bad.exists()
        call("calibrate-cpu-matrix",tiny,"0"*64,name,64,1,"decode-matvec","scalar",bad,ok=False);assert not bad.exists()
        assert digest(tiny)==td and digest(qwen)==qd
    return dict(schema=1,binary_sha256=bd,actual_receipts=len(rows),native_kernel_samples=10*len(rows),exact_readback=True,refusal_count=4*len(rows)+8,actual_raw_receipts=rows,actual_calibrated_operator_dispatches=dispatches,derived_q4_model_sha256=dh,derived_from_official_tiny=True,whole_graph_scheduler_consumed=False,physical_gpu_claimed=False)

if __name__=="__main__":print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
