"""Installed ordinary first-run witness with a real child-only network-denying filter."""
import ctypes,errno,hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def verify(binary,model):
    assert sys.platform=="linux" and sha(model)==SHA
    lib=ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
    lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint];lib.seccomp_rule_add.restype=ctypes.c_int
    lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_load.restype=ctypes.c_int
    lib.seccomp_release.argtypes=[ctypes.c_void_p]
    names=("socket","socketpair","connect","bind","listen","accept","accept4","sendto","sendmsg","sendmmsg","recvfrom","recvmsg","recvmmsg","io_uring_setup")
    syscalls=[lib.seccomp_syscall_resolve_name(x.encode()) for x in names]
    assert all(n>=0 for n in syscalls)
    def deny_network():
        # Only the disposable child is affected. Every failure is fatal.
        ctx=lib.seccomp_init(0x7fff0000)
        if not ctx:os._exit(125)
        for n in syscalls:
            if lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,n,0)!=0:os._exit(125)
        if lib.seccomp_load(ctx)!=0:os._exit(125)
        lib.seccomp_release(ctx)
    with tempfile.TemporaryDirectory(prefix="altra-installed-offline-") as folder:
        d=Path(folder)
        env={"PATH":"/usr/bin:/bin","HOME":folder,"XDG_CACHE_HOME":str(d/"cache"),"XDG_CONFIG_HOME":str(d/"config"),"LC_ALL":"C"}
        # Actual denied AF_INET socket; no inherited descriptors or proxy.
        probe=subprocess.run([sys.executable,"-c","import socket,errno;\ntry: socket.socket(socket.AF_INET,socket.SOCK_STREAM)\nexcept OSError as e: assert e.errno==errno.EPERM\nelse: raise RuntimeError('network allowed')"],env=env,cwd=d,preexec_fn=deny_network,close_fds=True,stdin=subprocess.DEVNULL,capture_output=True,timeout=15)
        assert probe.returncode==0,probe.stderr
        records=[]
        def call(*args,exit=0):
            start=time.monotonic_ns()
            r=subprocess.run([binary,*map(str,args)],env=env,cwd=d,preexec_fn=deny_network,close_fds=True,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
            records.append({"command":args[0],"elapsed_ns":time.monotonic_ns()-start,"exit":r.returncode,"stdout_sha256":hashlib.sha256(r.stdout).hexdigest()})
            assert r.returncode==exit,(args,r.returncode,r.stdout[:600],r.stderr[-600:])
            return r
        inventory=json.loads(call("inspect-gguf",model,"--hash").stdout)
        assert inventory["actual_availability"]["file_sha256"]==SHA and not inventory["generation_admitted"]
        receipt=json.loads(call("verify-model",model,SHA).stdout)
        assert receipt["expected_match"] and not receipt["runtime_validated"]
        opts=["--model",model,"--sha256",SHA,"--context",128,"--max-tokens",2,"--threads",1,"--mode","scalar","--ids",1]
        plan=json.loads(call("dry-run",*opts).stdout)
        assert plan["model_sha256"]==SHA and plan["graph_validation_passed"] and not plan["inference_run"] and not plan["network_requests"]
        ids=call("run",*opts).stdout
        assert ids==b"9038\n2501\n" and call("generate",*opts).stdout==ids
        bad=opts[:];bad[3]="0"*64
        assert not call("run",*bad,exit=2).stdout
        bad=opts[:];bad[1]=d/"missing.gguf"
        assert not call("run",*bad,exit=2).stdout
        assert call("run",*opts).stdout==ids
        assert sha(model)==SHA and not list(d.iterdir()),list(d.iterdir())
        return {"schema":1,"binary_sha256":sha(binary),"model_sha256":SHA,"network_socket_probe_eperm":True,
                "child_network_syscalls_refused":list(names),"output_ids":[9038,2501],"ordinary_inspect_plan_generate_recovery":True,
                "no_repack_or_download":True,"empty_private_home_unchanged":True,"results":records,
                "scope":"Linux source-built/installed ordinary local workflow, no universal networking isolation or GPU claim"}
