#!/usr/bin/env python3
"""Real native UI profile and opt-in sandboxed browser acceptance."""
import argparse,base64,hashlib,http.client,json,os,re,secrets,subprocess,tempfile,time
from pathlib import Path
from verify_catalog_lifecycle import TINY_SHA,call,audit_schema
def run(binary,tiny,browser=None):
    with tempfile.TemporaryDirectory(prefix='altra-ui-') as td:
        cat=Path(td)/'catalog';call(binary,'catalog-init',cat);call(binary,'catalog-add-reference',cat,'ui-tiny',tiny,TINY_SHA)
        key=secrets.token_hex(32);env={**os.environ,'ALTRA_HTTP_TOKEN':key}
        with tempfile.TemporaryFile() as log:
            p=subprocess.Popen([str(binary),'serve-local-catalog-ui',str(cat),'ui-tiny','0','256','60000','lazy',TINY_SHA],env=env,stdout=log,stderr=log)
            try:
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    log.seek(0);m=re.search(rb'127\.0\.0\.1:(\d+); bearer required',log.read())
                    if m:break
                    assert p.poll() is None;time.sleep(.02)
                else:raise AssertionError('listener did not open')
                port=int(m[1]);base=f'http://127.0.0.1:{port}'
                def req(path,data=None,status=200,auth=True,origin=None,host=None):
                    h={'Authorization':'Bearer '+key} if auth else {}
                    if origin is not None:h['Origin']=origin
                    if host is not None:h['Host']=host
                    if data is not None:h['Content-Type']='application/json'
                    c=http.client.HTTPConnection('127.0.0.1',port,timeout=30)
                    try:
                        c.request('GET' if data is None else 'POST',path,None if data is None else json.dumps(data,separators=(',',':')),h)
                        r=c.getresponse();raw=r.read();headers=dict(r.getheaders());assert r.status==status,(path,status,r.status,raw[:200])
                        assert key.encode() not in raw and headers.get('Cache-Control')=='no-store'
                        assert 'Access-Control-Allow-Origin' not in headers
                        return raw,headers
                    finally:c.close()
                def j(*args,**kwargs):return json.loads(req(*args,**kwargs)[0])
                def state(want):
                    d=time.monotonic()+15
                    while time.monotonic()<d:
                        x=j('/altra/v1/lifecycle/status')
                        if x['status']==want:return x
                        time.sleep(.05)
                    raise AssertionError(x)
                html,h=req('/ui',auth=False)
                assert h['Content-Type']=='text/html; charset=utf-8' and h['X-Frame-Options']=='DENY'
                script=re.search(rb'<script>(.*?)</script>',html,re.S)[1];digest=base64.b64encode(hashlib.sha256(script).digest()).decode()
                assert f"script-src 'sha256-{digest}'" in h['Content-Security-Policy']
                assert b'ui-tiny' not in html and TINY_SHA.encode() not in html and b'localStorage' not in script and b'sessionStorage' not in script
                req('/ui',auth=False,host='evil.invalid',status=400)
                req('/ui/fit',auth=False,status=401)
                for route in ('/ui/presets','/ui/logs'):
                    req(route,auth=False,status=401)
                    req(route,origin='https://evil.invalid',status=403)
                presets=j('/ui/presets')
                native=json.loads(call(binary,'preset-catalog'))
                assert presets==native and len(presets['profiles'])==8 and presets['automatic_selection'] is False
                initial_logs=j('/ui/logs')
                assert initial_logs=={'schema':1,'scope':'native-process-lifecycle','persistent':False,'limit':32,'events':[{'sequence':1,'event':'Server started'}]}

                req('/altra/v1/lifecycle/status',auth=False,status=401)
                req('/altra/v1/lifecycle/load',{},auth=False,origin=base,status=401)
                req('/altra/v1/lifecycle/load',{},origin='https://evil.invalid',status=403)
                req('/altra/v1/lifecycle/load',{},origin='http://localhost:'+str(port),status=403)
                fit=j('/ui/fit');assert fit['model_sha256']==TINY_SHA and fit['catalog_alias']=='ui-tiny' and fit['required_bytes']==fit['model_bytes']+fit['workspace_bytes']+268435456 and fit['reservation'] is False
                assert fit['fits'] is None if fit['available_bytes'] is None else fit['fits']==(fit['available_bytes']>=fit['required_bytes'])
                assert j('/altra/v1/lifecycle/status')['status']=='unloaded'
                browser_result=None
                if browser:
                    from playwright.sync_api import sync_playwright,expect
                    with sync_playwright() as pw:
                        # Explicitly require Chromium sandbox; do not use no-sandbox or fallback.
                        b=pw.chromium.launch(executable_path=browser,headless=True,chromium_sandbox=True)
                        try:
                            page=b.new_page();errs=[];outside=[];page.on('pageerror',lambda e:errs.append(str(e)));page.on('request',lambda r:outside.append(r.url) if not r.url.startswith(base+'/') else None)
                            page.goto(base+'/ui');expect(page.get_by_role('heading',name='Model console')).to_be_visible()
                            page.keyboard.press('Tab');expect(page.get_by_label('Local bearer token')).to_be_focused()
                            page.get_by_label('Local bearer token').fill('bad');page.get_by_role('button',name='Connect',exact=True).click();expect(page.locator('#notice')).to_have_text('Authorization refused')
                            page.get_by_label('Local bearer token').fill(key);page.get_by_role('button',name='Connect',exact=True).click();expect(page.locator('#state')).to_have_text('unloaded')
                            expect(page.locator('#sha')).to_have_text(TINY_SHA);expect(page.locator('#fit')).to_contain_text('required')
                            expect(page.get_by_role('button',name='Stop',exact=True)).to_be_disabled()
                            page.get_by_label('Preset',exact=True).select_option('low-memory')
                            expect(page.locator('#preset-profile')).to_have_text('ALTRA_PROFILE_V1\nmode=scalar\nthreads=1\ncontext=64')
                            expect(page.locator('#preset-effect')).to_contain_text('weights unchanged')
                            expect(page.locator('#server-log')).to_contain_text('Server started')

                            def observed(want):
                                for _ in range(20):
                                    page.get_by_role('button',name='Refresh').click();page.wait_for_timeout(150)
                                    if page.locator('#state').inner_text()==want:return
                                raise AssertionError((want,page.locator('#state').inner_text()))
                            page.get_by_role('button',name='Load',exact=True).click();observed('ready')
                            assert state('ready')['mapped_model_bytes']==26671328
                            page.get_by_role('button',name='Unload',exact=True).click();observed('unloaded')
                            page.get_by_role('button',name='Pause',exact=True).click();observed('paused-unloaded')
                            page.get_by_role('button',name='Resume / recover').click();observed('ready')
                            assert state('ready')['load_count']==2
                            # Native generation through a distinct HTTP client appears
                            # in server history, never in the page's tab-only action log.
                            external=j('/altra/v1/generate',{'input_ids':[1],'max_tokens':1},origin=base)
                            assert external['token_ids']==[9038]
                            page.get_by_role('button',name='Refresh').click()
                            expect(page.locator('#server-log')).to_contain_text('Generation completed')
                            expect(page.locator('#log')).not_to_contain_text('Generation completed')
                            expect(page.get_by_label('Preset',exact=True)).to_have_value('low-memory')

                            assert page.evaluate('Object.keys(localStorage).length+Object.keys(sessionStorage).length')==0 and key not in page.url and key not in page.content()
                            page.get_by_role('button',name='Disconnect').click();expect(page.locator('#state')).to_have_text('Not connected');expect(page.locator('#sha')).to_have_text('—');expect(page.locator('#server-log')).to_be_empty();expect(page.locator('#preset-profile')).to_have_text('—')
                            assert not outside and not errs,(outside,errs)
                            browser_result={'actual_chromium':True,'sandbox_required':True,'keyboard_focus':True,'actual_native_lifecycle_controls':True,'invalid_bearer_refused':True,'storage_empty_and_secret_redacted':True,'no_off_origin_requests_or_page_errors':True,'native_preset_selection_and_preview':True,'native_external_action_history_and_disconnect_clear':True}
                        finally:b.close()
                else:
                    j('/altra/v1/lifecycle/load',{},origin=base);assert state('ready')['mapped_model_bytes']==26671328
                    j('/altra/v1/lifecycle/unload',{},origin=base);assert state('unloaded')['mapped_model_bytes']==0
                    j('/altra/v1/lifecycle/pause',{},origin=base);state('paused-unloaded')
                    j('/altra/v1/lifecycle/resume',{},origin=base);assert state('ready')['load_count']==2
                out=j('/altra/v1/generate',{'input_ids':[1],'max_tokens':3},origin=base);assert out['token_ids']==[9038,2501,263]
                history=j('/ui/logs')
                allowed={'Server started','Load started','Load completed','Load refused','Model released','Paused','Resumed','Drained','Generation completed','Generation refused'}
                assert history['scope']=='native-process-lifecycle' and history['persistent'] is False and 0<len(history['events'])<=32
                events=history['events'];assert all(set(x)=={'sequence','event'} and x['event'] in allowed for x in events)
                assert [x['sequence'] for x in events]==list(range(events[0]['sequence'],events[-1]['sequence']+1))
                assert {'Server started','Load completed','Model released','Paused','Resumed','Generation completed'}<={x['event'] for x in events}
                wire=json.dumps(history);assert not any(x in wire for x in (str(tiny),key,TINY_SHA,'ui-tiny','9038'))

                j('/altra/v1/lifecycle/drain',{},origin=base);state('drained')
                j('/altra/v1/lifecycle/stop',{},origin=base);assert p.wait(timeout=5)==0
                return {'schema':1,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'model_sha256':TINY_SHA,'ordinary_routes_unchanged':audit_schema(),'actual_native_http_shell_and_fit':True,'static_shell_contains_no_model_or_secret':True,'exact_csp_hash_verified':True,'unauthorized_cross_origin_and_bad_host_refused':True,'actual_native_load_unload_pause_resume_recovery_drain_stop':True,'actual_output_ids':out['token_ids'],'browser':browser_result,'native_preset_catalog_retrieval':True,'bounded_redacted_native_process_history':True,'scope':'one launch-selected alias; preset reference selection only; process-local logs; no simultaneous multimodel selection or persistent preset/log changes'}
            finally:
                if p.poll() is None:p.terminate();p.wait(timeout=5)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('binary',type=Path);a.add_argument('tiny',type=Path);a.add_argument('--browser');x=a.parse_args()
    print(json.dumps(run(x.binary.resolve(),x.tiny.resolve(),x.browser),sort_keys=True))
