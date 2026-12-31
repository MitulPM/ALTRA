#!/usr/bin/env python3
"""Exact official Python image, isolated hosted nonroot OpenCode test."""
import hashlib,json,os,platform,secrets,subprocess,sys,tempfile
from pathlib import Path
IMAGE="docker.io/library/python@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd"
IMAGE_ID="sha256:723f5e668f1236dad0dddf33cafd94cf6761ae91d42885cc04213133fb41d6d9"
def digest(raw):return hashlib.sha256(raw).hexdigest()
def inside():
    import verify as shared
    base={'schema':1,'container_image':IMAGE,'container_config':IMAGE_ID,'named_host_accepted':False,'actual_agent_started':False,'native_requests':0,'cloud_fallback':False}
    try:
        assert os.geteuid()!=0
        rows=dict(x.split(':',1) for x in Path('/proc/self/status').read_text().splitlines() if ':' in x)
        assert rows['NoNewPrivs'].strip()=='1' and int(rows['CapEff'].strip(),16)==0
        # Root filesystem and input files must be mounted read-only. No
        # Docker socket, host checkout or real home in the isolated process.
        assert os.statvfs('/').f_flag&os.ST_RDONLY
        assert os.statvfs('/inputs').f_flag&os.ST_RDONLY
        assert not Path('/var/run/docker.sock').exists()
        iso=shared.preflight()
        base.update(container_preflight={**iso,'nonroot_uid':os.geteuid(),'root_read_only':True,'input_read_only':True,'no_new_privileges':True})
    except Exception as e:return {**base,'status':'blocked_container_isolation_preflight','failure_type':type(e).__name__,'failure':str(e)[:300]}
    # No OpenCode invocation before this point. ldd occurs only on the
    # exact official verified binaries inside the verified isolated container.
    for f in ('/inputs/altra','/inputs/opencode'):
        try:r=subprocess.run(['/usr/bin/ldd',f],capture_output=True,timeout=15)
        except Exception as e:return {**base,'status':'blocked_runtime_abi_preflight','file':Path(f).name,'failure_type':type(e).__name__}
        raw=r.stdout+r.stderr;lower=raw.lower()
        if b'not found' in lower or (r.returncode and b'not a dynamic executable' not in lower and b'statically linked' not in lower):
            return {**base,'status':'blocked_runtime_abi_preflight','file':Path(f).name,'ldd_exit':r.returncode,'ldd_sha256':digest(raw),'missing_abi_lines':[x.decode(errors='replace')[:200] for x in raw.splitlines() if b'not found' in x.lower()]}
    # Reuse exact native wire gate. No provider, payload or model change.
    sys.argv=['verify','/inputs/altra','/inputs/qwen.gguf','/inputs/opencode']
    try:return {**base,**shared.run()}
    except Exception as e:return {**base,'status':'blocked_shared_wire_harness','actual_agent_started':None,'native_requests':None,'failure_type':type(e).__name__,'failure_sha256':digest(str(e).encode())}
