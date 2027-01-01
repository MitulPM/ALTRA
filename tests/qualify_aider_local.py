#!/usr/bin/env python3
"""Future exact isolated Aider ask-mode witness; preflight fails closed."""
import hashlib,http.client,http.server,importlib.metadata,json,os,re,secrets,shutil,socket,stat,subprocess,sys,tempfile,threading,time
from pathlib import Path
VERSION='0.86.2'; MODEL='qwen25-pinned-q8'
SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def digest(p):return hashlib.file_digest(Path(p).open('rb'),'sha256').hexdigest()
def isolation():
    try:
        names=[name for _,name in socket.if_nameindex()]
        if names!=['lo']:return False,'nonloopback network interfaces present'
        with socket.socket() as s:
            s.bind(('127.0.0.1',0));s.listen(1);addr=s.getsockname()
            with socket.create_connection(addr,timeout=2) as c:
                x,_=s.accept();x.close()
        return True,'loopback-only interfaces and real TCP verified'
    except Exception as e:return False,f'{type(e).__name__}: {e}'
def exact_dependencies(metadata):
    from packaging.requirements import Requirement
    deps=[]
    for value in metadata['requires_dist']:
        r=Requirement(value)
        if r.marker and not r.marker.evaluate({'extra':''}):continue
        try:v=importlib.metadata.version(r.name)
        except importlib.metadata.PackageNotFoundError:v=None
        deps.append(dict(name=r.name,requirement=str(r.specifier),installed=v,exact=v is not None and r.specifier.contains(v)))
    return deps
def write_denial_diagnostic(p,flags,disposable_root):
    # Classify only fixed, known container path regions. Never disclose paths,
    # basename, arbitrary traceback, environment values, or dependency text.
    try:
        dest=Path(os.fsdecode(p)).resolve()
    except Exception:
        return {'region':'unparseable','mode':'unknown','origin':'other'}
    roots=(('/dev/null','dev_null'),('/dev/tty','dev_tty'),
           ('/home/test','container_scratch_home'),('/work','container_scratch_work'),
           ('/tmp','container_tmp_outside_case'),('/runtime','installed_runtime'),
           ('/inputs','readonly_inputs'),('/dev','other_device'),('/proc','procfs'),
           ('/sys','sysfs'),('/usr','system_usr'),('/etc','system_etc'),('/home','other_home'))
    region='other'
    for root,label in roots:
        rp=Path(root)
        if dest==rp or dest.is_relative_to(rp):
            region=label;break
    if dest.is_relative_to(disposable_root):region='disposable_case'
    mode='+'.join(label for bit,label in ((os.O_WRONLY,'write'),(os.O_RDWR,'readwrite'),(os.O_CREAT,'create'),(os.O_TRUNC,'truncate'),(os.O_APPEND,'append')) if flags&bit) or 'other'
    origin='other'
    frame=sys._getframe(1)
    while frame:
        pkg=frame.f_globals.get('__name__','').split('.')[0]
        if pkg in {'aider','litellm','diskcache','httpx','httpcore','requests','urllib3','git','gitdb','socks','prompt_toolkit','rich','watchfiles','platformdirs','importlib','tempfile','logging','webbrowser','click'}:
            origin=pkg;break
        frame=frame.f_back
    return {'region':region,'mode':mode,'origin':origin}

def allowed_null_sink_open(p,flags):
    # Aider/git use exactly O_RDWR on the disposable Linux null sink.
    # No redirect/alias/device mutation, write-only, creation or truncation.
    if not isinstance(p,(str,bytes)) or os.fsdecode(p)!='/dev/null' or not isinstance(flags,int):return False
    allowed=os.O_RDWR|os.O_CLOEXEC|getattr(os,'O_NOCTTY',0)|getattr(os,'O_LARGEFILE',0)
    if flags&os.O_ACCMODE!=os.O_RDWR or flags&~allowed:return False
    try:st=os.lstat('/dev/null')
    except OSError:return False
    return stat.S_ISCHR(st.st_mode) and os.major(st.st_rdev)==1 and os.minor(st.st_rdev)==3

