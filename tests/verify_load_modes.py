#!/usr/bin/env python3
import argparse, hashlib, json, os, pathlib, resource, subprocess, tempfile
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('tiny',type=pathlib.Path);p.add_argument('qwen',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();tiny=a.tiny.resolve();qwen=a.qwen.resolve();ts='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';qs='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def digest(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
assert digest(tiny)==ts and digest(qwen)==qs
def cli(*args,code=0,preexec_fn=None):
 r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=180,preexec_fn=preexec_fn)
 assert r.returncode==code,(args[:4],r.returncode,r.stderr[-1400:],r.stdout[-1000:]);return r
def receipt(r):return json.loads(next(x.split(b'ALTRA manual-memory-state ',1)[1] for x in r.stderr.splitlines() if b'ALTRA manual-memory-state ' in x))
with tempfile.TemporaryDirectory(prefix='altra-lock-probe-') as td:
 probe=pathlib.Path(td)/'opaque.bin';probe.write_bytes(b'x'*4096);original=digest(probe)
 lock=json.loads(cli('memory-lock-probe',probe,original).stdout)
 assert lock['actual_locked_delta_bytes']>=4096 and lock['actual_unlocked'] and lock['mapped_bytes']==4096 and not lock['model_inference_qualified'] and not lock['rlimit_changed']
 assert not cli('memory-lock-probe',probe,'0'*64,code=2).stdout
 def zero():resource.setrlimit(resource.RLIMIT_MEMLOCK,(0,0))
 assert not cli('memory-lock-probe',probe,original,code=2,preexec_fn=zero).stdout
 assert digest(probe)==original
base=['--model',tiny,'--sha256',ts,'--context',128,'--max-tokens',1,'--mode','scalar','--threads',1]
r=cli('generate',*base,'--load-mode','mlock','--ids',1,code=2,preexec_fn=zero)
assert not r.stdout and b'RLIMIT_MEMLOCK' in r.stderr
lim=resource.getrlimit(resource.RLIMIT_MEMLOCK)[0]
locked_full=False
if lim!=-1 and lim<tiny.stat().st_size:
 r=cli('generate',*base,'--load-mode','mlock','--ids',1,code=2);assert not r.stdout and b'RLIMIT_MEMLOCK' in r.stderr
else:
 r=subprocess.run([str(b),'generate',*map(str,base),'--load-mode','mlock','--ids','1'],capture_output=True,timeout=120)
 if r.returncode==0:
  rr=receipt(r);assert rr['actual_locked_delta_bytes']>=tiny.stat().st_size
  assert list(map(int,r.stdout.split()))==[9038];locked_full=True
 else:assert r.returncode!=0 and not r.stdout
size=qwen.stat().st_size;context=128
kv=24*2*64*context*8;workspace=kv+16*1024*1024+(896*20+4864*6+151936*3+context*4)*8
head=256*1024*1024
qbase=['--model',qwen,'--sha256',qs,'--context',context,'--max-tokens',1,'--mode','q8zen4','--threads',1]
standard=list(map(int,cli('generate',*qbase,'--ids',9707).stdout.split()));assert standard==[271]
results={}
for mode,total in [('mmap',size+workspace+head),('read',2*size+1024*1024+workspace+head),('direct',2*size+1024*1024+workspace+head)]:
 r=cli('generate',*qbase,'--load-mode',mode,'--ram-limit',total,'--ids',9707);state=receipt(r)
 assert list(map(int,r.stdout.split()))==standard and state['admitted_total_bytes']==total and state['actual_ready_lease_bytes']==total-head
 assert state['immutable_kernel_seals']==(mode in ('read','direct')) and not state['fallback_occurred']
 if mode=='direct':
  assert state['direct_fd_flag_verified'] and state['direct_copy_alignment_bytes']==65536 and state['direct_copy_window_bytes']==1024*1024 and state['direct_copy_bytes']==size and state['effective_load_mode']=='direct-sealed-copy' and not state['direct_page_cache_bypass_measured']
 bad=cli('generate',*qbase,'--load-mode',mode,'--ram-limit',total-1,'--ids',9707,code=2);assert not bad.stdout and b'before-model-content-io' in bad.stderr
 results[mode]=state
# Independently check same paths and original EOF with actual O_DIRECT
# descriptor and aligned buffer. No physical disk/cache bypass assertion.
import fcntl,mmap
direct_eof={}
for artifact in (tiny,qwen):
 fd=os.open(artifact,os.O_RDONLY|os.O_DIRECT|os.O_NOFOLLOW)
 try:
  flags=fcntl.fcntl(fd,fcntl.F_GETFL);assert flags&os.O_DIRECT
  with mmap.mmap(-1,1024*1024) as buf:
   tail=artifact.stat().st_size%(1024*1024);off=artifact.stat().st_size-tail
   assert tail>0 and os.preadv(fd,[buf],off)==tail
   with artifact.open('rb') as f:
    f.seek(off);assert buf[:tail]==f.read()
   direct_eof[artifact.name]={'fd_flags':flags,'tail_bytes':tail}
 finally:os.close(fd)
# Standard ordinary Tiny output remains exact.
tiny_standard=cli('generate',*base,'--ids',1).stdout
tiny_direct=cli('generate',*base,'--load-mode','direct','--ids',1)
tdr=receipt(tiny_direct);assert tiny_direct.stdout==tiny_standard and tdr['direct_fd_flag_verified'] and tdr['immutable_kernel_seals'] and tdr['direct_copy_bytes']==tiny.stat().st_size
with tempfile.TemporaryDirectory(prefix='altra-direct-refuse-') as td:
 path=pathlib.Path(td)/'link.gguf';path.symlink_to(tiny)
 bad=base.copy();bad[1]=path;assert not cli('generate',*bad,'--load-mode','direct','--ids',1,code=2).stdout
 bad=base.copy();bad[3]='0'*64;assert not cli('generate',*bad,'--load-mode','direct','--ids',1,code=2).stdout
 # Wrong size/truncated and malformed metadata fail closed.
 path=pathlib.Path(td)/'bad.gguf'
 path.write_bytes(b'GGUF'+bytes(128))
 bad=base.copy();bad[1]=path
 assert not cli('generate',*bad,'--load-mode','direct','--ids',1,code=2).stdout

# Wrong full artifact identity fails before output, no fallback.
bad=qbase.copy();bad[3]='0'*64;assert not cli('generate',*bad,'--load-mode','read','--ids',9707,code=2).stdout
assert digest(tiny)==ts and digest(qwen)==qs
print(json.dumps({'status':'passed','binary_sha256':digest(b),'tiny_sha256':ts,'qwen_sha256':qs,'actual_small_file_mlock':lock,'full_tiny_mlock_qualified':locked_full,'observed_soft_limit_bytes':lim,'full_model_zero_limit_refused':True,'qwen_actual_mmap':results['mmap'],'qwen_actual_sealed_read':results['read'],'exact_qwen_output':standard,'one_byte_under_cap_precontent_refusals':3,'direct_io_qualified':True,'actual_qwen_direct':results['direct'],'actual_tiny_direct':tdr,'independent_aligned_eof':direct_eof,'direct_symlink_digest_malformed_refused':True,'physical_cache_bypass_measured':False,'model_files_unchanged':True}))
