#!/usr/bin/env python3
"""Independent Windows process EcoQoS proof, Linux/macOS fail-closed guard.
GetProcessInformation is documented for ProcessPowerThrottling; the thread
variant is intentionally not used because the corresponding readback is not
supported. Only this test's own disposable child is observed.
"""
import argparse,ctypes,hashlib,json,platform,shutil,subprocess,tempfile,time
from pathlib import Path
from verify_desktop_priority import Win, SHA, sha

def invoke(binary,*args,ok=True):
    r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=180)
    assert r.returncode==(0 if ok else 2),(args[:3],r.returncode,r.stderr[-1000:],r.stdout[:100])
    if not ok:assert not r.stdout and b"ALTRA cpu-ecoqos-applied " not in r.stderr
    return r

def policy_run(opts,mode="win-ecoqos"):
    return ["cpu-policy-run","inherit","1","inherit",mode,"cpu","cpu",*opts]

def verify(binary,model,result):
    bd=sha(binary);assert sha(model)==SHA
    system=platform.system()
    prompt=[1,9038,2501]*32
    opts=["--model",model,"--sha256",SHA,"--mode","scalar","--context",128,"--max-tokens",32,"--threads",1,"--ids",*prompt]
    if system!="Windows":
        invoke(binary,*policy_run(opts),ok=False)
        invoke(binary,*policy_run([str(x).replace(str(model),"/definitely/missing/altra-power-model.gguf") for x in opts]),ok=False)
        invoke(binary,"windows-power-observe",ok=False)
        assert sha(binary)==bd and sha(model)==SHA
        result.update({"wrong_target_refusals":3,"source_unchanged":True,"windows_runtime_qualified":False,"qualified":True})
        return
    assert platform.machine().lower() in ("amd64","x86_64")
    win=Win()
    class Power(ctypes.Structure):
        _fields_=[("version",win.w.DWORD),("control_mask",win.w.DWORD),("state_mask",win.w.DWORD)]
    assert ctypes.sizeof(Power)==12
    get=win.k.GetProcessInformation
    get.argtypes=[win.w.HANDLE,ctypes.c_int,ctypes.POINTER(Power),win.w.DWORD]
    get.restype=win.w.BOOL
    def observed(h,strict=True):
        p=Power(1,0,0)
        if not get(h,4,ctypes.byref(p),ctypes.sizeof(Power)):
            if strict:raise ctypes.WinError(ctypes.get_last_error())
            return None
        return {k:int(getattr(p,k)) for k,_ in Power._fields_}
    caller_before=observed(win.process())
    wanted={"version":1,"control_mask":1,"state_mask":1}
    result["caller_policy_before"]=caller_before
    with tempfile.TemporaryDirectory(prefix="altra-ecoqos-installed-") as d:
        installed=Path(d)/"altra.exe";shutil.copyfile(binary,installed)
        assert sha(installed)==bd
        baseline=invoke(installed,"generate",*opts).stdout
        assert len(baseline.split())>0
        short=invoke(
            installed,"generate","--model",model,"--sha256",SHA,"--mode","scalar","--context",128,"--max-tokens",8,"--threads",1,"--ids",1,9038,2501)
        assert list(map(int,short.stdout.split()))==[263,931,29892,727,471,263,2217,7826]
        # The standalone read-only command returns only the current process.
        observation=json.loads(invoke(installed,"windows-power-observe").stdout)
        assert observation["read_only"] and observation["energy_uj"] is None and not observation["host_settings_changed"]
        result["native_read_only_observation"]=observation
        proc=subprocess.Popen([str(installed),*map(str,policy_run(opts))],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=4)
        handles=[];samples=[];after_applied=False;after_restored=False;last=None
        try:
            th,ph,tid,before_priority=win.before(proc.pid);handles=[th,ph]
            before=observed(ph);result["independent_child_before"]=before
            assert before in ({"version":1,"control_mask":0,"state_mask":0},{"version":1,"control_mask":1,"state_mask":0}),(before,"No known mutable prior policy; cannot qualify a no-op")
            assert before_priority["class"] in (0x20,0x4000,0x40)
            assert win.resume(th)==1
            deadline=time.monotonic()+180
            # Poll the actual process object using only QUERY_LIMITED_INFORMATION.
            # Independent observation must catch both active and restored masks.
            # No injected sleep/barrier is added to the engine.
            while time.monotonic()<deadline:
                now=observed(ph,strict=False)
                if now is not None and now!=last:
                    samples.append({"monotonic_ns":time.monotonic_ns(),"policy":now,"class":int(win.cls(ph))})
                    last=now
                if now==wanted:after_applied=True
                if after_applied and now==before:after_restored=True
                if proc.poll() is not None:break
                time.sleep(.001)
            if proc.poll() is None:raise TimeoutError("Process policy generation exceeded 180s")
            stdout,stderr=proc.communicate(timeout=5)
            result["independent_child_samples"]=samples
            result["independent_active_policy_observed"]=after_applied
            result["independent_restoration_observed"]=after_restored
            result["exit"]=proc.returncode
            result["stdout_token_ids"]=list(map(int,stdout.split())) if proc.returncode==0 else []
            assert proc.returncode==0 and stdout==baseline,(proc.returncode,stderr[-3000:],stdout[:100])
            def receipt(prefix):
                rows=[json.loads(x[len(prefix):]) for x in stderr.splitlines() if x.startswith(prefix)]
                assert len(rows)==1,(prefix,stderr[-3000:])
                return rows[0]
            applied=receipt(b"ALTRA cpu-ecoqos-applied ");restored=receipt(b"ALTRA cpu-ecoqos-restored ")
            result["native_applied"]=applied;result["native_restored"]=restored
            assert after_applied and after_restored,samples
            assert all(x["class"]==before_priority["class"] for x in samples)
            assert applied["before"]==before and applied["applied"]==wanted and applied["explicit_transition"]
            assert applied["scope"]=="calling-process-windows-x64-tiny-scalar" and applied["os_readback_verified"]
            assert applied["process_priority_class"]==restored["process_priority_class"]==before_priority["class"]
            assert not any(applied[k] for k in ("fallback","other_processes_targeted","timer_resolution_changed","host_settings_changed"))
            assert applied["energy_uj"] is None
            assert restored["before"]==restored["restored"]==before and restored["same_process_policy_readback"]
            assert restored["explicit_restore"] and not restored["output_published"]
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
            for h in handles:assert win.close(h)
            proc.stdout.close();proc.stderr.close()
        negatives=[
            policy_run(opts,"win-ecoqos+timer"),policy_run(opts,"win-ecoqos-off"),policy_run(opts,"win-ecoqos-high"),
            policy_run(["fast" if x=="scalar" else x for x in opts]),
            policy_run(["0"*64 if x==SHA else x for x in opts]),
            policy_run(opts[:opts.index("--ids")]+["--ids",32000]),
            policy_run(["129" if x==128 else x for x in opts]),
        ]
        for i,change in [(1,"0"),(2,"2"),(3,"spread"),(5,"gpu"),(6,"gpu")]:
            args=policy_run(opts);args[i]=change;negatives.append(args)
        fake=Path(d)/"fake.gguf"
        with fake.open("wb") as f:f.truncate(model.stat().st_size)
        negatives.append(policy_run([fake if x==model else x for x in opts]))
        for args in negatives:invoke(installed,*args,ok=False)
        assert observed(win.process())==caller_before
        assert sha(model)==SHA and sha(installed)==bd and sha(binary)==bd
        result.update({"refusals":len(negatives),"caller_policy_unchanged":True,"source_unchanged":True,
                       "windows_runtime_qualified":True,"qualified":True,"energy_savings_qualified":False,
                       "physical_performance_claimed":False,"system_power_plan_changed":False})
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("binary","model","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();binary=a.binary.resolve(strict=True);model=a.model.resolve(strict=True)
    result={"schema":1,"binary_sha256":sha(binary),"model_sha256":sha(model),"platform":platform.system(),"architecture":platform.machine()}
    try:verify(binary,model,result)
    except Exception as e:result.update({"qualified":False,"failure":repr(e)})
    finally:a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
    raise SystemExit(0 if result.get("qualified") else 2)