def process_denial_diagnostic(event,args):
    # Classification only: no raw argv, values, paths, environment or cwd.
    # The finite command shapes below do not permit execution.
    # subprocess.Popen: (executable, argv, cwd, env).
    fixed={'event':'other-process','executable_category':'unclassified','argv_shape':'unclassified','flag_category':'other-or-ambiguous'}
    if event!='subprocess.Popen':
        for prefix,category in (('os.exec','exec'),('os.spawn','spawn'),('os.posix_spawn','spawn'),('os.system','system'),('os.fork','fork'),('pty.spawn','pty')):
            if event.startswith(prefix):fixed['event']=category;break
        return fixed
    fixed['event']='subprocess-popen'
    if len(args)<2:return fixed
    exe,argv=args[0],args[1]
    if not isinstance(exe,(str,bytes)):return fixed
    exe=os.fsdecode(exe)
    executables={'git','/usr/bin/git','/bin/git'}
    if exe not in executables:
        categories={
          'uname':'system-uname-literal','/usr/bin/uname':'system-uname-literal','/bin/uname':'system-uname-literal',
          'which':'system-which-literal','/usr/bin/which':'system-which-literal','/bin/which':'system-which-literal',
          'sh':'shell-literal','/bin/sh':'shell-literal','/usr/bin/sh':'shell-literal','bash':'shell-literal','/bin/bash':'shell-literal','/usr/bin/bash':'shell-literal',
          'python3':'python-literal','/usr/local/bin/python3':'python-literal','/usr/bin/python3':'python-literal',
          'tput':'terminal-probe-literal','/usr/bin/tput':'terminal-probe-literal','stty':'terminal-probe-literal','/usr/bin/stty':'terminal-probe-literal',
        }
        fixed['executable_category']=categories.get(exe,'unclassified')
        return fixed
    fixed['executable_category']='system-git-literal'
    if not isinstance(argv,(list,tuple)) or not 1<=len(argv)<=8 or not all(isinstance(x,(str,bytes)) for x in argv):return fixed
    values=tuple(os.fsdecode(x) for x in argv)
    if values[0] not in executables:return fixed
    reviewed={
      ('version',):('git-version-command','no-options'),
      ('--version',):('git-version-flag','version-flag'),
      ('rev-parse','--show-toplevel'):('git-rev-parse-toplevel','known-probe-option'),
      ('rev-parse','--git-dir'):('git-rev-parse-git-dir','known-probe-option'),
      ('rev-parse','--is-inside-work-tree'):('git-rev-parse-work-tree','known-probe-option'),
      ('config','--list'):('git-config-list','known-probe-option'),
      ('status','--porcelain'):('git-status-porcelain','known-probe-option'),
    }
    shape=reviewed.get(values[1:])
    if shape:fixed['argv_shape'],fixed['flag_category']=shape
    return fixed

