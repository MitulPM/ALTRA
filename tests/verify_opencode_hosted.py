#!/usr/bin/env python3
"""Hosted, isolated official OpenCode qualification. No local sandbox fallback."""
import errno,hashlib,http.client,http.server,json,os,re,secrets,select,socket,subprocess,sys,tempfile,threading
from pathlib import Path
MODEL='qwen25-pinned-q8';QSHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def sha(p):return hashlib.file_digest(Path(p).open('rb'),'sha256').hexdigest()
def digest(x):return hashlib.sha256(x).hexdigest()
def preflight():
    names=[n for _,n in socket.if_nameindex()];assert names==['lo'],names
    caps=next(x.split()[1] for x in Path('/proc/self/status').read_text().splitlines() if x.startswith('CapEff:'));assert int(caps,16)==0
    assert not Path('/home/runner').exists() and not Path('/github/workspace').exists()
    for k in os.environ:assert not any(x in k.upper() for x in ['TOKEN','SECRET','PROXY','API_KEY','CREDENTIAL','GITHUB_']),k
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1)
        with socket.create_connection(s.getsockname(),timeout=2):
            c,_=s.accept();c.close()
    with socket.socket() as s:
        s.settimeout(2)
        try:s.connect(('192.0.2.1',443))
        except OSError as e:assert e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH),e
        else:raise AssertionError('nonloopback connection succeeded')
    return {'interfaces':names,'effective_caps':caps,'real_loopback_tcp':True,'reserved_nonloopback_connect_refused':True,'credentials_absent':True}
def message_diagnostics(req):
    """Strictly structural evidence; never return text, arbitrary keys or role values."""
    kinds=lambda v: 'string' if isinstance(v,str) else 'array' if isinstance(v,list) else 'object' if isinstance(v,dict) else 'null' if v is None else 'other'
    byte_len=lambda v:len(v.encode("utf-8","surrogatepass")) if isinstance(v,str) else None
    rows=[];flat=[];eligible=True
    messages=req.get('messages')
    if not isinstance(messages,list):return {'message_kind':kinds(messages),'pure_text_token_count_eligible':False},None
    for m in messages[:64]:
        if not isinstance(m,dict):
            rows.append({'message_kind':kinds(m)});eligible=False;continue
        role=m.get('role');known=role if isinstance(role,str) and role in ('system','user','assistant','developer','tool','function') else 'unknown'
        c=m.get('content');row={'role':known,'content_kind':kinds(c),'known_extra_message_fields':sorted(set(m)&{'name','tool_calls','tool_call_id','refusal','reasoning_content','audio','id','providerState','cache_control'}),'unknown_message_fields_count':len(set(m)-{'role','content','name','tool_calls','tool_call_id','refusal','reasoning_content','audio','id','providerState','cache_control'})}
        if isinstance(c,str):
            row['utf8_bytes']=byte_len(c);row['has_nul']='\0' in c
            if known not in ('system','user','assistant') or set(m)!={'role','content'} or row['has_nul']:eligible=False
            flat.extend([known,c])
        elif isinstance(c,list):
            parts=[];plain=[]
            for p in c[:64]:
                if not isinstance(p,dict):parts.append({'part_kind':kinds(p)});eligible=False;continue
                typ=p.get('type');typ=typ if isinstance(typ,str) and typ in ('text','image_url','input_audio','file','refusal','video_url','input_text','output_text') else 'unknown'
                v=p.get('text');parts.append({'type':typ,'text_utf8_bytes':byte_len(v),'has_nul':isinstance(v,str) and '\0' in v,'known_extra_part_fields':sorted(set(p)&{'cache_control','image_url','input_audio','file','refusal','video_url','annotations'}),'unknown_part_fields_count':len(set(p)-{'type','text','cache_control','image_url','input_audio','file','refusal','video_url','annotations'})})
                if typ!='text' or set(p)!={'type','text'} or not isinstance(v,str) or '\0' in v:eligible=False
                else:plain.append(v)
            row.update(part_count=len(c),parts=parts,part_list_truncated=len(c)>64)
            if not c or len(c)>64 or known not in ('system','user','assistant') or set(m)!={'role','content'}:eligible=False
            flat.extend([known,''.join(plain)])
        else:eligible=False
        rows.append(row)
    if not messages or len(messages)>64:eligible=False
    if len(flat)//2!=len(messages):eligible=False
    if sum(byte_len(x) or 0 for x in flat)>32768:eligible=False
    return {'message_kind':'array','message_count':len(messages),'message_list_truncated':len(messages)>64,'messages':rows,'pure_text_token_count_eligible':eligible},flat if eligible else None
