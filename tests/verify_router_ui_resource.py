#!/usr/bin/env python3
"""Actual native HTTP/UI route witness, not a browser or hardware test."""
import argparse,base64,hashlib,http.client,json,os,re,secrets,select,shlex,shutil,subprocess,tempfile,time
from pathlib import Path
TINY_SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN_SHA="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
B="/altra/v1/router/"
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(binary,*args):
    p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=120)
    assert p.returncode==0,(p.returncode,p.stderr[:1000])
    return p.stdout
def run(binary,tiny,qwen,expected_binary_sha):
    assert sha(binary)==expected_binary_sha
    assert sha(tiny)==TINY_SHA and sha(qwen)==QWEN_SHA
    with tempfile.TemporaryDirectory(prefix="altra-router-ui-http-") as td:
        d=Path(td);cat=d/"catalog";source=d/"story.gguf";shutil.copyfile(tiny,source)
        call(binary,"catalog-init",cat);call(binary,"catalog-add-reference",cat,"story",source,TINY_SHA);call(binary,"catalog-add-reference",cat,"assistant",qwen,QWEN_SHA)
        before={str(x.relative_to(cat)):sha(x) for x in cat.rglob("*") if x.is_file()}
        key=secrets.token_hex(32);total=0
        with tempfile.TemporaryFile() as log:
            child=subprocess.Popen([str(binary),"serve-local-router-ui",str(cat),"story",TINY_SHA,"assistant",QWEN_SHA,"0","256","60000"],env={**os.environ,"ALTRA_HTTP_TOKEN":key},stdout=log,stderr=log)
            try:
                deadline=time.monotonic()+20
                while time.monotonic()<deadline:
                    log.seek(0);m=re.search(rb"127\.0\.0\.1:(\d+); bearer required",log.read())
                    if m:break
                    assert child.poll() is None;time.sleep(.05)
                else:raise AssertionError("listener did not open")
                port=int(m[1]);base=f"http://127.0.0.1:{port}"
                def req(path,data=None,auth=True,status=200,origin=True,host=None):
                    nonlocal total
                    h={"Authorization":"Bearer "+key} if auth else {}
                    if data is not None:h["Content-Type"]="application/json"
                    if origin:h["Origin"]=base if origin is True else origin
                    if host is not None:h["Host"]=host
                    c=http.client.HTTPConnection("127.0.0.1",port,timeout=60)
                    try:
                        c.request("GET" if data is None else "POST",path,None if data is None else json.dumps(data),h)
                        r=c.getresponse();raw=r.read();headers=dict(r.getheaders());total+=1
                        assert r.status==status,(path,status,r.status)
                        assert key.encode() not in raw and str(d).encode() not in raw and str(qwen).encode() not in raw
                        assert headers["Cache-Control"]=="no-store" and "Access-Control-Allow-Origin" not in headers
                        return raw,headers
                    finally:c.close()
                def j(*a,**kw):return json.loads(req(*a,**kw)[0])
                html,h=req("/ui",auth=False,origin=False)
                script=re.search(rb"<script>(.*?)</script>",html,re.S)[1]
                assert "sha256-"+base64.b64encode(hashlib.sha256(script).digest()).decode() in h["Content-Security-Policy"]
                assert h["X-Frame-Options"]=="DENY" and b"story.gguf" not in html and TINY_SHA.encode() not in html and QWEN_SHA.encode() not in html
                for route in ("/ui/fit","/ui/presets","/ui/logs","/ui/preset-plans","/ui/advanced","/ui/resource-plans",B+"status"):
                    req(route,auth=False,status=401);req(route,origin="https://evil.invalid",status=403)
                req("/ui",auth=False,host="evil.invalid",status=400,origin=False)
                j(B+"select",{"alias":"story","sha256":QWEN_SHA},status=400)
                j(B+"select",{"alias":"story","sha256":TINY_SHA,"path":"/arbitrary"},status=400)
                j(B+"select",{"alias":"story","sha256":TINY_SHA},status=403,origin="https://evil.invalid")
                assert j(B+"status")["status"]=="unselected"
                assert j("/ui/presets")==json.loads(call(binary,"preset-catalog"))
                fit=j("/ui/fit");assert {(x["alias"],x["sha256"],x["status"]) for x in fit["profiles"]}=={("story",TINY_SHA,200),("assistant",QWEN_SHA,200)}
                assert all(x["fit"]["reservation"] is False for x in fit["profiles"])
                before_plan=j(B+"status");before_logs=j("/ui/logs")
                plan_rows=j("/ui/preset-plans")
                assert set(plan_rows)=={"schema","scope","plans"} and plan_rows["schema"]==1 and plan_rows["scope"]=="standalone-owner-local-generation"
                plans={x["preset"]:x for x in plan_rows["plans"]}
                assert len(plan_rows["plans"])==4 and set(plans)=={"exact","quiet","battery","low-memory"}
                expected_template=["altra","generate","--config","./altra-selected.profile","--model","./local-model.gguf","--sha256",TINY_SHA,"--max-tokens","3","--ids","1"]
                for name,expected_context in (("exact",4),("quiet",128),("battery",128),("low-memory",64)):
                    row=plans[name]
                    assert set(row)=={"alias","sha256","preset","profile","command_template","requested","fixed_graph_context_capacity","server_unchanged","execution_started"}
                    assert row["alias"]=="story" and row["sha256"]==TINY_SHA and row["server_unchanged"] is True and row["execution_started"] is False
                    assert row["fixed_graph_context_capacity"]==128
                    assert row["requested"]=={"threads":1,"mode":"scalar","context":expected_context,"max_tokens":3}
                    assert row["profile"]==call(binary,"config-example",name).decode()
                    assert shlex.split(row["command_template"])==expected_template
                assert j(B+"status")==before_plan and j("/ui/logs")==before_logs
                # Explicit owner action in disposable cwd. No execution in UI or hidden restart.
                plan=plans["low-memory"]
                profile=d/"altra-selected.profile";profile.write_text(plan["profile"])
                sample=d/"local-model.gguf";shutil.copyfile(tiny,sample)
                execution=subprocess.run([str(binary),*shlex.split(plan["command_template"])[1:]],cwd=d,capture_output=True,timeout=30)
                assert execution.returncode==0,(execution.returncode,execution.stderr[:500])
                assert [int(x) for x in execution.stdout.split()]==[9038,2501,263]
                state=json.loads(next(line.removeprefix("ALTRA feature-state ") for line in execution.stderr.decode().splitlines() if line.startswith("ALTRA feature-state ")))
                assert state["requested"]["context"]==64 and state["requested"]["threads"]==1 and state["requested"]["mode"]=="scalar" and state["requested"]["explicit_digest"] is True
                assert state["active"]["backend"]=="cpu" and state["active"]["worker_cap"]==1 and state["active"]["context_capacity"]==128
                # Wrong identity and altered source fail on same fixed command; no raw output.
                with sample.open("r+b") as f:f.write(b"BAD!")
                refused=subprocess.run([str(binary),*shlex.split(plan["command_template"])[1:]],cwd=d,capture_output=True,timeout=30)
                assert refused.returncode!=0 and not refused.stdout
                
                # Restore only disposable model before explicit owner-run diagnostics.
                shutil.copyfile(tiny,sample)
                advanced=j("/ui/advanced")
                assert set(advanced)=={"schema","scope","resources","policy","plan_scope","plans"}
                assert advanced["schema"]==1 and advanced["scope"]=="explicit-read-only-router-observation" and advanced["plan_scope"]=="standalone-owner-local-not-run"
                assert advanced["policy"]=={"backend":"cpu","worker_cap":1,"power_mode":"inherit","thermal_control":"not-active-fixed-router","os_settings_changed":False}
                resources=advanced["resources"]
                assert set(resources)=={"logical_cpus","cpu_quota_us","cpu_period_us","available_ram_upper_bound_bytes","process_rss_bytes","process_pss_bytes","process_peak_rss_bytes","on_ac","max_observed_zone_mC","powercap_counter_readable","interval_energy_uj"}
                for name in ("logical_cpus","cpu_quota_us","cpu_period_us","available_ram_upper_bound_bytes","process_rss_bytes","process_pss_bytes","process_peak_rss_bytes","max_observed_zone_mC"):
                    assert resources[name] is None or type(resources[name]) is int
                assert resources["on_ac"] is None or type(resources["on_ac"]) is bool
                assert type(resources["powercap_counter_readable"]) is bool and resources["interval_energy_uj"] is None
                assert resources["process_rss_bytes"]>0 and resources["process_peak_rss_bytes"]>0
                ap={x["alias"]:x for x in advanced["plans"]};assert len(advanced["plans"])==2 and set(ap)=={"story","assistant"}
                assert all(set(x)=={"alias","sha256","benchmark","calibration"} for x in ap.values())
                assert ap["story"]["sha256"]==TINY_SHA and ap["assistant"]["sha256"]==QWEN_SHA and ap["assistant"]["calibration"] is None
                for alias,kind,digest,mode,example in (("story","tiny",TINY_SHA,"scalar","1"),("assistant","qwen2",QWEN_SHA,"q8zen4","9707")):
                    assert shlex.split(ap[alias]["benchmark"])==["altra","bench-native",kind,"./local-model.gguf",digest,"128","3","1","1","json-telemetry",mode,example]
                bench=json.loads(subprocess.check_output([str(binary),*shlex.split(ap["story"]["benchmark"])[1:]],cwd=d,timeout=30))
                assert bench["status"]=="completed" and bench["model_sha256"]==TINY_SHA and bench["binary_sha256"]==expected_binary_sha and bench["backend"]=="cpu" and bench["external_comparison"] is False
                assert [x["phase"] for x in bench["samples"]]==["cold","warm"] and all(x["output_ids"]==[9038,2501,263] and x["request_elapsed_ns"]>0 for x in bench["samples"])
                assert "telemetry" in bench and bench["cold_os_page_cache_controlled"] is False
                cal=shlex.split(ap["story"]["calibration"]);assert cal==["altra","calibrate-cpu-matrix","./local-model.gguf",TINY_SHA,"token_embd.weight","64","1","decode-matvec","simd","/absolute/private-dir/result.altra-cpu-calibration.json"]
                receipt=d/"result.altra-cpu-calibration.json";cal[-1]=str(receipt)
                raw=subprocess.check_output([str(binary),*cal[1:]],cwd=d,timeout=30)
                assert raw==receipt.read_bytes() and receipt.stat().st_mode&0o777==0o600
                payload=json.loads(raw)["payload"]
                assert payload["numeric_match"] is True and payload["auto_apply"] is False and payload["whole_model_qualified"] is False and payload["gpu_qualified"] is False
                assert payload["key"]["model_sha256"]==TINY_SHA and payload["key"]["binary_sha256"]==expected_binary_sha and payload["repeats"]==5
                assert all(x>0 for x in payload["reference_ns"]+payload["candidate_ns"])
                # Existing private receipt is never replaced by the same command.
                refused=subprocess.run([str(binary),*cal[1:]],cwd=d,capture_output=True,timeout=30)
                assert refused.returncode!=0 and not refused.stdout and raw==receipt.read_bytes()
                assert sha(sample)==TINY_SHA and j(B+"status")==before_plan and j("/ui/logs")==before_logs
                
                modes=j("/ui/resource-plans")
                assert set(modes)=={"schema","scope","server_unchanged","execution_started","power_policy","plans"}
                assert modes["schema"]==1 and modes["scope"]=="standalone-owner-local-resource-policy" and modes["server_unchanged"] is True and modes["execution_started"] is False and modes["power_policy"]=="inherit-only"
                assert len(modes["plans"])==1
                mode=modes["plans"][0];assert set(mode)=={"alias","sha256","inherit","background","background_nice_increase","thermal"}
                assert mode["alias"]=="story" and mode["sha256"]==TINY_SHA and mode["background_nice_increase"]==5
                # Explicit owner-selected local files, exact fixed typed commands.
                prefix=["--model","./local-model.gguf","--sha256",TINY_SHA,"--context","128","--max-tokens","3","--threads","1","--mode","scalar"]
                inherit=["altra","generate",*prefix,"--power-profile","inherit","--thermal-limit","0","--ids","1"]
                assert shlex.split(mode["inherit"])==inherit
                inherited=subprocess.run([str(binary),*inherit[1:]],cwd=d,capture_output=True,timeout=30)
                assert inherited.returncode==0 and list(map(int,inherited.stdout.split()))==[9038,2501,263]
                opt=json.loads(next(x.removeprefix("ALTRA optimization-state ") for x in inherited.stderr.decode().splitlines() if x.startswith("ALTRA optimization-state ")))
                assert opt["power_profile"]=="inherit" and opt["thermal_limit_millideg_c"]==0 and opt["fallback"] is False
                owner_nice=os.getpriority(os.PRIO_PROCESS,0);server_nice=os.getpriority(os.PRIO_PROCESS,child.pid)
                bg=["altra","cpu-policy-run","inherit","1","inherit","nice+5","cpu","cpu",*prefix,"--ids","1"]
                assert shlex.split(mode["background"])==bg
                # Independent kernel live readback while child is executing, not a synthetic receipt.
                process=subprocess.Popen([str(binary),*bg[1:]],cwd=d,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                try:
                    applied=None
                    for _ in range(50):
                        assert select.select([process.stderr],[],[],10)[0],"native priority receipt timeout"
                        line=process.stderr.readline()
                        if not line:break
                        if line.startswith(b"ALTRA cpu-priority-applied "):
                            applied=json.loads(line.removeprefix(b"ALTRA cpu-priority-applied "));break
                    assert applied is not None and applied["tid"]==process.pid
                    proc_nice=int(Path(f"/proc/{process.pid}/task/{applied['tid']}/stat").read_text().rsplit(")",1)[1].split()[16])
                    kernel_nice=os.getpriority(os.PRIO_PROCESS,applied["tid"])
                    assert proc_nice==kernel_nice==owner_nice+5
                    out,rest=process.communicate(timeout=30)
                    assert process.returncode==0 and list(map(int,out.split()))==[9038,2501,263]
                finally:
                    if process.poll() is None:process.kill();process.communicate()
                done=json.loads(next(x.removeprefix("ALTRA cpu-priority-complete ") for x in rest.decode().splitlines() if x.startswith("ALTRA cpu-priority-complete ")))
                assert done["tid"]==applied["tid"] and applied["before_nice"]==owner_nice and applied["effective_nice"]==owner_nice+5 and applied["getpriority_and_proc_verified"] is True and applied["host_settings_changed"] is False and applied["other_threads_or_processes_changed"] is False and done["effective_nice"]==owner_nice+5 and done["verified_after_generation"] is True and done["expires_with_cli_process"] is True
                assert os.getpriority(os.PRIO_PROCESS,0)==owner_nice and os.getpriority(os.PRIO_PROCESS,child.pid)==server_nice
                assert [x["limit_millideg_c"] for x in mode["thermal"]]==[60000,70000,80000]
                held_thermal=[x for x in mode["thermal"] if not x["admitted_at_observation"]]
                for t in mode["thermal"]:
                    assert set(t)=={"limit_millideg_c","admitted_at_observation","command_template"}
                    expect_cmd=["altra","generate",*prefix,"--power-profile","inherit","--thermal-limit",str(t["limit_millideg_c"]),"--ids","1"]
                    if t["admitted_at_observation"]:assert shlex.split(t["command_template"])==expect_cmd
                    else:assert t["command_template"] is None
                if resources["max_observed_zone_mC"] is None:assert len(held_thermal)==3
                if held_thermal:
                    positive=inherit.copy();positive[positive.index("--thermal-limit")+1]=str(held_thermal[0]["limit_millideg_c"])
                    refused=subprocess.run([str(binary),*positive[1:]],cwd=d,capture_output=True,timeout=30)
                    assert refused.returncode==2 and not refused.stdout and b"thermal-limit-unobserved-or-exceeded" in refused.stderr
                assert sha(sample)==TINY_SHA and j(B+"status")==before_plan and j("/ui/logs")==before_logs
                sample.unlink();profile.unlink()
                assert j(B+"status")==before_plan and j("/ui/logs")==before_logs

                def wait(wanted,alias=None):
                    deadline=time.monotonic()+60
                    while time.monotonic()<deadline:
                        row=j(B+"status")
                        if row["status"]==wanted:
                            assert alias is None or row["selected_alias"]==alias
                            return row
                        time.sleep(.05)
                    raise AssertionError("expected state absent: "+wanted)
                def choose(alias,digest):
                    j(B+"select",{"alias":alias,"sha256":digest})
                    r=wait("ready",alias);assert r["selected_sha256"]==digest and r["resident_models"]==1
                    return r
                def generate(alias,digest,ids,expected):
                    r=j(B+"generate",{"alias":alias,"sha256":digest,"input_ids":ids,"max_tokens":3})
                    assert r["token_ids"]==expected and r["alias"]==alias
                def maps(p):return str(p) in Path(f"/proc/{child.pid}/maps").read_text()
                a=choose("story",TINY_SHA);assert a["load_count"]==1 and maps(source) and not maps(qwen)
                loaded=j("/ui/advanced");assert loaded["resources"]["process_rss_bytes"]>0 and j(B+"status")==a
                generate("story",TINY_SHA,[1],[9038,2501,263])
                b=choose("assistant",QWEN_SHA);assert b["load_count"]==2 and b["release_count"]==1 and maps(qwen) and not maps(source)
                generate("assistant",QWEN_SHA,[9707],[271,40,1079])
                replacement=d/"replacement";shutil.copyfile(source,replacement)
                with replacement.open("r+b") as f:f.write(b"BAD!")
                os.replace(replacement,source)
                j(B+"select",{"alias":"story","sha256":TINY_SHA},status=503)
                req("/ui/preset-plans",status=503)
                req("/ui/resource-plans",status=503)
                held={x["alias"]:x for x in j("/ui/advanced")["plans"]};assert held["story"]["benchmark"] is None and held["story"]["calibration"] is None and held["assistant"]==ap["assistant"]
                unchanged=j(B+"status");assert unchanged["selected_alias"]=="assistant" and unchanged["load_count"]==2 and unchanged["release_count"]==1 and maps(qwen)
                shutil.copyfile(tiny,replacement);os.replace(replacement,source)
                assert j("/ui/preset-plans")==plan_rows
                assert j("/ui/resource-plans")==modes
                assert {x["alias"]:x for x in j("/ui/advanced")["plans"]}==ap
                c=choose("story",TINY_SHA);assert c["load_count"]==3 and c["release_count"]==2 and maps(source) and not maps(qwen)
                generate("story",TINY_SHA,[1],[9038,2501,263])
                j(B+"unload",{});u=wait("unloaded");assert u["resident_models"]==0 and u["load_count"]==u["release_count"]==3 and not maps(source) and not maps(qwen)
                j(B+"generate",{"alias":"story","sha256":TINY_SHA,"input_ids":[1],"max_tokens":3},status=503)
                choose("story",TINY_SHA)
                ops=j("/ui/logs")
                assert set(ops)=={"schema","scope","persistent","limit","events"} and ops["schema"]==1 and ops["scope"]=="native-process-lifecycle" and ops["persistent"] is False and ops["limit"]==32
                events=ops["events"];assert 0<len(events)<=32 and all(set(e)=={"sequence","event"} for e in events)
                assert [e["sequence"] for e in events]==list(range(events[0]["sequence"],events[-1]["sequence"]+1))
                assert [e["event"] for e in events]==["Server started","Load started","Load completed","Generation completed","Model released","Load started","Load completed","Generation completed","Model released","Load started","Load completed","Generation completed","Model released","Load started","Load completed"]
                j(B+"stop",{});assert child.wait(timeout=10)==0
                assert before=={str(x.relative_to(cat)):sha(x) for x in cat.rglob("*") if x.is_file()}
                assert sha(binary)==expected_binary_sha and sha(tiny)==TINY_SHA and sha(qwen)==QWEN_SHA
                return {"schema":1,"status":"passed","binary_sha256":expected_binary_sha,"actual_native_http_ui":True,"actual_browser":False,"actual_model_sha256":[TINY_SHA,QWEN_SHA],"native_generation_outputs":[[9038,2501,263],[271,40,1079],[9038,2501,263]],"native_http_requests":total,"resource_native_inherited_ids":[9038,2501,263],"resource_native_background_ids":[9038,2501,263],"resource_background_before_nice":owner_nice,"resource_background_effective_nice":owner_nice+5,"resource_background_kernel_live_nice":kernel_nice,"resource_background_proc_live_nice":proc_nice,"resource_caller_and_server_priority_unchanged":True,"resource_actual_thermal_guard_refusal":bool(held_thermal),"resource_thermal_unavailable_ceiling_mC":[x["limit_millideg_c"] for x in held_thermal],"resource_no_os_power_mode_change":True,"advanced_actual_read_only_observation":resources,"advanced_loaded_rss_bytes":loaded["resources"]["process_rss_bytes"],"advanced_actual_benchmark_elapsed_ns":[x["request_elapsed_ns"] for x in bench["samples"]],"advanced_actual_calibration_reference_ns":payload["reference_ns"],"advanced_actual_calibration_candidate_ns":payload["candidate_ns"],"advanced_calibration_receipt_no_replace":True,"advanced_native_benchmark_and_calibration_no_server_mutation":True,"advanced_no_os_power_or_thermal_mode_change":True,"actual_standalone_preset_ids":[9038,2501,263],"actual_standalone_requested_context":64,"actual_standalone_fixed_context_capacity":128,"exact_four_native_plan_profiles":True,"unsupported_qwen_or_multithread_plan_absent":True,"tampered_plan_source_refused":True,"standalone_run_no_server_state_or_logs_change":True,"sampled_no_dual_mapping":True,"exact_csp_and_auth":True,"fit_is_not_reservation":True,"native_presets_and_fixed_logs":True,"inactive_tamper_preserved_other_resident":True,"unload_reselect_stop":True,"catalog_and_original_sources_unchanged":True}
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:child.wait(timeout=5)
                    except subprocess.TimeoutExpired:child.kill();child.wait()
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("binary","tiny","qwen"):p.add_argument(k,type=Path)
    p.add_argument("expected_binary_sha")
    a=p.parse_args()
    print(json.dumps(run(a.binary.resolve(),a.tiny.resolve(),a.qwen.resolve(),a.expected_binary_sha),sort_keys=True))