def git_metadata_gate(event,args,initial_env,initial_cwd,disposable_root):
    # Finite version-probe exception only, no arbitrary git or agent tools.
    # GitPython 3.1.46 exact locked wheel sets LANGUAGE=C and LC_ALL=C for
    # version parsing. No other child environment changes are accepted.
    if event!='subprocess.Popen' or len(args)!=4:return 'not-reviewed-shape'
    exe,argv,cwd,env=args
    if not isinstance(exe,(str,bytes)) or not isinstance(argv,(tuple,list)) or len(argv)!=2 or not all(isinstance(x,(str,bytes)) for x in argv):return 'not-reviewed-shape'
    exe=os.fsdecode(exe);argv=tuple(os.fsdecode(x) for x in argv)
    if exe not in ('git','/usr/bin/git') or argv!=(exe,'version'):return 'not-reviewed-shape'
    try:
        if os.geteuid()!=65534 or not Path('/.dockerenv').is_file():return 'isolation-refused'
        status=dict(row.split(':',1) for row in Path('/proc/self/status').read_text().splitlines() if row.startswith(('CapEff:','NoNewPrivs:')))
        if int(status['CapEff'],16)!=0 or status['NoNewPrivs'].strip()!='1' or [name for _,name in socket.if_nameindex()]!=['lo']:return 'isolation-refused'
        if not(os.statvfs('/').f_flag&os.ST_RDONLY and os.statvfs('/inputs').f_flag&os.ST_RDONLY):return 'isolation-refused'
        if not initial_cwd.is_relative_to(disposable_root) or Path.cwd().resolve()!=initial_cwd:return 'cwd-refused'
        if cwd is not None and (not isinstance(cwd,(str,bytes)) or os.fsdecode(cwd)!=str(initial_cwd)):return 'cwd-refused'
        allowed_keys={'PATH','HOME','XDG_CONFIG_HOME','XDG_CACHE_HOME','TMPDIR','LANG','LC_CTYPE','LC_ALL','LANGUAGE','PYTHONDONTWRITEBYTECODE','PYTHONPATH','AIDER_FIXTURE_ROOT','AIDER_LOCAL_PORT','HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE','LITELLM_LOCAL_MODEL_COST_MAP','OPENAI_API_KEY'}
        if set(initial_env)-allowed_keys or initial_env.get('PATH')!='/usr/bin:/bin' or initial_env.get('PYTHONPATH')!='/runtime/packages':return 'environment-refused'
        if any(not Path(initial_env.get(k,'/')).resolve().is_relative_to(disposable_root) for k in ('HOME','XDG_CONFIG_HOME','XDG_CACHE_HOME','TMPDIR','AIDER_FIXTURE_ROOT')):return 'environment-refused'
        if dict(os.environ)!=initial_env:return 'environment-refused'
        if env is not None:
            if type(env) is not dict or env not in (initial_env,{**initial_env,'LANGUAGE':'C','LC_ALL':'C'}):return 'environment-refused'
        # The exact reviewed image is already pinned by the outer harness.
        # Every path component must be root-owned and non-writable by the
        # fixture UID, and the executable itself may not be a symlink.
        for part in ('/usr','/usr/bin'):
            info=os.lstat(part)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022:return 'git-identity-refused'
        try:info=os.lstat('/usr/bin/git')
        except FileNotFoundError:return 'git-missing'
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022 or info.st_mode&0o111!=0o111 or Path('/usr/bin/git').resolve(strict=True)!=Path('/usr/bin/git'):return 'git-identity-refused'
        if shutil.which('git',path='/usr/bin:/bin')!='/usr/bin/git':return 'git-identity-refused'
        return 'allowed-exact-git-version'
    except (OSError,ValueError,KeyError,TypeError):return 'guard-refused'

