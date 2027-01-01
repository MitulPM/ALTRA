#!/usr/bin/env python3
"""Isolated official Aider wheel install and read-only native ask witness."""
import hashlib,json,os,platform,re,secrets,shutil,stat,subprocess,sys,sysconfig,tempfile,threading
from pathlib import Path
IMAGE="docker.io/library/python@sha256:389e902ef17f72e4f0675962b09a07e584f26fab3d15f927926cade9dfcfa6c4"
IMAGE_ID="sha256:19cb58cb84890aba5904110d918126bfed5be047d20a0ac3e2d4f1daf96bd6d2"
IMAGE_INDEX="sha256:6a5147c10864953ec4f0bfb231392018cf6eef451f6226a1355f8009864d4a31"
def hs(raw):return hashlib.sha256(raw).hexdigest()
def sha(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def official_host_metadata():
    # Read only actual identities from this digest-pinned image. No package
    # install, tool execution or permission expansion. Unknown tool argv is
    # still refused by the separate Aider audit gate.
    assert sys.version_info[:3]==(3,12,16) and os.uname().machine=='x86_64'
    abi=sysconfig.get_config_var('SOABI');assert abi=='cpython-312-x86_64-linux-gnu'
    release=dict(x.split('=',1) for x in Path('/etc/os-release').read_text().splitlines() if '=' in x and not x.startswith('#'))
    assert release.get('ID','').strip('"')=='debian' and release.get('VERSION_CODENAME','').strip('"')=='trixie'
    for path in ('/usr','/usr/bin'):
        info=os.lstat(path);assert stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022
    tools={}
    for name in ('git','uname'):
        path=Path('/usr/bin')/name
        info=os.lstat(path);assert stat.S_ISREG(info.st_mode) and info.st_uid==0 and not info.st_mode&0o6022 and info.st_mode&0o111==0o111
        assert path.resolve(strict=True)==path and shutil.which(name,path='/usr/bin:/bin')==str(path)
        assert 0<info.st_size<=64*1024*1024
        tools[name]={'path':str(path),'sha256':sha(path),'size_bytes':info.st_size,'uid':info.st_uid,'mode':oct(stat.S_IMODE(info.st_mode))}
    return {'python_version':'3.12.16','python_soabi':abi,'architecture':'linux/amd64','distribution':'debian-trixie','official_image_index':IMAGE_INDEX,'tool_identities':tools,'tools_executed_by_preflight':False}

def classify_install_failure(stdout,stderr,selected):
    # Fixed public error categories only; never emit arbitrary stderr,
    # paths, environment values or dependency response text.
    text=(stdout+stderr).decode("utf-8",errors="replace").lower()
    tests={"missing-distribution":("no matching distribution found","could not find a version that satisfies"),
           "dependency-conflict":("resolutionimpossible","conflicting dependencies","conflict is caused"),
           "unsupported-python":("requires a different python","requires-python"),
           "hash-mismatch":("do not match the hashes","hashes are required"),
           "storage-capacity":("no space left on device","disk quota exceeded"),
           "permission-or-readonly":("permission denied","read-only file system"),
           "invalid-wheel":("invalid wheel","not a supported wheel"),
           "process-memory":("memoryerror","cannot allocate memory")}
    findings=[k for k,values in tests.items() if any(v in text for v in values)]
    norm=lambda x:re.sub(r"[-_.]+","-",x.lower())
    allowed={norm(x) for x in selected}
    missing={norm(x) for x in re.findall(r"(?:no matching distribution found for|could not find a version that satisfies the requirement) ([a-z0-9_.-]+)",text)}
    return {"categories":findings or ["unclassified"],"known_missing_selected_packages":sorted(missing&allowed),"raw_error_disclosed":False}

def inside():
    from verify_opencode_hosted import preflight,qualified_prefill_proof,QSHA
    base={'schema':1,'container_image':IMAGE,'container_config':IMAGE_ID,'container_index':IMAGE_INDEX,'named_host_accepted':False,'actual_agent_started':False,'native_requests':0,'cloud_fallback':False,'real_credentials_used':False}
    inputs=Path('/inputs');runtime=Path('/runtime/packages');wheelhouse=inputs/'wheelhouse'
    try:
        assert os.geteuid()==65534 and sys.version_info[:3]==(3,12,16)
        rows=dict(x.split(':',1) for x in Path('/proc/self/status').read_text().splitlines() if ':' in x)
        assert rows['NoNewPrivs'].strip()=='1' and int(rows['CapEff'].strip(),16)==0
        assert os.statvfs('/').f_flag&os.ST_RDONLY and os.statvfs(inputs).f_flag&os.ST_RDONLY
        assert not Path('/var/run/docker.sock').exists()
        base['isolation']={**preflight(),'nonroot_uid':os.geteuid(),'root_read_only':True,'input_read_only':True,'no_new_privileges':True}
        base['official_host_metadata']=official_host_metadata()
        proof_sha=qualified_prefill_proof(inputs/'qwen-prefill-proof.json',sha(inputs/'altra'),sha(inputs/'qwen.gguf'))
        assert proof_sha==os.environ.get('ALTRA_TEST_QWEN_PREFILL_PROOF_SHA') and os.environ.get('ALTRA_TEST_QWEN_PREFILL')=='skip-nonterminal-qualified'
        base['exact_native_prefill_proof_sha256']=proof_sha
        lock=json.loads((inputs/'wheel-lock.json').read_text())
        assert len(lock)>=100 and len(lock)<=150
        assert {x.name for x in wheelhouse.iterdir()}=={r['filename'] for r in lock}
        for row in lock:
            f=wheelhouse/row['filename'];assert f.parent==wheelhouse and f.is_file() and not f.is_symlink() and f.stat().st_size==row['bytes'] and sha(f)==row['sha256']
        req=''.join(f'{r["project"]}=={r["version"]} --hash=sha256:{r["sha256"]}\n' for r in lock)
        assert (inputs/'requirements.txt').read_text()==req
        base.update(wheelhouse_count=len(lock),wheelhouse_bytes=sum(r['bytes'] for r in lock),wheel_lock_sha256=sha(inputs/'wheel-lock.json'),requirements_sha256=sha(inputs/'requirements.txt'))
    except Exception as e:return {**base,'status':'blocked_isolation_or_exact_proof','failure_type':type(e).__name__}
    # No package installation, imports or executable outside this isolation.
    # Only wheel data; pip source builds and network indexes disallowed.
    env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/home/test','LANG':'C.UTF-8','PIP_NO_INDEX':'1','PIP_DISABLE_PIP_VERSION_CHECK':'1','PYTHONDONTWRITEBYTECODE':'1','TMPDIR':'/tmp'}
    cmd=[sys.executable,'-m','pip','install','--no-index','--no-cache-dir','--no-compile','--only-binary=:all:','--require-hashes','--find-links',str(wheelhouse),'--target',str(runtime),'-r',str(inputs/'requirements.txt')]
    def run(args,timeout,extra=None):return subprocess.run(args,env={**env,**(extra or {})},stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
    space_before={p:shutil.disk_usage(p).free for p in ('/tmp','/runtime')}
    minimum=space_before.copy();stop=threading.Event()
    def sample_space():
        while not stop.wait(0.05):
            for p in minimum:minimum[p]=min(minimum[p],shutil.disk_usage(p).free)
    observer=threading.Thread(target=sample_space,daemon=True);observer.start()
    try:install=run(cmd,240)
    finally:stop.set();observer.join(timeout=2)
    base.update(offline_install_exit=install.returncode,offline_install_output_sha256=hs(install.stdout+install.stderr),offline_install_free_bytes_before=space_before,offline_install_free_bytes_after={p:shutil.disk_usage(p).free for p in space_before},offline_install_min_sampled_free_bytes=minimum)
    if install.returncode:return {**base,'status':'blocked_exact_offline_wheel_install','diagnostic_category':'missing_or_incompatible_exact_dependency','failure_diagnostics':classify_install_failure(install.stdout,install.stderr,[x['project'] for x in lock])}
    extra={'PYTHONPATH':str(runtime),'ALTRA_TEST_QWEN_PREFILL':'skip-nonterminal-qualified','ALTRA_TEST_QWEN_PREFILL_PROOF_SHA':proof_sha}
    check=run([sys.executable,'-m','pip','check'],60,extra)
    base.update(pip_check_exit=check.returncode,pip_check_output_sha256=hs(check.stdout+check.stderr))
    if check.returncode:return {**base,'status':'blocked_dependency_consistency'}
    command=[sys.executable,str(inputs/'qualify_aider_local.py'),'--run',str(inputs/'aider-official-metadata.json'),str(inputs/'altra'),str(inputs/'qwen.gguf'),str(inputs/'wheel-lock.json'),str(wheelhouse)]
    result=run(command,450,extra)
    base['agent_harness_exit']=result.returncode;base['agent_harness_stderr_sha256']=hs(result.stderr)
    try:receipt=json.loads(result.stdout)
    except Exception:return {**base,'status':'blocked_agent_harness_no_receipt','diagnostic_category':'harness_failure','stdout_sha256':hs(result.stdout),'stderr_sha256':hs(result.stderr)}
    accepted=result.returncode==0 and receipt.get('actual_answer_qualified') is True and receipt.get('actual_agent_execution') is True
    return {**base,'status':'accepted_read_only_named_host' if accepted else 'observed_named_host_not_accepted','named_host_accepted':accepted,'actual_agent_started':receipt.get('agent_process_started',False),'native_requests':receipt.get('actual_native_requests',0),'actual':receipt}
def outside(path):
    assert os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_OS')=='Linux' and platform.machine()=='x86_64'
    runner=Path(os.environ['RUNNER_TEMP']).resolve();inputs=Path(path).resolve(strict=True)
    assert inputs.is_relative_to(runner) and inputs.is_dir()
    expected={'altra','qwen.gguf','qwen-prefill-proof.json','wheelhouse','wheel-lock.json','requirements.txt','aider-official-metadata.json','qualify_aider_local.py','verify_opencode_hosted.py','verify_aider_docker.py'}
    assert {x.name for x in inputs.iterdir()}==expected
    for f in inputs.iterdir():assert not f.is_symlink() and (f.is_dir() if f.name=='wheelhouse' else f.is_file())
    from verify_opencode_hosted import qualified_prefill_proof
    proof_sha=qualified_prefill_proof(inputs/'qwen-prefill-proof.json',sha(inputs/'altra'),sha(inputs/'qwen.gguf'))
    base={'schema':1,'container_image':IMAGE,'container_config':IMAGE_ID,'container_index':IMAGE_INDEX,'named_host_accepted':False,'actual_agent_started':False,'native_requests':0,'cloud_fallback':False}
    with tempfile.TemporaryDirectory(prefix='altra-aider-docker-',dir=runner) as td:
        env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL')};env['DOCKER_CONFIG']=td
        def call(args,timeout):return subprocess.run(args,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
        r=call(['docker','pull','--platform','linux/amd64',IMAGE],300)
        if r.returncode:return {**base,'status':'blocked_official_image_pull','stderr_sha256':hs(r.stderr)}
        r=call(['docker','image','inspect',IMAGE],30)
        if r.returncode:return {**base,'status':'blocked_official_image_inspect','stderr_sha256':hs(r.stderr)}
        im=json.loads(r.stdout)[0]
        if (im.get('Id'),im.get('Os'),im.get('Architecture'))!=(IMAGE_ID,'linux','amd64'):return {**base,'status':'blocked_official_image_identity'}
        name='altra-aider-proof-'+secrets.token_hex(8)
        args=['docker','run','--rm','--name',name,'--pull','never','--platform','linux/amd64','--network','none','--user','65534:65534','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','128','--memory','4g',
              '--tmpfs','/home/test:rw,nosuid,nodev,noexec,uid=65534,gid=65534,mode=0700,size=128m','--tmpfs','/work:rw,nosuid,nodev,noexec,uid=65534,gid=65534,mode=0700,size=64m','--tmpfs','/runtime:rw,nosuid,nodev,exec,uid=65534,gid=65534,mode=0700,size=2g','--tmpfs','/tmp:rw,nosuid,nodev,noexec,mode=1777,size=1g',
              '--mount',f'type=bind,source={inputs},target=/inputs,readonly','--workdir','/work',
              '--env','HOME=/home/test','--env','LANG=C.UTF-8','--env','PYTHONDONTWRITEBYTECODE=1',
              '--env','ALTRA_TEST_QWEN_PREFILL=skip-nonterminal-qualified','--env','ALTRA_TEST_QWEN_PREFILL_PROOF_SHA='+proof_sha,
              '--entrypoint','/usr/local/bin/python3',IMAGE,'/inputs/verify_aider_docker.py','--inside']
        try:r=call(args,800)
        except subprocess.TimeoutExpired:
            cleanup=call(['docker','rm','-f',name],30);return {**base,'status':'blocked_container_deadline','cleanup_exit':cleanup.returncode,'actual_agent_started':None,'native_requests':None}
        try:receipt=json.loads(r.stdout);assert r.returncode==0 and receipt['schema']==1 and receipt['container_image']==IMAGE
        except Exception:return {**base,'status':'blocked_container_receipt_or_exit','exit':r.returncode,'stdout_sha256':hs(r.stdout),'stderr_sha256':hs(r.stderr),'actual_agent_started':None}
        return receipt
if __name__=='__main__':
    if sys.argv[1:]==['--inside']:
        try:answer=inside()
        except Exception as e:answer={'schema':1,'container_image':IMAGE,'container_config':IMAGE_ID,'container_index':IMAGE_INDEX,'status':'blocked_inside_harness_exception','named_host_accepted':False,'failure_type':type(e).__name__,'actual_agent_started':None}
    elif len(sys.argv)==3 and sys.argv[1]=='--inputs':answer=outside(sys.argv[2])
    else:raise SystemExit('usage: verify_aider_docker.py --inputs <verified runner temp inputs>')
    print(json.dumps(answer,indent=2))
