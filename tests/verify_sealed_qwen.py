"""Actual 675MB Qwen immutable Linux anonymous map; no source copies/mutation."""
import argparse, errno,fcntl,hashlib,json,mmap,os,signal,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--qwen',type=Path,required=True);a=p.parse_args()
SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
b=a.binary.resolve();m=a.qwen.resolve();assert os.uname().sysname=='Linux' and digest(m)==SHA
def run(*args,ok=True):
    r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=300)
    assert (r.returncode==0)==ok,(r.returncode,r.stderr[-1000:])
    if not ok:assert not r.stdout and b'snapshot ready' not in r.stderr
    return r.stdout
ids=['1'];steps=8;context=32
baseline=run('generate','--model',m,'--sha256',SHA,'--mode','q8zen4','--context',context,'--max-tokens',steps,'--ids',*ids)
proc=subprocess.Popen([str(b),'sealed-qwen-run',str(m),SHA,str(context),str(steps),*ids],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
stopped=False
try:
    import select
    ready,_,_=select.select([proc.stderr],[],[],300);assert ready
    marker=proc.stderr.readline();assert b'ALTRA sealed Qwen snapshot ready' in marker and proc.poll() is None,marker
    proc.send_signal(signal.SIGSTOP);_,status=os.waitpid(proc.pid,os.WUNTRACED);assert os.WIFSTOPPED(status);stopped=True
    maps=Path(f'/proc/{proc.pid}/maps').read_text();assert 'memfd:altra-sealed-gguf' in maps and str(m) not in maps
    candidates=[p for p in Path(f'/proc/{proc.pid}/fd').iterdir() if 'memfd:altra-sealed-gguf' in os.readlink(p)]
    assert len(candidates)==1
    fd=os.open(candidates[0],os.O_RDWR|os.O_CLOEXEC)
    try:
        flags=fcntl.fcntl(fd,1034);assert flags&15==15 and os.fstat(fd).st_size==m.stat().st_size
        negatives=[]
        for name,act in [('pwrite',lambda:os.pwrite(fd,b'x',0)),('shrink',lambda:os.ftruncate(fd,1)),('grow',lambda:os.ftruncate(fd,m.stat().st_size+1)),('shared-writable-map',lambda:mmap.mmap(fd,4096,flags=mmap.MAP_SHARED,prot=mmap.PROT_READ|mmap.PROT_WRITE)),('modify-seals',lambda:fcntl.fcntl(fd,1033,16))]:
            try:res=act()
            except OSError as e:assert e.errno==errno.EPERM;negatives.append(name)
            else:
                if hasattr(res,'close'):res.close()
                raise AssertionError(name)
    finally:os.close(fd)
    proc.send_signal(signal.SIGCONT);stopped=False
    out,err=proc.communicate(timeout=300);assert proc.returncode==0 and out==baseline,(proc.returncode,err[-1000:],out,baseline)
    row=json.loads(next(l[len(b'ALTRA sealed-large '):] for l in err.splitlines() if l.startswith(b'ALTRA sealed-large ')))
    assert row['model_bytes']==675710816 and row['all_four_kernel_seals_verified'] and not row['fallback']
finally:
    if stopped:proc.send_signal(signal.SIGCONT)
    if proc.poll() is None:proc.kill();proc.wait()
for args in [(m,'0'*64,context,steps,*ids),(m,SHA,129,steps,*ids),(m,SHA,context,17,*ids),(m,SHA,context,steps,'151936')]:
    run('sealed-qwen-run',*args,ok=False)
assert digest(m)==SHA
print(json.dumps({'binary_sha256':digest(b),'artifact_sha256':SHA,'actual_tokens':list(map(int,out.split())),'kernel_seal_mask':flags,'external_eperm_operations':negatives,'live_read_only_memfd':True,'original_model_unchanged':True,'native_receipt':row,'source_mutation_large_not_tested':True,'other_OS_not_qualified':True},indent=2))
