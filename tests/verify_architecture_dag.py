#!/usr/bin/env python3
"""Actual typed architecture graph extension; independent Q8/F32 oracle and worker faults."""
import argparse,hashlib,json,math,os,signal,struct,subprocess,tempfile,time
from pathlib import Path
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np
from verify_gguf_defensive_admission import parse
MODEL='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
IDS=[1,9038,2501,29892];CAP=1024**3
# Frozen independent numerical tolerances, exact raw hash observed separately.
INTERMEDIATE_EPS=1e-6;LOGIT_EPS=2e-4
A=['e:lookup:ids','m:mean:e','n:rms:m','o:linear:n']
B=['e:lookup:ids','n:rms:e','m:mean:n','o:linear:m']
C=['e:lookup:ids','m:mean:e','n:rms:m','rn:rms:e','p:mean:rn','blend:mix:n:p','o:linear:blend']
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def verify(binary,model,result):
    assert sha(model)==MODEL;build=sha(binary)
    raw=model.read_bytes();_,ts,_,_,base,_=parse(raw)
    def packed(name):
        dims,code,off=ts[name];assert dims==(288,32000) and code==8
        data=np.frombuffer(raw,np.uint8,count=32000*9*34,offset=base+off).reshape(32000,9,34)
        scale=np.ascontiguousarray(data[:,:,:2]).view('<f2').reshape(32000,9).astype(np.float32);q=data[:,:,2:].view(np.int8)
        return scale,q
    es,eq=packed('token_embd.weight');oscale,oq=packed('output.weight');dims,code,off=ts['output_norm.weight'];assert dims==(288,) and code==0
    normweights=np.frombuffer(raw,dtype='<f4',count=288,offset=base+off)
    def reference(lines,ids):
        values={}
        for line in lines:
            name,op,*inputs=line.split(':')
            if op=='lookup':v=(eq[ids].astype(np.float32)*es[ids,:,None]).reshape(len(ids),288)
            elif op=='mean':
                x=values[inputs[0]];v=np.array([sum(float(x[j,i]) for j in range(len(ids)))/len(ids) for i in range(288)],np.float32)
            elif op=='rms':
                x=values[inputs[0]];shape=x.shape;y=[]
                for row in x.reshape(-1,288):
                    total=0.
                    for z in row:total+=float(z)*float(z)
                    scale=1./math.sqrt(total/288+float(np.float32(.00001)))
                    y.append([float(z)*scale*float(w) for z,w in zip(row,normweights)])
                v=np.array(y,np.float32).reshape(shape)
            elif op=='mix':v=((values[inputs[0]].astype(np.float64)+values[inputs[1]].astype(np.float64))*.5).astype(np.float32)
            elif op=='linear':
                x=values[inputs[0]].reshape(9,32);local=np.zeros((32000,9),np.float32)
                for i in range(32):local=np.add(local,np.multiply(oq[:,:,i].astype(np.float32),x[:,i],dtype=np.float32),dtype=np.float32)
                y=np.zeros(32000,np.float32)
                for k in range(9):y=np.add(y,np.multiply(oscale[:,k],local[:,k],dtype=np.float32),dtype=np.float32)
                v=y
            else:raise AssertionError(op)
            assert np.isfinite(v).all();values[name]=v
        return values
    env={k:v for k,v in os.environ.items() if not k.startswith('LD_')}
    def manifest(ns,ident,lines,b=build,modelsha=MODEL):return '\n'.join(['ALTRA_ARCH_GRAPH_V1:tiny-token-head','namespace='+ns,'id='+ident,'build_sha256='+b,'model_sha256='+modelsha,'input=raw-ids-1..8-v1',*['node='+x for x in lines],'output=o',''])
    def command(m,ids=IDS,ms=30000,cap=CAP,pin=None):return [str(binary),'extension-architecture-run',str(m),pin or sha(m),str(model),str(cap),str(ms),*map(str,ids)]
    def call(cmd):return subprocess.run(cmd,env=env,capture_output=True,timeout=120)
    def good(m,layout,ns,ident):
        a=call(command(m));case={'manifest_sha256':sha(m),'graph_lines':layout,'worker_exit':a.returncode,'worker_stderr':a.stderr.decode(errors='replace')[-1000:]};result['actual_cases'].append(case)
        assert a.returncode==0,(a.returncode,a.stderr);r=json.loads(a.stdout);case['actual_worker']=r;assert r['schema']==1 and r['fixed_worker'] and r['process_isolated'] and not r['fallback'] and not r['persistent_request_state']
        w=r['worker'];assert w['namespace']==ns and w['graph_id']==ident and w['model_sha256']==MODEL and w['build_sha256']==build and w['manifest_sha256']==sha(m) and w['input_sha256']==digest(struct.pack('<'+'Q'*len(IDS),*IDS)) and w['input_count']==len(IDS)
        assert not w['autoregressive'] and w['transformer_layers_executed']==0 and not w['trained_architecture_claimed'] and not w['fallback'] and w['workspace_reserved_bytes']==16*1024*1024
        ref=reference(layout,IDS);assert len(w['nodes'])==len(ref);errors=[]
        for row,(name,v) in zip(w['nodes'],ref.items()):
            assert row['name']==name and row['count']==v.size
            bytes_actual=bytes.fromhex(row['f32le_hex']);assert digest(bytes_actual)==row['sha256']
            x=np.frombuffer(bytes_actual,dtype='<f4').reshape(v.shape);assert np.isfinite(x).all()
            err=float(np.max(np.abs(x.astype(np.float64)-v.astype(np.float64))));exact=bytes_actual==v.astype('<f4',copy=False).tobytes()
            tol=LOGIT_EPS if row['op']=='linear' else INTERMEDIATE_EPS
            errors.append({'name':name,'shape':list(v.shape),'count':v.size,'raw_exact':exact,'max_absolute_error':err,'declared_tolerance':tol,'passed':err<=tol})
        case['independent_numerical_rows']=errors;assert all(x['passed'] for x in errors),errors
        assert w['logits_argmax']==int(np.argmax(ref['o']))
        direct=call([str(binary),'extension-architecture-worker',str(m),sha(m),str(model),str(CAP),*map(str,IDS)]);assert direct.returncode==0 and digest(direct.stdout)==r['worker_stdout_sha256'] and json.loads(direct.stdout)==w,(direct.returncode,direct.stderr)
        case['direct_fixed_worker_exact']=True;return r
    def bad(args,reason=None):
        a=call(args);assert a.returncode==2 and not a.stdout,(a.returncode,a.stdout[:500],a.stderr)
        if reason:assert reason in a.stderr,a.stderr
        result['refusals']+=1
    with tempfile.TemporaryDirectory(prefix='altra-architecture-graph-') as d:
        root=Path(d);root.chmod(0o700);paths=[];records=[]
        for ns,id,layout in [('local','pool_norm',A),('local','norm_pool',B),('research','branch_mixed',C)]:
            p=root/(id+'.manifest');p.write_text(manifest(ns,id,layout));p.chmod(0o600);paths.append(p);records.append(good(p,layout,ns,id))
        logits=[r['worker']['nodes'][-1]['sha256'] for r in records];assert len(set(logits))==3;result['three_distinct_actual_graph_output_digests']=logits
        m=paths[0];exactcap=records[0]['worker']['joint_admitted_bytes'];assert exactcap==model.stat().st_size+16*1024*1024+256*1024*1024
        cap=call(command(m,cap=exactcap));assert cap.returncode==0 and json.loads(cap.stdout)==records[0]
        bad(command(m,cap=exactcap-1),b'model-or-cap');bad(command(m,pin='0'*64),b'manifest');bad(command(m,ids=[32000]),b'input');bad(command(m,ids=IDS*3),b'input');bad(command(m,ms=120001),b'deadline')
        cases=[manifest('local','wrongbuild',A,b='0'*64),manifest('local','wrongmodel',A,modelsha='0'*64),manifest('local','badop',['e:lookup:ids','m:mean:e','n:exec:m','o:linear:n']),manifest('local','badforward',['e:lookup:ids','m:mean:n','n:rms:m','o:linear:n']),manifest('local','dead',['e:lookup:ids','m:mean:e','n:rms:m','o:linear:m']),manifest('local','badshape',['e:lookup:ids','m:mean:e','n:mean:m','o:linear:n']),manifest('local','badmix',['e:lookup:ids','m:mean:e','n:mix:m:m','o:linear:n']),manifest('local','dupe',['e:lookup:ids','m:mean:e','m:rms:m','o:linear:m']),manifest('local','extra',A)+'command=/bin/sh\n',manifest('local','badrole',A).replace('lookup:ids','lookup:token_embd.other')]
        for i,s in enumerate(cases):
            p=root/f'bad{i}';p.write_text(s);p.chmod(0o600);bad(command(p),b'build-or-model-path' if i==0 else b'manifest');p.unlink()
        link=root/'symlink';link.symlink_to(m);bad(command(link),b'manifest');link.unlink()
        before={p.name:sha(p) for p in root.iterdir()}
        def child(parent):
            for proc in Path('/proc').glob('[0-9]*'):
                try:
                    if f'PPid:\t{parent.pid}' not in (proc/'status').read_text().splitlines():continue
                    if b'extension-architecture-worker' in (proc/'cmdline').read_bytes().split(b'\0') and (proc/'exe').resolve()==binary:return int(proc.name)
                except (FileNotFoundError,ProcessLookupError,PermissionError):continue
            return None
        def fault(mode):
            start=time.monotonic();pid=None
            with subprocess.Popen(command(paths[-1],ms=10 if mode=='timeout' else 30000),env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
                try:
                    while p.poll() is None and time.monotonic()-start<10:
                        pid=child(p)
                        if pid is not None:break
                        time.sleep(.0002)
                    assert pid is not None,('actual child not observed',mode,p.poll())
                    if mode=='kill':os.kill(pid,signal.SIGKILL)
                    out,err=p.communicate(timeout=15);assert p.returncode==2 and not out and (b'timeout' if mode=='timeout' else b'worker-exit-or-truncation') in err,(mode,p.returncode,out[:300],err)
                    for _ in range(200):
                        if not Path(f'/proc/{pid}').exists():break
                        time.sleep(.005)
                    assert not Path(f'/proc/{pid}').exists(),('child not reaped',pid)
                    result[mode]={'observed_real_fixed_worker':True,'parent_refused_alive':True,'child_reaped':True,'no_output':True,'elapsed_seconds':time.monotonic()-start}
                finally:
                    if p.poll() is None:p.kill();p.communicate()
                    if pid and Path(f'/proc/{pid}/cmdline').exists():
                        try:
                            if b'extension-architecture-worker' in Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0') and Path(f'/proc/{pid}/exe').resolve()==binary:os.kill(pid,signal.SIGKILL)
                        except (FileNotFoundError,ProcessLookupError):pass
        fault('kill');fault('timeout');recovery=good(paths[-1],C,'research','branch_mixed');assert recovery==records[-1]
        assert before=={p.name:sha(p) for p in root.iterdir()} and sha(model)==MODEL and sha(binary)==build
        result.update(exact_memory_cap_replay=True,one_byte_under_refused=True,recovery_exact=True,source_artifacts_and_manifest_dir_unchanged=True,actual_compiled_graph_topologies=3,actual_independent_stage_comparisons=sum(len(x['independent_numerical_rows']) for x in result['actual_cases']))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','model','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();b=a.binary.resolve(strict=True);m=a.model.resolve(strict=True);r={'schema':1,'binary_sha256':sha(b),'model_sha256':sha(m),'declared_intermediate_abs_tolerance':INTERMEDIATE_EPS,'declared_logit_abs_tolerance':LOGIT_EPS,'actual_cases':[],'refusals':0,'failures':[],'trained_architecture_claimed':False,'autoregressive_model_claimed':False,'os_sandbox_claimed':False}
    try:verify(b,m,r);r['qualified']=True
    except Exception as e:r['failures'].append(repr(e));r['qualified']=False
    finally:a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
    raise SystemExit(0 if r['qualified'] else 2)