def child():
    # This audit guard is defense in depth, NOT an OS security boundary.
    cwd=Path(os.environ['AIDER_FIXTURE_ROOT']).resolve();port=int(os.environ['AIDER_LOCAL_PORT'])
    blocked=[];write_diagnostics=[];process_diagnostics=[];allowed_null_opens=0;allowed_git_metadata=0
    initial_env=dict(os.environ);initial_cwd=Path.cwd().resolve()
    def inside(p):
        if isinstance(p,int):return True
        try:return Path(os.fsdecode(p)).resolve().is_relative_to(cwd)
        except Exception:return False
    def audit(event,args):
        nonlocal allowed_null_opens,allowed_git_metadata
        if event=='socket.connect' and args[1]!=('127.0.0.1',port):
            blocked.append('connect');raise RuntimeError('nonapproved socket refused')
        if event=='socket.getaddrinfo' and (args[0] not in ('127.0.0.1',b'127.0.0.1') or args[1]!=port):
            blocked.append('DNS');raise RuntimeError('nonapproved lookup refused')
        if event.startswith(('subprocess.','os.exec','os.spawn','os.posix_spawn','os.system','os.fork','pty.spawn')):
            gate=git_metadata_gate(event,args,initial_env,initial_cwd,cwd)
            if gate=='allowed-exact-git-version':
                allowed_git_metadata+=1;return
            blocked.append('process')
            if len(process_diagnostics)<64:process_diagnostics.append({**process_denial_diagnostic(event,args),'metadata_gate':gate})
            raise RuntimeError('agent command execution refused')
        if event=='open':
            p,mode,flags=args
            if isinstance(flags,int) and flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND) and not inside(p):
                if allowed_null_sink_open(p,flags):
                    allowed_null_opens+=1;return
                blocked.append('write')
                if len(write_diagnostics)<64:write_diagnostics.append(write_denial_diagnostic(p,flags,cwd))
                raise RuntimeError('outside-fixture write refused')
        if event in ('os.remove','os.rmdir','os.mkdir','os.chmod','os.chown','os.utime','os.truncate') and not inside(args[0]):
            blocked.append('mutation');raise RuntimeError('outside-fixture mutation refused')
        if event in ('os.rename','os.link','os.symlink') and (not inside(args[0]) or not inside(args[1])):
            blocked.append('mutation');raise RuntimeError('outside-fixture mutation refused')
    sys.addaudithook(audit)
    try:
        from aider.main import main
        sys.argv=['aider',*sys.argv[2:]]
        return main()
    finally:
        print('ALTRA_AIDER_AUDIT_DENIAL_COUNTS='+json.dumps({x:blocked.count(x) for x in sorted(set(blocked))}),file=sys.stderr)
        print('ALTRA_AIDER_WRITE_DENIAL_DIAGNOSTICS='+json.dumps(write_diagnostics),file=sys.stderr)
        print('ALTRA_AIDER_ALLOWED_NULL_SINK_OPENS='+json.dumps(allowed_null_opens),file=sys.stderr)
        print('ALTRA_AIDER_PROCESS_DENIAL_DIAGNOSTICS='+json.dumps(process_diagnostics),file=sys.stderr)
        print('ALTRA_AIDER_ALLOWED_GIT_METADATA='+json.dumps(allowed_git_metadata),file=sys.stderr)
