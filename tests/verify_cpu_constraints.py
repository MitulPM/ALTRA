#!/usr/bin/env python3
import argparse,hashlib,json,os,pathlib,subprocess,time
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('model',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.model.resolve();sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==sha
def cli(*args,code=0):
 r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120);assert r.returncode==code,(args[:6],r.returncode,r.stderr[-1500:]);return r
def receipt(r):
 return json.loads(next(x.split(b'ALTRA cpu-constraints ',1)[1] for x in r.stderr.splitlines() if b'ALTRA cpu-constraints ' in x))
parent=os.sched_getaffinity(0);assert len(parent)>=2,'narrowing witness requires multiple inherited CPUs'
cpu=min(parent);opts=['--model',m,'--sha256',sha,'--context',128,'--max-tokens',2,'--threads',1,'--mode','scalar']
controls=['--backend','cpu','--device','cpu','--threads-batch',1,'--cpu-affinity',cpu,'--numa','inherit','--cpu-only','true','--gpu-layers',0,'--split-mode','none','--tensor-split','none','--main-gpu','none','--tensor-override','none']
ids=['--ids',*([1,9038,2501]*35)]
plain=cli('generate',*opts,*ids).stdout
child=subprocess.Popen([str(b),'generate',*map(str,opts+controls+ids)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
observed=False
try:
 end=time.monotonic()+30
 while child.poll() is None and time.monotonic()<end:
  try:
   for t in pathlib.Path(f'/proc/{child.pid}/task').iterdir():
    try:
     if os.sched_getaffinity(int(t.name))=={cpu}:observed=True
    except ProcessLookupError:pass
  except FileNotFoundError:pass
  if observed:break
  time.sleep(.001)
 out,err=child.communicate(timeout=120);assert child.returncode==0,(out,err)
 assert observed,'independent kernel task affinity readback not observed'
 assert list(map(int,out.split()))==list(map(int,plain.split()))
 r=receipt(type('R',(),{'stderr':err})());assert r['affinity_changed'] and r['effective_calling_thread_cpus']==[cpu] and set(r['inherited_cpus'])==parent
finally:
 if child.poll() is None:child.kill();child.communicate()
assert os.sched_getaffinity(0)==parent
# Compose actual CPU selection with native RAM accounting (not just aliases).
total=m.stat().st_size+6*128*288*8+16*1024*1024+256*1024*1024
bounded=cli('generate',*opts,*controls,'--load-mode','mmap','--ram-limit',total,'--ids',1)
mem=json.loads(next(x.split(b'ALTRA manual-memory-state ',1)[1] for x in bounded.stderr.splitlines() if b'ALTRA manual-memory-state ' in x));assert mem['admitted_total_bytes']==total
assert list(map(int,bounded.stdout.split()))==list(map(int,cli('generate',*opts,'--ids',1).stdout.split()))
low=cli('generate',*opts,*controls,'--load-mode','mmap','--ram-limit',total-1,'--ids',1,code=2)
assert not low.stdout and b'before-model-content-io' in low.stderr
outside=next(x for x in range(4096) if x not in parent)
for bad in [['--cpu-affinity',outside],['--backend','gpu'],['--device','gpu'],['--threads-batch',2],['--numa','spread'],['--cpu-only','false'],['--gpu-layers',1],['--split-mode','layer'],['--tensor-split','1,2'],['--main-gpu',0],['--tensor-override','x']]:
 r=cli('generate',*opts,*bad,'--ids',1,code=2);assert not r.stdout
assert os.sched_getaffinity(0)==parent and digest(m)==sha
doc=json.loads(cli('feature-flags').stdout)
expected={'--backend','--device','--threads-batch','--cpu-affinity','--numa','--cpu-only','--gpu-layers','--split-mode','--tensor-split','--main-gpu','--tensor-override'}
rows={r['flag']:r for r in doc['flags'] if r['command']=='generate'};assert expected<=rows.keys()
assert all(rows[k]['active'] is None and rows[k]['value_type']!='route-specific' for k in expected)
print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':sha,'independent_kernel_thread_affinity_observed':True,'inherited_cpu_count':len(parent),'selected_cpu':cpu,'exact_output_parity':True,'actual_composed_ram_admission':total,'one_byte_under_cap_refused':True,'physical_or_incompatible_controls_refused':11,'parent_affinity_unchanged':True,'gpu_numa_tuning_claimed':False}))
