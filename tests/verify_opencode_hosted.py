#!/usr/bin/env python3
"""Hosted, isolated official OpenCode qualification. No local sandbox fallback."""
import errno,hashlib,http.client,http.server,json,os,re,secrets,socket,subprocess,sys,tempfile,threading,time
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
    try:r=subprocess.run([str(B),'qwen-chat-tokenize',str(Q),'generate',*flat],env=env,capture_output=True,timeout=20,start_new_session=True)
    except Exception as e:return {'available':False,'reason':type(e).__name__}
    if r.returncode:return {'available':False,'reason':'native_template_refused','exit':r.returncode}
    ids=r.stdout.split()
    if not ids or not all(x.isdigit() for x in ids):return {'available':False,'reason':'invalid_native_token_output'}
    return {'available':True,'rendered_prompt_tokens':len(ids),'native_profile_prompt_limit':736,'native_profile_context':768,'native_profile_output_limit':32,'native_profile_message_bytes':2048}

# Drain both native pipes continuously. Only fixed categories, bounded counts
# and digests leave this observer; arbitrary stderr/stdout is never retained.
_READY=re.compile(rb'ALTRA native local HTTP ready at http://127\.0\.0\.1:(\d{1,5}); bearer required; capped serial sessions\.\Z')
_NATIVE_MARKERS={
    b'Qwen configured context/prompt/output limits invalid; no listener.':'context_limits_refused',
    b'Qwen configured context exceeds observed host admission budget; no listener.':'host_admission_refused',
    b'Qwen model admission refused: check host/cgroup/process address-space budget; no listener.':'model_admission_refused',
    b'Qwen chat requires exact admitted tokenizer and workspace; refusing startup.':'tokenizer_admission_refused',
}
_SSE_REASONS={b'complete',b'eos',b'length',b'cancelled',b'role-write-refused',b'write-refused',b'finish-write-refused',b'headers-write-refused',b'peer-unavailable',b'generation-failed',b'unsupported-control',b'decode-failed',b'invalid-utf8',b'incomplete-utf8',b'prefill-refused',b'deadline',b'output-refused',b'model-changed',b'control-token',b'client-disconnected',b'utf8-refused',b'graph-refused'}
_ERROR_MARKERS={b'out of memory':'allocation_failure',b'cannot allocate memory':'allocation_failure',b'allocation failed':'allocation_failure',b'bad_alloc':'allocation_failure',b'panic':'runtime_panic',b'assertion':'runtime_assertion',b'ioerror':'io_error',b'admissionerror':'admission_error',b'cpuerror':'cpu_error',b'referenceerror':'reference_error',b'segmentation fault':'segfault_text',b'illegal instruction':'illegal_instruction_text',b'broken pipe':'broken_pipe',b'timedout':'timeout_text',b'permission denied':'permission_text',b'bad_tensor':'tensor_error',b'unsupportedshape':'shape_error'}
class NativePipe:
    def __init__(self,pipe,stderr=False):
        self.pipe=pipe;self.stderr=stderr;self.lock=threading.Lock();self.hash=hashlib.sha256();self.total=0;self.lines=0;self.overlong=0;self.categories={};self.ready=threading.Event();self.eof=threading.Event();self.port=None;self.error=False
        self.thread=threading.Thread(target=self.drain,daemon=True);self.thread.start()
    def classify(self,line,truncated):
        self.lines+=1
        if truncated:self.overlong+=1;category='overlong_line'
        elif not self.stderr:category='stdout_line'
        else:
            m=_READY.fullmatch(line)
            if m and 0<int(m[1])<=65535:
                category='native_ready'
                if self.port is None:self.port=int(m[1]);self.ready.set()
            elif line in _NATIVE_MARKERS:category=_NATIVE_MARKERS[line]
            elif line.startswith(b'ALTRA SSE result='):
                reason=line[len(b'ALTRA SSE result='):].split(b' ',1)[0];category='sse_'+reason.decode('ascii') if reason in _SSE_REASONS else 'sse_other'
            else:
                lower=line.lower();category=next((v for k,v in _ERROR_MARKERS.items() if k in lower),'unclassified')
        self.categories[category]=self.categories.get(category,0)+1
    def drain(self):
        pending=bytearray();long=False
        try:
            while True:
                raw=os.read(self.pipe.fileno(),4096)
                if not raw:break
                with self.lock:
                    self.hash.update(raw);self.total+=len(raw)
                    parts=raw.split(b'\n')
                    for i,part in enumerate(parts):
                        if len(pending)+len(part)>2048:long=True
                        if not long:pending.extend(part)
                        if i+1<len(parts):self.classify(bytes(pending).rstrip(b'\r'),long);pending.clear();long=False
            with self.lock:
                if pending or long:self.classify(bytes(pending).rstrip(b'\r'),long)
        except OSError:
            with self.lock:self.error=True
        finally:self.eof.set()
    def summary(self):
        with self.lock:return {'sha256':self.hash.hexdigest(),'observed_bytes':self.total,'observed_lines':self.lines,'overlong_lines':self.overlong,'fixed_category_counts':dict(self.categories),'eof':self.eof.is_set(),'read_error':self.error,'raw_content_retained':False}
    def join(self):self.thread.join(timeout=3)

