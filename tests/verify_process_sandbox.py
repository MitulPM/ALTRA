#!/usr/bin/env python3
"""Actual opt-in native Linux process isolation; disposable paths only."""
import argparse, hashlib, json, os, pathlib, subprocess, tempfile
p=argparse.ArgumentParser();p.add_argument('--binary',required=True,type=pathlib.Path);p.add_argument('--tiny',required=True,type=pathlib.Path);a=p.parse_args()
binary=a.binary.resolve();tiny=a.tiny.resolve()
sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*args,cwd=None,expected=0):
    r=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=90,cwd=cwd)
    assert r.returncode==expected,(args[0],r.returncode,r.stderr[-1500:])
    if expected:assert not r.stdout
    return r
assert digest(tiny)==sha
opts=['--model',tiny,'--sha256',sha,'--max-tokens',4,'--threads',1,'--mode','scalar','--ids',1]
plain=run('generate',*opts).stdout
with tempfile.TemporaryDirectory(prefix='altra-sandbox-witness-') as d:
    root=pathlib.Path(d);os.chmod(root,0o700)
    disposable=root/'private-sentinel';disposable.write_bytes(b'never-change');os.chmod(disposable,0o600);initial=digest(disposable)
    # Independently establish actual file write permission; sandbox refusal
    # cannot be attributed to ordinary Unix permissions.
    fd=os.open(disposable,os.O_WRONLY);os.close(fd)
    status=json.loads(run('sandbox-probe',disposable,cwd=root).stdout)
    assert status['no_new_privileges'] and status['kernel_seccomp_filter_mode']==2
    assert status['filter_count_before'] is None or status['filter_count_after']==status['filter_count_before']+1
    assert {k:v for k,v in status.items() if k not in ('no_new_privileges','kernel_seccomp_filter_mode','filter_count_before','filter_count_after')}=={'schema':1,'sandbox':'linux-seccomp-default-deny','tsync':True,'readonly_open':True,'write_open_refused':True,'write_open_errno':1,'socket_errno':1,'exec_errno':1,'filesystem_read_confidentiality':False}
    assert digest(disposable)==initial
    before=set(root.iterdir())
    actual=run('sandbox-generate',*opts,cwd=root)
    assert actual.stdout==plain and b'sandbox=linux-seccomp-default-deny' in actual.stderr
    assert set(root.iterdir())==before and digest(disposable)==initial
    alias=root/'model-link';alias.symlink_to(tiny)
    run('sandbox-generate','--model',alias,*opts[2:],expected=2)
    run('sandbox-probe',alias,expected=2)
    wrong=opts[:];wrong[3]='0'*64
    run('sandbox-generate',*wrong,expected=2)
    run('sandbox-generate','--model',tiny,'--max-tokens',1,'--threads',1,'--ids',1,expected=2)
    multiple=opts[:];multiple[7]=2
    run('sandbox-generate',*multiple,expected=2)
    # Fresh ordinary invocation still works; filter is process-local.
    assert run('generate',*opts).stdout==plain and digest(tiny)==sha
print(json.dumps({'schema':1,'status':'passed','binary_sha256':digest(binary),'model_sha256':sha,'kernel_probe':status,'ordinary_output_ids':[int(x) for x in plain.splitlines()],'sandbox_output_identical':True,'no_persistent_files_added':True,'owner_only_disposable_unchanged':True,'symlink_wrong_digest_missing_digest_multiworker_refused':True,'ordinary_new_process_unchanged':True,'landlock_qualified':False,'full_filesystem_read_isolation':False,'cross_os_qualified':False}))
