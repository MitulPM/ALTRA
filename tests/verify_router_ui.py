#!/usr/bin/env python3
"""Actual optional browser on existing exact-pinned two-model router."""
import argparse,base64,hashlib,http.client,json,os,re,secrets,shlex,shutil,subprocess,tempfile,time
from pathlib import Path
from verify_catalog_lifecycle import call,TINY_SHA,QWEN_SHA
B="/altra/v1/router/"
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(binary,tiny,qwen,browser):
    assert sha(tiny)==TINY_SHA and sha(qwen)==QWEN_SHA
    with tempfile.TemporaryDirectory(prefix="altra-router-ui-") as td:
        d=Path(td);cat=d/"catalog";source=d/"story.gguf";shutil.copyfile(tiny,source)
        call(binary,"catalog-init",cat);call(binary,"catalog-add-reference",cat,"story",source,TINY_SHA);call(binary,"catalog-add-reference",cat,"assistant",qwen,QWEN_SHA)
        before={str(x.relative_to(cat)):sha(x) for x in cat.rglob("*") if x.is_file()}
        key=secrets.token_hex(32)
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
                def req(path,data=None,auth=True,status=200,origin=None,host=None):
                    h={"Authorization":"Bearer "+key} if auth else {}
                    if data is not None:h["Content-Type"]="application/json"
                    if origin is not None:h["Origin"]=origin
                    if host is not None:h["Host"]=host
                    c=http.client.HTTPConnection("127.0.0.1",port,timeout=60)
                    try:
                        c.request("GET" if data is None else "POST",path,None if data is None else json.dumps(data),h)
                        r=c.getresponse();raw=r.read();headers=dict(r.getheaders())
                        assert r.status==status,(path,status,r.status,raw[:500])
                        assert key.encode() not in raw and headers["Cache-Control"]=="no-store" and "Access-Control-Allow-Origin" not in headers
                        return raw,headers
                    finally:c.close()
                def j(*a,**kw):return json.loads(req(*a,**kw)[0])
                html,h=req("/ui",auth=False)
                script=re.search(rb"<script>(.*?)</script>",html,re.S)[1]
                assert "sha256-"+base64.b64encode(hashlib.sha256(script).digest()).decode() in h["Content-Security-Policy"]
                assert h["X-Frame-Options"]=="DENY" and b"story.gguf" not in html and TINY_SHA.encode() not in html and QWEN_SHA.encode() not in html
                for route in ("/ui/fit","/ui/presets","/ui/logs","/ui/preset-plans","/ui/advanced","/ui/resource-plans",B+"status"):
                    req(route,auth=False,status=401);req(route,origin="https://evil.invalid",status=403)
                req("/ui",auth=False,host="evil.invalid",status=400)
                j(B+"select",{"alias":"story","sha256":QWEN_SHA},status=400,origin=base)
                j(B+"select",{"alias":"story","sha256":TINY_SHA,"path":"/arbitrary"},status=400,origin=base)
                j(B+"select",{"alias":"story","sha256":TINY_SHA},status=403,origin="https://evil.invalid")
                assert j(B+"status")["status"]=="unselected"
                assert j("/ui/presets")==json.loads(call(binary,"preset-catalog"))
                fit=j("/ui/fit");assert {(x["alias"],x["sha256"],x["status"]) for x in fit["profiles"]}=={("story",TINY_SHA,200),("assistant",QWEN_SHA,200)}
                assert all(x["fit"]["reservation"] is False for x in fit["profiles"])
                # Explicit preparation must not activate or load either server model.
                before_plan=j(B+"status")
                plan_rows=j("/ui/preset-plans")
                assert plan_rows["schema"]==1 and plan_rows["scope"]=="standalone-owner-local-generation"
                plans={x["preset"]:x for x in plan_rows["plans"]}
                assert set(plans)=={"exact","quiet","battery","low-memory"}
                for name,expected_context in (("exact",4),("quiet",128),("battery",128),("low-memory",64)):
                    row=plans[name]
                    assert row["alias"]=="story" and row["sha256"]==TINY_SHA and row["server_unchanged"] is True and row["execution_started"] is False
                    assert row["fixed_graph_context_capacity"]==128
                    assert row["requested"]=={"threads":1,"mode":"scalar","context":expected_context,"max_tokens":3}
                    assert row["profile"]==call(binary,"config-example",name).decode()
                assert j(B+"status")==before_plan
                plan=plans["low-memory"]
                # Use the exact returned profile and command, never shell-eval.
                # The owner explicitly supplies the two local files; model source is a disposable copy.
                profile=d/"altra-selected.profile";profile.write_text(plan["profile"])
                sample=d/"local-model.gguf";shutil.copyfile(tiny,sample)
                argv=shlex.split(plan["command_template"])
                assert argv==["altra","generate","--config","./altra-selected.profile","--model","./local-model.gguf","--sha256",TINY_SHA,"--max-tokens","3","--ids","1"]
                execution=subprocess.run([str(binary),*argv[1:]],cwd=d,capture_output=True,timeout=30)
                assert execution.returncode==0,(execution.returncode,execution.stderr[:1500])
                assert [int(x) for x in execution.stdout.split()]==[9038,2501,263],execution.stdout
                state=json.loads(next(line.removeprefix("ALTRA feature-state ") for line in execution.stderr.decode().splitlines() if line.startswith("ALTRA feature-state ")))
                assert state["requested"]["context"]==64 and state["requested"]["threads"]==1 and state["requested"]["mode"]=="scalar" and state["requested"]["explicit_digest"] is True
                assert state["active"]["backend"]=="cpu" and state["active"]["worker_cap"]==1 and state["active"]["context_capacity"]==128
                assert sha(sample)==TINY_SHA and j(B+"status")==before_plan

                advanced_raw,_=req("/ui/advanced");assert str(d).encode() not in advanced_raw and str(qwen).encode() not in advanced_raw
                advanced=json.loads(advanced_raw);assert advanced["schema"]==1 and advanced["scope"]=="explicit-read-only-router-observation" and advanced["plan_scope"]=="standalone-owner-local-not-run"
                assert advanced["policy"]=={"backend":"cpu","worker_cap":1,"power_mode":"inherit","thermal_control":"not-active-fixed-router","os_settings_changed":False}
                resources=advanced["resources"]
                for name in ("logical_cpus","cpu_quota_us","cpu_period_us","available_ram_upper_bound_bytes","process_rss_bytes","process_pss_bytes","process_peak_rss_bytes","max_observed_zone_mC"):
                    assert resources[name] is None or type(resources[name]) is int
                assert resources["on_ac"] in (None,True,False) and type(resources["powercap_counter_readable"]) is bool and resources["interval_energy_uj"] is None
                assert resources["process_rss_bytes"]>0 and resources["process_peak_rss_bytes"]>0
                ap={x["alias"]:x for x in advanced["plans"]};assert set(ap)=={"story","assistant"}
                assert ap["story"]["sha256"]==TINY_SHA and ap["assistant"]["sha256"]==QWEN_SHA and ap["assistant"]["calibration"] is None
                for alias,kind,digest,mode,example in (("story","tiny",TINY_SHA,"scalar","1"),("assistant","qwen2",QWEN_SHA,"q8zen4","9707")):
                    assert shlex.split(ap[alias]["benchmark"])==["altra","bench-native",kind,"./local-model.gguf",digest,"128","3","1","1","json-telemetry",mode,example]
                bench=json.loads(subprocess.check_output([str(binary),*shlex.split(ap["story"]["benchmark"])[1:]],cwd=d,timeout=30))
                assert bench["status"]=="completed" and bench["model_sha256"]==TINY_SHA and bench["binary_sha256"]==sha(binary) and bench["backend"]=="cpu" and bench["external_comparison"] is False
                assert [x["phase"] for x in bench["samples"]]==["cold","warm"] and all(x["output_ids"]==[9038,2501,263] and x["request_elapsed_ns"]>0 for x in bench["samples"])
                assert "telemetry" in bench and bench["cold_os_page_cache_controlled"] is False
                cal=shlex.split(ap["story"]["calibration"]);assert cal==["altra","calibrate-cpu-matrix","./local-model.gguf",TINY_SHA,"token_embd.weight","64","1","decode-matvec","simd","/absolute/private-dir/result.altra-cpu-calibration.json"]
                receipt=d/"result.altra-cpu-calibration.json";cal[-1]=str(receipt)
                raw=subprocess.check_output([str(binary),*cal[1:]],cwd=d,timeout=30)
                assert raw==receipt.read_bytes() and receipt.stat().st_mode&0o777==0o600
                payload=json.loads(raw)["payload"]
                assert payload["numeric_match"] is True and payload["auto_apply"] is False and payload["whole_model_qualified"] is False and payload["gpu_qualified"] is False
                assert payload["key"]["model_sha256"]==TINY_SHA and payload["key"]["binary_sha256"]==sha(binary) and payload["repeats"]==5
                assert all(x>0 for x in payload["reference_ns"]+payload["candidate_ns"])
                assert sha(sample)==TINY_SHA and j(B+"status")==before_plan

                resources_raw,_=req("/ui/resource-plans");assert str(d).encode() not in resources_raw and str(qwen).encode() not in resources_raw
                modes=json.loads(resources_raw)
                assert modes["schema"]==1 and modes["scope"]=="standalone-owner-local-resource-policy" and modes["server_unchanged"] is True and modes["execution_started"] is False and modes["power_policy"]=="inherit-only"
                assert len(modes["plans"])==1
                mode=modes["plans"][0];assert mode["alias"]=="story" and mode["sha256"]==TINY_SHA and mode["background_nice_increase"]==5
                prefix=["--model","./local-model.gguf","--sha256",TINY_SHA,"--context","128","--max-tokens","3","--threads","1","--mode","scalar"]
                inherit=["altra","generate",*prefix,"--power-profile","inherit","--thermal-limit","0","--ids","1"]
                assert shlex.split(mode["inherit"])==inherit
                inherited=subprocess.run([str(binary),*inherit[1:]],cwd=d,capture_output=True,timeout=30)
                assert inherited.returncode==0 and list(map(int,inherited.stdout.split()))==[9038,2501,263]
                opt=json.loads(next(x.removeprefix("ALTRA optimization-state ") for x in inherited.stderr.decode().splitlines() if x.startswith("ALTRA optimization-state ")))
                assert opt["power_profile"]=="inherit" and opt["thermal_limit_millideg_c"]==0 and opt["fallback"] is False
                owner_nice=os.getpriority(os.PRIO_PROCESS,0)
                bg=["altra","cpu-policy-run","inherit","1","inherit","nice+5","cpu","cpu",*prefix,"--ids","1"]
                assert shlex.split(mode["background"])==bg
                background=subprocess.run([str(binary),*bg[1:]],cwd=d,capture_output=True,timeout=30)
                assert background.returncode==0 and list(map(int,background.stdout.split()))==[9038,2501,263]
                lines=background.stderr.decode().splitlines()
                applied=json.loads(next(x.removeprefix("ALTRA cpu-priority-applied ") for x in lines if x.startswith("ALTRA cpu-priority-applied ")))
                done=json.loads(next(x.removeprefix("ALTRA cpu-priority-complete ") for x in lines if x.startswith("ALTRA cpu-priority-complete ")))
                assert applied["before_nice"]==owner_nice and applied["effective_nice"]==owner_nice+5 and applied["getpriority_and_proc_verified"] is True and applied["host_settings_changed"] is False and applied["other_threads_or_processes_changed"] is False and done["effective_nice"]==owner_nice+5 and done["verified_after_generation"] is True and done["expires_with_cli_process"] is True
                assert os.getpriority(os.PRIO_PROCESS,0)==owner_nice
                assert [x["limit_millideg_c"] for x in mode["thermal"]]==[60000,70000,80000]
                held_thermal=[x for x in mode["thermal"] if not x["admitted_at_observation"]]
                for t in mode["thermal"]:
                    expect_cmd=["altra","generate",*prefix,"--power-profile","inherit","--thermal-limit",str(t["limit_millideg_c"]),"--ids","1"]
                    if t["admitted_at_observation"]:assert shlex.split(t["command_template"])==expect_cmd
                    else:assert t["command_template"] is None
                if resources["max_observed_zone_mC"] is None:assert len(held_thermal)==3
                if held_thermal:
                    # Real local native guard: the same declined ceiling, not a fake sensor.
                    positive=inherit.copy();positive[positive.index("--thermal-limit")+1]=str(held_thermal[0]["limit_millideg_c"])
                    refused=subprocess.run([str(binary),*positive[1:]],cwd=d,capture_output=True,timeout=30)
                    assert refused.returncode==2 and not refused.stdout and b"thermal-limit-unobserved-or-exceeded" in refused.stderr
                assert sha(sample)==TINY_SHA and j(B+"status")==before_plan
                sample.unlink()

                from playwright.sync_api import sync_playwright,expect
                with sync_playwright() as pw:
                    b=pw.chromium.launch(executable_path=str(browser),headless=True,chromium_sandbox=True)
                    try:
                        page=b.new_page();outside=[];errs=[]
                        page.on("pageerror",lambda e:errs.append(str(e)))
                        page.on("request",lambda r:outside.append(r.url) if not r.url.startswith(base+"/") else None)
                        page.goto(base+"/ui")
                        page.keyboard.press("Tab");expect(page.get_by_label("Local bearer token")).to_be_focused()
                        page.get_by_label("Local bearer token").fill("bad");page.get_by_role("button",name="Connect",exact=True).click();expect(page.locator("#notice")).to_have_text("Authorization refused")
                        page.get_by_label("Local bearer token").fill(key);page.get_by_role("button",name="Connect",exact=True).click();expect(page.locator("#state")).to_have_text("unselected")
                        expect(page.get_by_label("Model to load")).to_be_enabled()
                        page.get_by_label("Preset",exact=True).select_option("low-memory");expect(page.locator("#preset-profile")).to_contain_text("context=64")
                        page.get_by_label("Model to load").select_option("assistant")
                        page.get_by_role("button",name="Prepare standalone run").click()
                        expect(page.locator("#notice")).to_have_text("No qualified standalone run for this model and preset")
                        expect(page.locator("#run-panel")).to_be_hidden()
                        page.get_by_label("Model to load").select_option("story")
                        page.get_by_role("button",name="Prepare standalone run").click()
                        expect(page.locator("#run-panel")).to_be_visible()
                        expect(page.locator("#run-settings")).to_have_text("Requested context 64 · 1 worker · scalar · fixed Tiny capacity 128")
                        expect(page.locator("#run-command")).to_have_text(plan["command_template"])
                        expect(page.get_by_role("button",name="Copy command template")).to_be_enabled()
                        assert j(B+"status")["status"]=="unselected"
                        expect(page.locator("#advanced-result")).to_be_hidden()
                        page.get_by_text("Advanced runtime & diagnostics",exact=True).click()
                        page.get_by_role("button",name="Inspect runtime").click()
                        expect(page.locator("#advanced-result")).to_be_visible()
                        expect(page.locator("#advanced-policy")).to_contain_text("inherited OS power policy")
                        expect(page.locator("#advanced-sensors")).to_contain_text("interval energy: Unknown")
                        expect(page.locator("#advanced-command")).to_be_hidden()
                        page.get_by_role("button",name="Show benchmark plan").click()
                        expect(page.locator("#advanced-command")).to_have_text(ap["story"]["benchmark"])
                        page.get_by_role("button",name="Show calibration plan").click()
                        expect(page.locator("#advanced-command")).to_have_text(ap["story"]["calibration"])
                        expect(page.locator("#copy-advanced")).to_be_enabled()
                        page.get_by_role("button",name="Prepare resource policies").click()
                        expect(page.locator("#resource-result")).to_be_visible()
                        page.get_by_label("Resource policy").select_option("background")
                        expect(page.locator("#resource-command")).to_have_text(mode["background"])
                        expect(page.locator("#resource-effect")).to_contain_text("new CLI calling thread only")
                        expect(page.locator("#resource-copy")).to_be_enabled()
                        if held_thermal:
                            page.get_by_label("Resource policy").select_option(str(held_thermal[0]["limit_millideg_c"]))
                            expect(page.locator("#resource-command")).to_be_hidden()
                            expect(page.locator("#resource-effect")).to_contain_text("No command prepared")
                            expect(page.locator("#resource-copy")).to_be_disabled()
                        assert j(B+"status")["status"]=="unselected"

                        page.get_by_label("Model to load").select_option("assistant")
                        expect(page.locator("#advanced-result")).to_be_hidden()
                        page.get_by_role("button",name="Inspect runtime").click()
                        expect(page.locator("#advanced-model")).to_contain_text("Calibration unavailable")
                        expect(page.get_by_role("button",name="Show calibration plan")).to_be_disabled()
                        page.get_by_role("button",name="Prepare resource policies").click();expect(page.locator("#notice")).to_have_text("No qualified resource policy for this model")
                        expect(page.locator("#resource-result")).to_be_hidden()
                        assert j(B+"status")["status"]=="unselected"

                        def choose(alias,expected):
                            page.get_by_label("Model to load").select_option(alias)
                            expect(page.locator("#choice-sha")).to_have_text(expected)
                            expect(page.locator("#fit")).to_contain_text("required")
                            page.get_by_role("button",name="Select / load").click()
                            expect(page.locator("#alias")).to_have_text(alias,timeout=60000)
                            expect(page.locator("#state")).to_have_text("ready",timeout=60000)
                            expect(page.locator("#resident")).to_have_text("1")
                            expect(page.locator("#sha")).to_have_text(expected)
                            expect(page.get_by_role("button",name="Refresh",exact=True)).to_be_enabled(timeout=60000)
                            row=j(B+"status");assert row["selected_alias"]==alias and row["resident_models"]==1
                            return row
                        a=choose("story",TINY_SHA);assert a["load_count"]==1
                        page.get_by_role("button",name="Inspect runtime").click();expect(page.locator("#advanced-result")).to_be_visible()
                        expect(page.locator("#advanced-model")).to_contain_text("story")
                        observed=j("/ui/advanced");assert observed["resources"]["process_rss_bytes"]>0 and j(B+"status")==a
                        assert j(B+"generate",{"alias":"story","sha256":TINY_SHA,"input_ids":[1],"max_tokens":3})["token_ids"]==[9038,2501,263]
                        bstate=choose("assistant",QWEN_SHA);assert bstate["load_count"]==2 and bstate["release_count"]==1
                        assert j(B+"generate",{"alias":"assistant","sha256":QWEN_SHA,"input_ids":[9707],"max_tokens":3})["token_ids"]==[271,40,1079]
                        # Mutate only a disposable inactive source. Router refuses
                        # switch and keeps the prior valid resident.
                        replacement=d/"replacement";shutil.copyfile(source,replacement)
                        with replacement.open("r+b") as f:f.write(b"BAD!")
                        os.replace(replacement,source)
                        page.get_by_label("Model to load").select_option("story")
                        page.get_by_role("button",name="Select / load").click()
                        expect(page.locator("#notice")).to_have_text("Selection refused (HTTP 503)",timeout=60000)
                        assert j(B+"status")["selected_alias"]=="assistant"
                        req("/ui/preset-plans",status=503)
                        req("/ui/resource-plans",status=503)
                        held={x["alias"]:x for x in j("/ui/advanced")["plans"]};assert held["story"]["benchmark"] is None and held["story"]["calibration"] is None and held["assistant"]["benchmark"] is not None
                        expect(page.locator("#alias")).to_have_text("assistant")
                        shutil.copyfile(tiny,replacement);os.replace(replacement,source)
                        cstate=choose("story",TINY_SHA);assert cstate["load_count"]==3 and cstate["release_count"]==2
                        page.get_by_role("button",name="Unload",exact=True).click();expect(page.locator("#state")).to_have_text("unloaded",timeout=60000)
                        expect(page.locator("#resident")).to_have_text("0")
                        expect(page.locator("#server-log")).to_contain_text("Model released")
                        expect(page.locator("#server-log")).to_contain_text("Generation completed")
                        # Same exact profile can recover after release.
                        choose("story",TINY_SHA)
                        assert page.evaluate("Object.keys(localStorage).length+Object.keys(sessionStorage).length")==0 and key not in page.content() and key not in page.url
                        page.get_by_role("button",name="Disconnect").click();expect(page.locator("#state")).to_have_text("Not connected");expect(page.locator("#server-log")).to_be_empty()
                        assert not outside and not errs,(outside,errs)
                    finally:b.close()
                j(B+"stop",{});assert child.wait(timeout=10)==0
                assert before=={str(x.relative_to(cat)):sha(x) for x in cat.rglob("*") if x.is_file()}
                assert sha(tiny)==TINY_SHA and sha(qwen)==QWEN_SHA
                return {"schema":1,"status":"passed","binary_sha256":sha(binary),"actual_sandboxed_chromium":True,"actual_browser_switch_tiny_qwen_tiny":True,"actual_native_selected_generations":[[9038,2501,263],[271,40,1079]],"actual_inactive_stale_source_refusal_preserved_resident":True,"actual_unload_and_reselect_recovery":True,"exact_csp_and_bearer_origin":True,"fixed_presets_and_redacted_native_logs":True,"standalone_preset_plan_actual_cli":[9038,2501,263],"standalone_preset_context_requested":64,"advanced_actual_runtime_observation":True,"advanced_native_benchmark_samples":2,"advanced_native_calibration_pairs":5,"advanced_no_server_mutation":True,"resource_native_inherited_and_background_exact":True,"resource_background_nice_increase":5,"resource_thermal_native_refusal_observed":bool(held_thermal),"resource_os_power_unchanged":True,"server_unchanged_by_preset_plan":True,"no_secret_storage_or_off_origin":True,"catalog_unchanged":True,"no_physical_gpu_claim":True}
            finally:
                if child.poll() is None:child.terminate();child.wait(timeout=5)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("binary","tiny","qwen","browser"):p.add_argument(k,type=Path)
    a=p.parse_args();print(json.dumps(run(a.binary.resolve(),a.tiny.resolve(),a.qwen.resolve(),a.browser.resolve()),sort_keys=True))
