#!/usr/bin/env python3
"""Actual optional browser on existing exact-pinned two-model router."""
import argparse,base64,hashlib,http.client,json,os,re,secrets,shutil,subprocess,tempfile,time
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
                for route in ("/ui/fit","/ui/presets","/ui/logs",B+"status"):
                    req(route,auth=False,status=401);req(route,origin="https://evil.invalid",status=403)
                req("/ui",auth=False,host="evil.invalid",status=400)
                j(B+"select",{"alias":"story","sha256":QWEN_SHA},status=400,origin=base)
                j(B+"select",{"alias":"story","sha256":TINY_SHA,"path":"/arbitrary"},status=400,origin=base)
                j(B+"select",{"alias":"story","sha256":TINY_SHA},status=403,origin="https://evil.invalid")
                assert j(B+"status")["status"]=="unselected"
                assert j("/ui/presets")==json.loads(call(binary,"preset-catalog"))
                fit=j("/ui/fit");assert {(x["alias"],x["sha256"],x["status"]) for x in fit["profiles"]}=={("story",TINY_SHA,200),("assistant",QWEN_SHA,200)}
                assert all(x["fit"]["reservation"] is False for x in fit["profiles"])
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
                return {"schema":1,"status":"passed","binary_sha256":sha(binary),"actual_sandboxed_chromium":True,"actual_browser_switch_tiny_qwen_tiny":True,"actual_native_selected_generations":[[9038,2501,263],[271,40,1079]],"actual_inactive_stale_source_refusal_preserved_resident":True,"actual_unload_and_reselect_recovery":True,"exact_csp_and_bearer_origin":True,"fixed_presets_and_redacted_native_logs":True,"no_secret_storage_or_off_origin":True,"catalog_unchanged":True,"no_physical_gpu_claim":True}
            finally:
                if child.poll() is None:child.terminate();child.wait(timeout=5)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("binary","tiny","qwen","browser"):p.add_argument(k,type=Path)
    a=p.parse_args();print(json.dumps(run(a.binary.resolve(),a.tiny.resolve(),a.qwen.resolve(),a.browser.resolve()),sort_keys=True))