def native_memory():
    out={}
    for f in ('memory.current','memory.peak','memory.max','pids.current','pids.max'):
        try:v=Path('/sys/fs/cgroup',f).read_bytes()[:64].strip();out[f]=int(v) if v.isdigit() else None
        except (OSError,ValueError):out[f]=None
    keys={'low','high','max','oom','oom_kill','oom_group_kill'};events={k:None for k in sorted(keys)}
    try:
        for line in Path('/sys/fs/cgroup/memory.events').read_bytes()[:4096].splitlines():
            k,v=line.split();name=k.decode('ascii')
            if name in keys and v.isdigit():events[name]=int(v)
    except (OSError,ValueError,UnicodeError):pass
    out['memory.events']=events;return out

def native_snapshot(process,stderr,stdout):
    rc=process.poll();values={k:None for k in ('VmRSS','VmHWM','VmSize','Threads')}
    try:
        for line in Path(f'/proc/{process.pid}/status').read_bytes()[:16384].splitlines():
            key,_,raw=line.partition(b':');k=key.decode('ascii');v=raw.split()
            if k in values and v and v[0].isdigit():values[k]=int(v[0])
    except (OSError,ValueError,UnicodeError):pass
    return {'running':rc is None,'exit_code':rc if rc is not None and rc>=0 else None,'terminating_signal':-rc if rc is not None and rc<0 else None,'process_status_kib_except_threads':values,'stderr':stderr.summary(),'stdout':stdout.summary(),'cgroup':native_memory()}

def native_ready(process,stderr,timeout=90):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if stderr.ready.wait(.05):return stderr.port
        if process.poll() is not None or stderr.eof.is_set():break
    return None

class ActiveGuardServer(http.server.ThreadingHTTPServer):
    """Track accepted handlers before spawning, so teardown cannot race them."""
    daemon_threads=True
    def __init__(self,*args):
        super().__init__(*args);self.active=0;self.completed=0;self.condition=threading.Condition()
    def process_request(self,request,address):
        with self.condition:self.active+=1
        try:super().process_request(request,address)
        except BaseException:
            with self.condition:self.active-=1;self.condition.notify_all()
            raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:
            with self.condition:self.active-=1;self.completed+=1;self.condition.notify_all()
    def drain(self,timeout):
        start=time.monotonic();self.shutdown()
        with self.condition:
            before=self.active
            drained=self.condition.wait_for(lambda:self.active==0,timeout=timeout)
            return {"active_at_join":before,"active_after_join":self.active,"completed_handlers":self.completed,
                    "all_handlers_joined":drained,"wait_seconds":time.monotonic()-start,"bound_seconds":timeout}
    def state(self):
        with self.condition:return {"active":self.active,"completed":self.completed}