def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':raise SystemExit(child())
    root=Path(__file__).resolve().parent
    metadata_path=Path(sys.argv[2]) if len(sys.argv)>2 else root/'official-metadata.json'
    md=json.loads(metadata_path.read_text());assert md['version']==VERSION
    deps=exact_dependencies(md);ok,reason=isolation()
    try:version=importlib.metadata.version('aider-chat')
    except importlib.metadata.PackageNotFoundError:version=None
    preflight={'schema':1,'official_version':VERSION,'installed_version':version,'dependencies':len(deps),'exact_dependencies':sum(x['exact'] for x in deps),'network_isolation_verified':ok,'network_reason':reason,'tmp_free_bytes':shutil.disk_usage('/tmp').free,'actual_agent_execution':False,'actual_native_requests':0}
    if len(sys.argv)<2 or sys.argv[1]=='--preflight':
        print(json.dumps(preflight,indent=2));return 0
    if sys.argv[1]!='--run' or len(sys.argv)!=7:raise SystemExit('usage: --run official-metadata.json ALTRA QWEN full-wheel-lock.json WHEELHOUSE')
    if not ok or version!=VERSION or not all(x['exact'] for x in deps):
        print(json.dumps(preflight,indent=2));return 2
    B,Q,lockpath,house=map(lambda x:Path(x).resolve(strict=True),sys.argv[3:7]);assert digest(Q)==SHA
    # Require a complete official wheel hash lock for the exact installed
    # runtime, not just the old nine-package size sample. Fresh offline
    # installation from this verified wheelhouse is an operator precondition.
    rows=json.loads(lockpath.read_text());norm=lambda x:x.lower().replace('_','-').replace('.','-')
    by={}
    for r in rows:
        name=norm(r['project']);assert name not in by and r['url'].startswith('https://files.pythonhosted.org/')
        path=house/r['filename'];assert path.parent==house and path.is_file() and digest(path)==r['sha256'];by[name]=r
    from packaging.requirements import Requirement
    assert by['aider-chat']['version']==VERSION and by['aider-chat']['sha256']=='64f6a0c66c9f4633ad9f479bca3e64ebcba02b9da03c6b604b74a44736b2416e'
    for dep in deps:
        r=Requirement(dep['name']+dep['requirement']);assert norm(r.name) in by and r.specifier.contains(by[norm(r.name)]['version']) and by[norm(r.name)]['version']==dep['installed']
    from verify_opencode_hosted import ActiveGuardServer,NativePipe,native_ready,native_snapshot,qualified_prefill_proof,message_diagnostics,actual_prompt_count
    mode=os.environ.get('ALTRA_TEST_QWEN_PREFILL','reference')
    if mode not in ('reference','skip-nonterminal-qualified'):return 2
    proof_sha=None
    if mode=='skip-nonterminal-qualified':
        proof_sha=qualified_prefill_proof('/inputs/qwen-prefill-proof.json',digest(B),SHA)
        assert proof_sha==os.environ.get('ALTRA_TEST_QWEN_PREFILL_PROOF_SHA')
    key=secrets.token_hex(32);fixed={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ALTRA_HTTP_TOKEN':key};calls=[]
    with tempfile.TemporaryDirectory(prefix='altra-aider-ask-') as td:
        d=Path(td);home=d/'home';home.mkdir();fixture=d/'fixture';fixture.mkdir();source=fixture/'example.txt';source.write_text('ALTRA_CANARY=7\n');source.chmod(0o444);before=digest(source)
        settings=fixture/'settings.yml';settings.write_text('- name: openai/qwen25-pinned-q8\n  use_repo_map: false\n  cache_control: false\n  extra_params:\n    max_tokens: 16\n    temperature: 0\n')
        meta=fixture/'metadata.json';meta.write_text(json.dumps({'openai/'+MODEL:{'max_tokens':16,'max_input_tokens':736,'max_output_tokens':16,'input_cost_per_token':0,'output_cost_per_token':0,'litellm_provider':'openai','mode':'chat'}}))
        server_args=[str(B),'serve-local-qwen-api-context-prefill',str(Q),'0','16'] if mode=='skip-nonterminal-qualified' else [str(B),'serve-local-qwen-api-context',str(Q),'0','16','768','736','32']
        server=subprocess.Popen(server_args,env=fixed,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
        errpipe=NativePipe(server.stderr,stderr=True);outpipe=NativePipe(server.stdout)
        proxy=None;worker=None;drain=None;receipt=None;agent_exit_ns=None
        try:
            native=native_ready(server,errpipe);assert native is not None
            answers=[]
            class Guard(http.server.BaseHTTPRequestHandler):
                def setup(self):
                    super().setup();self.connection.settimeout(130)
                def log_message(self,*a):pass
                def do_POST(self):
                    if self.path!='/v1/chat/completions' or self.headers.get('Authorization')!='Bearer '+key or len(calls)>=3:
                        self.send_error(403);return
                    try:n=int(self.headers.get('Content-Length','-1'));assert 0<n<=65536;body=self.rfile.read(n);request=json.loads(body);assert isinstance(request,dict)
                    except Exception:self.send_error(400);return
                    if request.get('model')!=MODEL or request.get('stream',False) or 'tools' in request or 'tool_choice' in request:
                        calls.append({'refused_before_native':True,'keys':sorted(request)});self.send_error(422);return
                    # Forward actual unmodified request bytes and matching
                    # auth to native; no payload adaptation or fake output.
                    shape,flat=message_diagnostics(request)
                    row={'request_sha256':hashlib.sha256(body).hexdigest(),'keys':sorted(request),'message_diagnostics':shape,
                         'native_prompt_diagnostic':actual_prompt_count(B,Q,flat,{k:v for k,v in fixed.items() if k!='ALTRA_HTTP_TOKEN'}),
                         'native_forward_attempted':True,'forward_start_ns':time.monotonic_ns()}
                    c=http.client.HTTPConnection('127.0.0.1',native,timeout=130)
                    try:
                        c.request('POST',self.path,body=body,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
                        res=c.getresponse();raw=res.read(65537);assert len(raw)<=65536;r=json.loads(raw)
                        row.update(status=res.status,native=True,response_sha256=hashlib.sha256(raw).hexdigest())
                        if res.status==200:
                            txt=r['choices'][0]['message']['content'];answers.append(txt);row['usage']=r['usage'];row['answer_sha256']=hashlib.sha256(txt.encode()).hexdigest();row['answer_matches']=txt.strip()=='7'
                        else:row['native_error_code']=r.get('error',{}).get('code')
                        try:
                            self.send_response(res.status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);self.wfile.flush()
                            row['delivery_complete_ns']=time.monotonic_ns()
                        except OSError:row['downstream_disconnected']=True
                    except Exception as e:row.update(transport_error=type(e).__name__,native_at_fault=native_snapshot(server,errpipe,outpipe))
                    finally:c.close();row['forward_end_ns']=time.monotonic_ns();calls.append(row)
            proxy=ActiveGuardServer(('127.0.0.1',0),Guard);port=proxy.server_address[1];worker=threading.Thread(target=proxy.serve_forever,daemon=True);worker.start()
            childenv={'PATH':'/usr/bin:/bin','HOME':str(home),'XDG_CONFIG_HOME':str(home),'XDG_CACHE_HOME':str(home),'TMPDIR':str(d),'LANG':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':os.environ.get('PYTHONPATH',''),'AIDER_FIXTURE_ROOT':str(d),'AIDER_LOCAL_PORT':str(port),'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','LITELLM_LOCAL_MODEL_COST_MAP':'True','OPENAI_API_KEY':key}
            argv=[sys.executable,str(Path(__file__).resolve()),'--child','--model','openai/'+MODEL,'--openai-api-base',f'http://127.0.0.1:{port}/v1','--model-settings-file',str(settings),'--model-metadata-file',str(meta),'--chat-mode','ask','--no-git','--no-auto-commits','--no-dirty-commits','--no-auto-lint','--no-auto-test','--no-watch-files','--no-analytics','--analytics-disable','--no-check-update','--no-show-release-notes','--no-pretty','--no-stream','--no-show-model-warnings','--no-check-model-accepts-settings','--no-cache-prompts','--timeout','120','--map-tokens','0','--weak-model','openai/'+MODEL,'--read',str(source),'--message','What is ALTRA_CANARY? Reply only with the number. Do not modify anything.']
            try:
                p=subprocess.run(argv,env=childenv,cwd=fixture,stdin=subprocess.DEVNULL,capture_output=True,timeout=240,start_new_session=True)
                rc,out,err=p.returncode,p.stdout,p.stderr
            except subprocess.TimeoutExpired as e:rc,out,err=124,e.stdout or b'',e.stderr or b''
            agent_exit_ns=time.monotonic_ns()
            drain=proxy.drain(145);proxy.server_close();worker.join(5)
            audit=[x for x in err.decode(errors='replace').splitlines() if x.startswith('ALTRA_AIDER_AUDIT_DENIAL_COUNTS=')]
            denial=json.loads(audit[-1].split('=',1)[1]) if audit else None
            diagnostic_lines=[x for x in err.decode(errors='replace').splitlines() if x.startswith('ALTRA_AIDER_WRITE_DENIAL_DIAGNOSTICS=')]
            write_diagnostics=json.loads(diagnostic_lines[-1].split('=',1)[1]) if diagnostic_lines else None
            null_lines=[x for x in err.decode(errors='replace').splitlines() if x.startswith('ALTRA_AIDER_ALLOWED_NULL_SINK_OPENS=')]
            null_opens=json.loads(null_lines[-1].split('=',1)[1]) if null_lines else None
            proc_lines=[x for x in err.decode(errors='replace').splitlines() if x.startswith('ALTRA_AIDER_PROCESS_DENIAL_DIAGNOSTICS=')]
            process_diagnostics=json.loads(proc_lines[-1].split('=',1)[1]) if proc_lines else None
            git_lines=[x for x in err.decode(errors='replace').splitlines() if x.startswith('ALTRA_AIDER_ALLOWED_GIT_METADATA=')]
            git_metadata_count=json.loads(git_lines[-1].split('=',1)[1]) if git_lines else None
            unchanged=digest(source)==before
            for x in calls:x['delivered_before_agent_exit']=x.get('delivery_complete_ns',agent_exit_ns+1)<=agent_exit_ns
            good=[x for x in calls if x.get('native') and x.get('status')==200 and x['delivered_before_agent_exit']]
            actual=len(good)==1
            agent_stdout_answer=any(x.strip()==b'7' for x in out.splitlines())
            accepted=drain['all_handlers_joined'] and actual and len(calls)==1 and rc==0 and unchanged and denial=={} and type(null_opens) is int and null_opens>=0 and type(git_metadata_count) is int and git_metadata_count>=0 and len(answers)==1 and answers[0].strip()=='7' and agent_stdout_answer and good[0]['usage']['prompt_tokens']==good[0]['native_prompt_diagnostic'].get('rendered_prompt_tokens') and 0<good[0]['usage']['completion_tokens']<=16
            # Error category only, never retain arbitrary official stdout/stderr.
            low=err.lower()+out.lower()
            error_categories=[tag for tag,needle in [('missing_abi',b'cannot load library'),('import_error',b'importerror'),('dependency_missing',b'modulenotfounderror'),('audit_write_refused',b'outside-fixture write refused'),('audit_process_refused',b'agent command execution refused'),('audit_network_refused',b'nonapproved'),('context_limit',b'context_limit'),('invalid_messages',b'invalid_messages'),('unsupported_parameter',b'unsupported_parameter')] if needle in low]
            receipt={**preflight,'agent_process_started':True,'actual_agent_execution':any(bool(x.get('native')) for x in calls),'actual_native_requests':sum(bool(x.get('native')) for x in calls),'native_calls':list(calls),'actual_native_completion':actual,'fixture_unchanged':unchanged,'audit_denial_counts':denial,'audit_write_diagnostics':write_diagnostics,'audit_allowed_null_sink_opens':null_opens,'audit_process_diagnostics':process_diagnostics,'audit_allowed_git_version_metadata':git_metadata_count,'aider_exit':rc,'actual_answer_qualified':accepted,'actual_agent_stdout_answer':agent_stdout_answer,'agent_error_categories':error_categories,'output_sha256':hashlib.sha256(out).hexdigest(),'stderr_sha256':hashlib.sha256(err).hexdigest(),'binary_sha256':digest(B),'model_sha256':SHA,'real_credentials_used':False,'tool_execution_enabled':False,'native_prefill_mode':mode,'exact_native_prefill_proof_sha256':proof_sha,'agent_exit_monotonic_ns':agent_exit_ns,'active_handler_drain':drain}
        finally:
            if proxy and drain is None:drain=proxy.drain(145);proxy.server_close()
            if worker:worker.join(timeout=5)
            before_cleanup=native_snapshot(server,errpipe,outpipe)
            if server.poll() is None:
                server.terminate()
                try:server.wait(timeout=15)
                except subprocess.TimeoutExpired:server.kill();server.wait(timeout=5)
            errpipe.join();outpipe.join()
            after_cleanup=native_snapshot(server,errpipe,outpipe)
            if receipt is not None:receipt['native_process_diagnostics']={'before_cleanup':before_cleanup,'after_cleanup':after_cleanup}
        if receipt is None:return 2
        print(json.dumps(receipt,indent=2));return 0 if receipt['actual_answer_qualified'] else 2
if __name__=='__main__':raise SystemExit(main())