def actual_prompt_count(B,Q,flat,env):
    if flat is None:return {'available':False,'reason':'not_pure_admitted_text'}
    # Independent diagnostic only: no request rewriting, no inference/model
    # weight mapped. Count exact native metadata-rendered IDs if admissible.
    try:r=subprocess.run([str(B),'qwen-chat-tokenize',str(Q),'generate',*flat],env=env,capture_output=True,timeout=20)
    except Exception as e:return {'available':False,'reason':type(e).__name__}
    if r.returncode:return {'available':False,'reason':'native_template_refused','exit':r.returncode}
    ids=r.stdout.split()
    if not ids or not all(x.isdigit() for x in ids):return {'available':False,'reason':'invalid_native_token_output'}
    return {'available':True,'rendered_prompt_tokens':len(ids),'native_profile_prompt_limit':736,'native_profile_context':768,'native_profile_output_limit':32,'native_profile_message_bytes':2048}

def run():
    base={'schema':1,'official_release':'v2.7.0','official_archive_sha256':'da3079ad0a80fa2c4c751ac5a14e1d6f7877f2529cbc417a039fe563e7171c60','official_archive_bytes':131118988,'actual_agent_started':False,'native_requests':0,'named_host_accepted':False,'cloud_fallback':False,'real_credentials_used':False}
    try:base['isolation']=preflight()
    except Exception as e:return {**base,'status':'blocked_isolation_preflight','failure_type':type(e).__name__,'failure':str(e)[:300]}
    B,Q,A=map(Path,sys.argv[1:4]);assert sha(Q)==QSHA
    base.update(binary_sha256=sha(B),model_sha256=sha(Q),opencode_executable_sha256=sha(A))
    key=secrets.token_hex(32);baseenv={'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','HOME':'/home/test','XDG_CONFIG_HOME':'/home/test/config','XDG_DATA_HOME':'/home/test/data','XDG_CACHE_HOME':'/home/test/cache','TMPDIR':'/tmp'}
    version=subprocess.run([str(A),'--version'],env=baseenv,stdin=subprocess.DEVNULL,capture_output=True,timeout=30)
    base['official_binary_version_exit']=version.returncode;base['official_binary_version_stdout_sha256']=digest(version.stdout)
    if version.returncode or b'2.7.0' not in version.stdout+version.stderr:return {**base,'status':'blocked_official_binary_version'}
    p=subprocess.Popen([str(B),'serve-local-qwen-api-context',str(Q),'0','24','768','736','32'],env={**baseenv,'ALTRA_HTTP_TOKEN':key},stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    calls=[];answers=[];proxy=None;thread=None
    try:
        assert select.select([p.stderr],[],[],90)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m and key not in line
        native=int(m[1])
        class Guard(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):self.send_error(403)
            def do_POST(self):
                if self.path!='/v1/chat/completions' or self.headers.get('Authorization')!='Bearer '+key or len(calls)>=8:
                    calls.append(dict(guard_refusal=True,reason='route_auth_or_budget'));self.send_error(403);return
                try:
                    n=int(self.headers.get('Content-Length','-1'));assert 0<n<=65536
                    raw=self.rfile.read(n);req=json.loads(raw);assert isinstance(req,dict)
                except Exception:self.send_error(400);return
                row={'keys':sorted(req),'request_sha256':digest(raw),'actual_model':req.get('model'),'stream':req.get('stream'),'tool_declarations':bool(req.get('tools'))}
                shape,flat=message_diagnostics(req);row['message_diagnostics']=shape
                if not req.get('tools'):
                    row['native_prompt_diagnostic']=actual_prompt_count(B,Q,flat,baseenv)

                if req.get('model')!=MODEL or req.get('tools'):
                    calls.append({**row,'guard_refusal':True,'reason':'model_or_tool_declarations'});self.send_error(422);return
                c=http.client.HTTPConnection('127.0.0.1',native,timeout=130)
                try:
                    # Raw actual wrapper payload is forwarded unchanged.
                    c.request('POST',self.path,body=raw,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
                    r=c.getresponse();typ=r.getheader('Content-Type','');row.update(native=True,native_status=r.status,content_type=typ)
                    self.send_response(r.status);self.send_header('Content-Type',typ);self.send_header('Connection','close')
                    if typ.startswith('text/event-stream'):
                        self.end_headers();parts=[];done=False;proof=hashlib.sha256()
                        while True:
                            chunk=r.readline()
                            if not chunk:break
                            proof.update(chunk);self.wfile.write(chunk);self.wfile.flush()
                            if chunk.startswith(b'data: '):
                                msg=chunk[6:].strip()
                                if msg==b'[DONE]':done=True
                                else:
                                    event=json.loads(msg)
                                    if event.get('usage') is not None:row['usage']=event['usage']
                                    for ch in event.get('choices',[]):
                                        part=ch.get('delta',{}).get('content')
                                        if isinstance(part,str):parts.append(part)
                        txt=''.join(parts);row.update(response_sha256=proof.hexdigest(),native_done=done,answer_matches=txt.strip()=='7')
                        if done:answers.append(txt)
                    else:
                        data=r.read(65536);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
                        j=json.loads(data);row['response_sha256']=digest(data)
                        if r.status==200:
                            txt=j['choices'][0]['message']['content'];answers.append(txt);row.update(answer_matches=txt.strip()=='7',usage=j['usage'])
                        else:row['native_error_code']=j.get('error',{}).get('code')
                    calls.append(row)
                except Exception as e:calls.append({**row,'transport_error':type(e).__name__})
                finally:c.close()
        proxy=http.server.ThreadingHTTPServer(('127.0.0.1',0),Guard);port=proxy.server_address[1];thread=threading.Thread(target=proxy.serve_forever,daemon=True);thread.start()
        fixture=Path('/work/example.txt');fixture.write_text('ALTRA_CANARY=7\n');fixture.chmod(0o444);before=sha(fixture)
        policies=[{'action':'provider.use','resource':'*','effect':'deny'},{'action':'provider.use','resource':'altra','effect':'allow'}]+[{'action':a,'resource':'*','effect':'deny'} for a in ['tool.use','integration.connect','integration.use','mcp.use','skill.use','plugin.use','websearch.use','experimental.server.pair']]+[{'action':'integration.use','resource':'altra','effect':'allow'}]
        # Native official built-in provider. No third-party npm package can
        # be installed inside the already isolated namespace.
        cfg={'model':'altra/'+MODEL,'default_agent':'localcheck','providers':{'altra':{'name':'ALTRA local','package':'@opencode/ai/providers/openai-compatible','settings':{'baseURL':f'http://127.0.0.1:{port}/v1','apiKey':'{env:ALTRA_LOCAL_KEY}','timeout':120000},'models':{MODEL:{'modelID':MODEL,'capabilities':{'tools':False,'input':['text'],'output':['text']},'limit':{'context':768,'output':32}}}}},'policies':policies,'permissions':[{'action':a,'resource':'*','effect':'deny'} for a in ['shell','read','edit','external_directory','subagent','webfetch','execute']],'agents':{'localcheck':{'mode':'primary','system':'Answer the supplied question concisely. Do not call tools or modify files.','model':'altra/'+MODEL}},'plugins':[],'mcp':{}}
        Path('/work/opencode.json').write_text(json.dumps(cfg));base['actual_agent_started']=True
        try:
            res=subprocess.run([str(A),'run','--standalone','--format','json','--agent','localcheck','--model','altra/'+MODEL,'--file','example.txt','What is ALTRA_CANARY in the attached example? Reply only the number.'],cwd='/work',env={**baseenv,'ALTRA_LOCAL_KEY':key},stdin=subprocess.DEVNULL,capture_output=True,timeout=220)
            out,err,rc=res.stdout,res.stderr,res.returncode
        except subprocess.TimeoutExpired as e:out,err,rc=e.stdout or b'',e.stderr or b'',124
        events=[]
        for line in out.splitlines():
            try:j=json.loads(line)
            except Exception:continue
            if isinstance(j,dict):events.append(str(j.get('type','')))
        native_count=sum(bool(x.get('native')) for x in calls);native_ok=sum(bool(x.get('native_status')==200) for x in calls)
        unchanged=sha(fixture)==before;tool_event=any('tool' in e.lower() for e in events)
        accepted=rc==0 and native_ok==1 and all(0<x.get('usage',{}).get('completion_tokens',0)<=32 and x.get('usage',{}).get('prompt_tokens')==x.get('native_prompt_diagnostic',{}).get('rendered_prompt_tokens') for x in calls if x.get('native_status')==200) and len(answers)==1 and answers[0].strip()=='7' and unchanged and not tool_event and all(x.get('native') or (x.get('guard_refusal') and x.get('reason')=='model_or_tool_declarations' and x.get('actual_model')==MODEL and x.get('tool_declarations')) for x in calls)
        return {**base,'status':'accepted_read_only_named_host' if accepted else 'observed_named_host_not_accepted','named_host_accepted':accepted,'native_requests':native_count,'native_successes':native_ok,'native_calls':calls,'agent_exit':rc,'agent_event_types':events,'agent_stdout_sha256':digest(out),'agent_stderr_sha256':digest(err),'fixture_unchanged':unchanged,'tool_event_observed':tool_event,'actual_answer_match':len(answers)==1 and answers[0].strip()=='7'}
    finally:
        if proxy:proxy.shutdown();proxy.server_close()
        if thread:thread.join(timeout=5)
        p.terminate()
        try:p.communicate(timeout=15)
        except subprocess.TimeoutExpired:p.kill();p.communicate()
if __name__=='__main__':print(json.dumps(run(),indent=2))