def qualified_prefill_proof(path,binary_sha,model_sha):
    """Require actual same-binary/model 481-token proof; never infer compile parity."""
    path=Path(path)
    assert path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=16384
    raw=path.read_bytes();proof=json.loads(raw)
    assert proof['schema']==1 and proof['status']=='pass' and proof['binary_sha256']==binary_sha and proof['model_sha256']==model_sha==QSHA
    assert proof['context']==768 and proof['deadline_ms']==90000 and proof['prompt_tokens']==481 and proof['exact_long_state_logits_id_parity'] and proof['source_unchanged']
    assert not proof['physical_gpu_claimed'] and not proof['default_changed']
    x,y=proof['actual_cli_runs'];assert (x['mode'],y['mode'])==('q8zen4-measure','q8zen4-prefill') and x['exit']==y['exit']==0 and (x['skipped'],y['skipped'])==(0,480)
    assert all(x[k]==y[k] for k in ('first_logits_sha256','kv_sha256','ids')) and len(x['ids'])==1
    h=proof['http_result'];assert h['status']==200 and h['exact_cli_text'] and h['text_sha256']==h['expected_text_sha256'] and h['wall_ns']<=90000000000 and h['usage']=={'prompt_tokens':481,'completion_tokens':1,'total_tokens':482}
    cap=proof['actual_http_active_profile'];assert cap['artifact_sha256']==QSHA and cap['context']==768 and cap['max_prompt_tokens']==736 and cap['max_new_tokens']==32 and cap['inference_boundary_deadline_ms']==90000 and cap['prefill_skip_nonterminal_logits'] and not cap['network_fallback']
    assert proof['actual_http_prefill_marks']==[[481,480]] and proof['over_message_limit_refused']
    return digest(raw)

