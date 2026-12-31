import argparse,hashlib,json,pathlib,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('model',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.model.resolve();sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==sha
def cmd(*args,code=0):
 r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=90)
 assert r.returncode==code,(args[:5],r.returncode,r.stdout,r.stderr[-1200:]);return r
base=['--model',m,'--sha256',sha,'--context',128,'--max-tokens',8,'--mode','scalar','--threads',1]
ids=['--ids',1,9038,2501];standard=cmd('generate',*base,*ids).stdout
assert list(map(int,standard.split()))==[263,931,29892,727,471,263,2217,7826]
workspace=6*128*288*8+16*1024*1024;head=256*1024*1024;size=m.stat().st_size
for mode,total in [('mmap',size+workspace+head),('read',2*size+1024*1024+workspace+head)]:
 r=cmd('generate',*base,'--load-mode',mode,'--ram-limit',total,'--fit','true','--vram-limit',0,'--expert-cache',0,'--expert-cpu-share',0,'--prefetch',0,'--placement','auto','--overlap','false','--fallback','refuse',*ids)
 assert list(map(int,r.stdout.split()))==list(map(int,standard.split()))
 state=json.loads(next(x.split(b'ALTRA manual-memory-state ',1)[1] for x in r.stderr.splitlines() if b'ALTRA manual-memory-state ' in x))
 assert state['effective_load_mode']==('sealed-read-copy' if mode=='read' else 'mmap') and state['actual_ready_lease_bytes']==total-head and state['admitted_total_bytes']==total and not state['fallback_occurred'] and not state['rss_measured']
 r=cmd('generate',*base,'--load-mode',mode,'--ram-limit',total-1,*ids,code=2)
 assert not r.stdout and b'before-model-content-io' in r.stderr
for options in [['--load-mode','mlock'],['--load-mode','invalid'],['--fit','false'],['--expert-cache','1'],['--expert-cpu-share','1'],['--prefetch','1'],['--overlap','true'],['--fallback','bad'],['--ram-limit','1'],['--ram-limit','1','--ram-limit','2']]:
 r=cmd('generate',*base,*options,*ids,code=2);assert not r.stdout and b'no fallback' in r.stderr
with tempfile.TemporaryDirectory() as td:
 root=pathlib.Path(td);profile=root/'profile.altra-profile';reg=root/'registry'
 profile.write_text('ALTRA_PROFILE_V1\nmode=scalar\nthreads=1\ncontext=128\nmax-tokens=8\n');profile.chmod(0o600)
 cmd('profiles-init',reg);rev=json.loads(cmd('profiles-import',reg,'test',profile).stdout)['revision_sha256']
 rev=json.loads(cmd('profiles-bind',reg,'test',rev,m,sha,'batch').stdout)['revision_sha256']
 r=cmd('generate','--named-profile',reg,'test',rev,'--model',m,'--ram-limit',size+workspace+head,'--load-mode','mmap',*ids)
 assert list(map(int,r.stdout.split()))==list(map(int,standard.split()))
assert digest(m)==sha
print(json.dumps({'status':'passed','binary_sha256':digest(b),'exact_model_sha256':sha,'actual_mmap':True,'actual_sealed_read':True,'actual_named_profile':True,'parity':True,'pre_content_io_low_budget_refused':2,'invalid_unsupported_controls_refused':10,'actual_mmap_reservation_bytes':size+workspace+head,'actual_read_reservation_bytes':2*size+1024*1024+workspace+head,'physical_gpu_mlock_direct_qualified':False,'rss_measured':False}))