def outside(path,qualified_prefill=False):
    assert os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_OS')=='Linux'
    assert platform.machine()=='x86_64'
    runner=Path(os.environ['RUNNER_TEMP']).resolve();inputs=Path(path).resolve(strict=True)
    assert inputs.is_relative_to(runner) and inputs.is_dir()
    expected={'altra','qwen.gguf','opencode','verify.py','docker_verify.py'}
    if qualified_prefill:expected.add('qwen-prefill-proof.json')
    assert set(x.name for x in inputs.iterdir())==expected
    for x in inputs.iterdir():assert x.is_file() and not x.is_symlink()
    base={'schema':1,'container_image':IMAGE,'container_config':IMAGE_ID,'named_host_accepted':False,'actual_agent_started':False,'native_requests':0,'cloud_fallback':False}
    prefill_env=[]
    if qualified_prefill:
        # Import only reviewed checkout's pure proof validator; no official
        # runner invocation outside the isolated container.
        from verify_opencode_hosted import qualified_prefill_proof,sha
        try:proof_sha=qualified_prefill_proof(inputs/'qwen-prefill-proof.json',sha(inputs/'altra'),sha(inputs/'qwen.gguf'))
        except Exception as e:return {**base,'status':'blocked_exact_native_prefill_proof','failure_type':type(e).__name__}
        prefill_env=['--env','ALTRA_TEST_QWEN_PREFILL=skip-nonterminal-qualified','--env','ALTRA_TEST_QWEN_PREFILL_PROOF_SHA='+proof_sha]
    with tempfile.TemporaryDirectory(prefix='altra-docker-config-',dir=runner) as td:
        env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL')};env['DOCKER_CONFIG']=td
        def call(args,timeout):return subprocess.run(args,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
        r=call(['docker','pull','--platform','linux/amd64',IMAGE],300)
        if r.returncode:return {**base,'status':'blocked_official_image_pull','exit':r.returncode,'stderr_sha256':digest(r.stderr)}
        ins=call(['docker','image','inspect',IMAGE],30)
        if ins.returncode:return {**base,'status':'blocked_official_image_inspect','exit':ins.returncode,'stderr_sha256':digest(ins.stderr)}
        im=json.loads(ins.stdout)[0]
        if (im.get('Id'),im.get('Os'),im.get('Architecture'))!=(IMAGE_ID,'linux','amd64'):return {**base,'status':'blocked_official_image_identity'}
        name='altra-opencode-proof-'+secrets.token_hex(8)
        args=['docker','run','--rm','--name',name,'--pull','never','--platform','linux/amd64','--network','none','--user','65534:65534','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','128','--memory','4g','--tmpfs','/home/test:rw,nosuid,nodev,noexec,uid=65534,gid=65534,mode=0700,size=128m','--tmpfs','/work:rw,nosuid,nodev,noexec,uid=65534,gid=65534,mode=0700,size=64m','--tmpfs','/tmp:rw,nosuid,nodev,noexec,mode=1777,size=128m','--mount',f'type=bind,source={inputs},target=/inputs,readonly','--workdir','/work','--env','HOME=/home/test','--env','LANG=C.UTF-8','--env','PYTHONDONTWRITEBYTECODE=1',*prefill_env,'--entrypoint','/usr/local/bin/python3',IMAGE,'/inputs/docker_verify.py','--inside']
        try:r=call(args,360)
        except subprocess.TimeoutExpired:
            cleanup=call(['docker','rm','-f',name],30)
            return {**base,'status':'blocked_container_deadline','cleanup_exit':cleanup.returncode,'actual_agent_started':None,'native_requests':None}
        if r.returncode:return {**base,'status':'blocked_container_launch_or_process_failure','actual_agent_started':None,'native_requests':None,'exit':r.returncode,'stdout_sha256':digest(r.stdout),'stderr_sha256':digest(r.stderr)}
        try:receipt=json.loads(r.stdout);assert receipt['schema']==1 and receipt['container_image']==IMAGE and receipt['container_config']==IMAGE_ID
        except Exception:return {**base,'status':'blocked_container_receipt','actual_agent_started':None,'native_requests':None,'stdout_sha256':digest(r.stdout),'stderr_sha256':digest(r.stderr)}
        return receipt
if __name__=='__main__':
    if sys.argv[1:]==['--inside']:result=inside()
    elif len(sys.argv)==3 and sys.argv[1]=='--inputs':result=outside(sys.argv[2])
    elif len(sys.argv)==4 and sys.argv[1]=='--inputs' and sys.argv[3]=='--qualified-prefill':result=outside(sys.argv[2],qualified_prefill=True)
    else:raise SystemExit('usage: verify_opencode_docker.py --inputs <verified runner temp inputs> [--qualified-prefill]')
    print(json.dumps(result,indent=2))