def run():
    base={'schema':1,'official_release':'v2.7.0','official_archive_sha256':'da3079ad0a80fa2c4c751ac5a14e1d6f7877f2529cbc417a039fe563e7171c60','official_archive_bytes':131118988,'actual_agent_started':False,'native_requests':0,'named_host_accepted':False,'cloud_fallback':False,'real_credentials_used':False}
    try:base['isolation']=preflight()
    except Exception as e:return {**base,'status':'blocked_isolation_preflight','failure_type':type(e).__name__,'failure':str(e)[:300]}
    B,Q,A=map(Path,sys.argv[1:4]);assert sha(Q)==QSHA
    base.update(binary_sha256=sha(B),model_sha256=sha(Q),opencode_executable_sha256=sha(A))
    prefill_mode=os.environ.get('ALTRA_TEST_QWEN_PREFILL','reference')
    assert prefill_mode in ('reference','skip-nonterminal-qualified')
    base['native_prefill_mode']=prefill_mode
    if prefill_mode=='skip-nonterminal-qualified':
        try:proof_sha=qualified_prefill_proof('/inputs/qwen-prefill-proof.json',base['binary_sha256'],base['model_sha256'])
        except Exception as e:return {**base,'status':'blocked_exact_native_prefill_proof','failure_type':type(e).__name__}
        if proof_sha!=os.environ.get('ALTRA_TEST_QWEN_PREFILL_PROOF_SHA'):return {**base,'status':'blocked_exact_native_prefill_proof_sha'}
        base['exact_native_prefill_proof_sha256']=proof_sha

    key=secrets.token_hex(32);baseenv={'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','HOME':'/home/test','XDG_CONFIG_HOME':'/home/test/config','XDG_DATA_HOME':'/home/test/data','XDG_CACHE_HOME':'/home/test/cache','TMPDIR':'/tmp'}
    version=subprocess.run([str(A),'--version'],env=baseenv,stdin=subprocess.DEVNULL,capture_output=True,timeout=30,start_new_session=True)
    base['official_binary_version_exit']=version.returncode;base['official_binary_version_stdout_sha256']=digest(version.stdout)
    if version.returncode or b'2.7.0' not in version.stdout+version.stderr:return {**base,'status':'blocked_official_binary_version'}
    native_initial_cgroup=native_memory()
    server_args=[str(B),'serve-local-qwen-api-context-prefill',str(Q),'0','24'] if prefill_mode=='skip-nonterminal-qualified' else [str(B),'serve-local-qwen-api-context',str(Q),'0','24','768','736','32']
    p=subprocess.Popen(server_args,env={**baseenv,'ALTRA_HTTP_TOKEN':key},stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
    stderr=NativePipe(p.stderr,stderr=True);stdout=NativePipe(p.stdout)
    calls=[];answers=[];proxy=None;thread=None;result=None;drain_result=None;agent_exit_ns=None;teardown_ns=None
    try:
        # Scope independent native server and official agent process-group cleanup.
        # Never share the harness group; no privilege/network/tool changes.
        base['native_independent_process_session']=(os.getsid(p.pid)==p.pid and os.getpgid(p.pid)==p.pid and os.getpgid(p.pid)!=os.getpgrp())
        assert base['native_independent_process_session']
        native=native_ready(p,stderr)
        if native is None:raise RuntimeError('native_listener_not_ready')
        class Guard(http.server.BaseHTTPRequestHandler):
            def setup(self):
                super().setup();self.connection.settimeout(130)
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
                row['native_running_before_forward']=p.poll() is None
                row['native_forward_attempted']=True;forward_started=time.monotonic();row['native_forward_start_ns']=time.monotonic_ns()
                try:
                    # Raw actual wrapper payload is forwarded unchanged.
                    c.request('POST',self.path,body=raw,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
                    r=c.getresponse();typ=r.getheader('Content-Type','');row.update(native=True,native_status=r.status,content_type=typ)
                    row['native_response_headers_ns']=time.monotonic_ns()
                    # Finish reading the *same* bounded native transaction even
                    # when the agent abandons its downstream socket. Such a
                    # diagnostic is never considered delivered or accepted.
                    downstream=True
                    try:
                        self.send_response(r.status);self.send_header('Content-Type',typ);self.send_header('Connection','close')
                        if typ.startswith('text/event-stream'):self.end_headers()
                    except OSError:downstream=False
                    if typ.startswith('text/event-stream'):
                        parts=[];done=False;proof=hashlib.sha256();size=0
                        while True:
                            if size>=65536 or time.monotonic()-forward_started>130:raise RuntimeError('native_response_bound')
                            chunk=r.readline(65536-size+1)
                            if not chunk:break
                            size+=len(chunk)
                            if size>65536:raise RuntimeError('native_response_bound')
                            proof.update(chunk)
                            if downstream:
                                try:self.wfile.write(chunk);self.wfile.flush()
                                except OSError:downstream=False
                            if chunk.startswith(b'data: '):
                                msg=chunk[6:].strip()
                                if msg==b'[DONE]':
                                    done=True;row['native_done_monotonic_ns']=time.monotonic_ns()
                                    if downstream:row['downstream_complete_monotonic_ns']=time.monotonic_ns()
                                else:
                                    event=json.loads(msg)
                                    if event.get('usage') is not None:row['usage']=event['usage']
                                    for ch in event.get('choices',[]):
                                        part=ch.get('delta',{}).get('content')
                                        if isinstance(part,str):parts.append(part)
                        txt=''.join(parts);row.update(response_sha256=proof.hexdigest(),native_done=done,answer_matches=txt.strip()=='7',native_response_bytes=size)
                        if done:answers.append(txt)
                        downstream=downstream and done
                    else:
                        data=r.read(65537)
                        if len(data)>65536:raise RuntimeError('native_response_bound')
                        j=json.loads(data);row['response_sha256']=digest(data);row['native_response_bytes']=len(data);row['native_done']=True;row['native_done_monotonic_ns']=time.monotonic_ns()
                        if r.status==200:
                            txt=j['choices'][0]['message']['content'];answers.append(txt);row.update(answer_matches=txt.strip()=='7',usage=j['usage'])
                        else:row['native_error_code']=j.get('error',{}).get('code')
                        if downstream:
                            try:
                                self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);self.wfile.flush()
                            except OSError:downstream=False
                    row['downstream_delivery_complete']=downstream
                    if downstream and 'downstream_complete_monotonic_ns' not in row:row['downstream_complete_monotonic_ns']=time.monotonic_ns()
                    row['native_forward_elapsed_seconds']=time.monotonic()-forward_started;row['native_forward_end_ns']=time.monotonic_ns();calls.append(row)
                except Exception as e:
                    # Observe before cleanup: do not confuse intentional final
                    # SIGTERM with an unexpected listener disconnect/death.
                    if isinstance(e,(http.client.RemoteDisconnected,ConnectionResetError,BrokenPipeError)) and p.poll() is None:
                        try:p.wait(timeout=.25)
                        except subprocess.TimeoutExpired:pass
                    calls.append({**row,'transport_error':type(e).__name__,'native_forward_elapsed_seconds':time.monotonic()-forward_started,'native_forward_end_ns':time.monotonic_ns(),'downstream_delivery_complete':False,'native_process_at_transport_error':native_snapshot(p,stderr,stdout)})
                finally:c.close()
        proxy=ActiveGuardServer(('127.0.0.1',0),Guard);port=proxy.server_address[1];thread=threading.Thread(target=proxy.serve_forever,daemon=True);thread.start()
        fixture=Path('/work/example.txt');fixture.write_text('ALTRA_CANARY=7\n');fixture.chmod(0o444);before=sha(fixture)
        policies=[{'action':'provider.use','resource':'*','effect':'deny'},{'action':'provider.use','resource':'altra','effect':'allow'}]+[{'action':a,'resource':'*','effect':'deny'} for a in ['tool.use','integration.connect','integration.use','mcp.use','skill.use','plugin.use','websearch.use','experimental.server.pair']]+[{'action':'integration.use','resource':'altra','effect':'allow'}]
        # Native official built-in provider. No third-party npm package can
        # be installed inside the already isolated namespace.
        cfg={'model':'altra/'+MODEL,'default_agent':'localcheck','providers':{'altra':{'name':'ALTRA local','package':'@opencode/ai/providers/openai-compatible','settings':{'baseURL':f'http://127.0.0.1:{port}/v1','apiKey':'{env:ALTRA_LOCAL_KEY}','timeout':120000},'models':{MODEL:{'modelID':MODEL,'capabilities':{'tools':False,'input':['text'],'output':['text']},'limit':{'context':768,'output':32}}}}},'policies':policies,'permissions':[{'action':'*','resource':'*','effect':'deny'}],'agents':{'title':{'disabled':True},'localcheck':{'mode':'primary','steps':2,'permissions':[{'action':'*','resource':'*','effect':'deny'}],'system':'Answer the supplied question concisely. Do not call tools or modify files.','model':'altra/'+MODEL}},'plugins':[],'mcp':{}}
        Path('/work/opencode.json').write_text(json.dumps(cfg));base['actual_agent_started']=True
        base['agent_declared_wildcard_deny']=True;base['agent_declared_step_cap']=2;base['auxiliary_title_disabled']=True
        try:
            res=subprocess.run([str(A),'run','--standalone','--format','json','--agent','localcheck','--model','altra/'+MODEL,'--file','example.txt','What is ALTRA_CANARY in the attached example? Reply only the number.'],cwd='/work',env={**baseenv,'ALTRA_LOCAL_KEY':key},stdin=subprocess.DEVNULL,capture_output=True,timeout=220,start_new_session=True)
            out,err,rc=res.stdout,res.stderr,res.returncode
        except subprocess.TimeoutExpired as e:out,err,rc=e.stdout or b'',e.stderr or b'',124
        agent_exit_ns=time.monotonic_ns()
        # No new requests after actual agent exit. Keep native alive until
        # already-accepted handlers either finish or exhaust a bounded join.
        drain_result=proxy.drain(145)
        proxy.server_close();thread.join(timeout=5)
        events=[];errors=[]
        for line in out.splitlines():
            try:j=json.loads(line)
            except Exception:continue
            if isinstance(j,dict):
                events.append(str(j.get('type','')))
                if j.get('type')=='error':
                    e=j.get('error')
                    if isinstance(e,dict):
                        kind=e.get('type');status=e.get('status')
                        allowed={'provider.auth','provider.invalid-output','provider.invalid-request','provider.rate-limit','provider.unavailable','unknown','aborted','output-limit','empty-response','context-overflow','provider.error','provider.timeout','invalid-request'}
                        msg=e.get('message')
                        errors.append({'category':kind if isinstance(kind,str) and kind in allowed else 'other','status':status if type(status) is int and 100<=status<=599 else None,'message_bytes':len(msg.encode('utf-8','replace')) if isinstance(msg,str) else None,'message_sha256':digest(msg.encode('utf-8','replace')) if isinstance(msg,str) else None,'event_sha256':digest(line)})
                    else:errors.append({'category':'malformed_error','event_sha256':digest(line)})
        for x in calls:
            x['delivered_before_agent_exit']=bool(x.get('downstream_delivery_complete') and x.get('downstream_complete_monotonic_ns',agent_exit_ns+1)<=agent_exit_ns)
        native_count=sum(bool(x.get('native')) for x in calls);native_http_200=sum(bool(x.get('native_status')==200) for x in calls);native_ok=sum(bool(x.get('native_status')==200 and x.get('native_done') and x.get('delivered_before_agent_exit')) for x in calls)
        unchanged=sha(fixture)==before;tool_event=any('tool' in e.lower() for e in events)
        accepted=drain_result['all_handlers_joined'] and rc==0 and native_ok==1 and all(0<x.get('usage',{}).get('completion_tokens',0)<=32 and x.get('usage',{}).get('prompt_tokens')==x.get('native_prompt_diagnostic',{}).get('rendered_prompt_tokens') for x in calls if x.get('native_status')==200 and x.get('native_done') and x.get('delivered_before_agent_exit')) and len(answers)==1 and answers[0].strip()=='7' and unchanged and not tool_event and all(x.get('native') or (x.get('guard_refusal') and x.get('reason')=='model_or_tool_declarations' and x.get('actual_model')==MODEL and x.get('tool_declarations')) for x in calls)
        result={**base,'status':'accepted_read_only_named_host' if accepted else 'observed_named_host_not_accepted','named_host_accepted':accepted,'native_requests':native_count,'native_successes':native_ok,'native_http_200_responses':native_http_200,'native_calls':list(calls),'active_handler_drain':drain_result,'agent_exit_monotonic_ns':agent_exit_ns,'agent_exit':rc,'agent_event_types':events,'agent_error_categories':errors,'agent_stdout_sha256':digest(out),'agent_stderr_sha256':digest(err),'fixture_unchanged':unchanged,'tool_event_observed':tool_event,'actual_answer_match':len(answers)==1 and answers[0].strip()=='7'}
    except Exception as e:
        result={**base,'status':'blocked_native_listener_or_harness','named_host_accepted':False,'failure_type':type(e).__name__,'native_calls':calls}
    finally:
        if proxy and drain_result is None:drain_result=proxy.drain(145);proxy.server_close()
        if thread:thread.join(timeout=5)
        teardown_ns=time.monotonic_ns();handlers_at_teardown=proxy.state() if proxy else None
        before_cleanup=native_snapshot(p,stderr,stdout);cleanup='already_exited'
        if p.poll() is None:
            cleanup='terminate'
            try:p.terminate()
            except ProcessLookupError:pass
            try:p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                cleanup='kill_after_terminate_timeout';p.kill();p.wait(timeout=5)
        stderr.join();stdout.join()
        final=native_snapshot(p,stderr,stdout)
        if result is not None:
            events_before=native_initial_cgroup['memory.events'];events_after=final['cgroup']['memory.events']
            delta={k:events_after[k]-v if v is not None and events_after[k] is not None and events_after[k]>=v else None for k,v in events_before.items()}
            result['active_handler_drain']=drain_result
            result['agent_exit_monotonic_ns']=agent_exit_ns
            result['native_teardown_start_monotonic_ns']=teardown_ns
            result['native_process_diagnostics']={'before_start_cgroup':native_initial_cgroup,'before_cleanup':before_cleanup,'cleanup_action':cleanup,'after_cleanup':final,'cgroup_memory_event_delta':delta,'forward_attempts':sum(bool(x.get('native_forward_attempted')) for x in calls),'handlers_at_native_teardown':handlers_at_teardown,'raw_native_output_retained':False}
    return result
if __name__=='__main__':print(json.dumps(run(),indent=2))
