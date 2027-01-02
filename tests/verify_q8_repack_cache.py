#!/usr/bin/env python3
"""Actual Q8 repacked CPU row execution, exact independent F32 oracle."""
import argparse,hashlib,json,os,shutil,struct,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def hs(b):return hashlib.sha256(b).hexdigest()
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def bits(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def oracle(raw,width,activation):
    rows=len(raw)//(width//32*34);out=[];stride=width//32*34
    for r in range(rows):
        total=0.0
        for b in range(width//32):
            off=r*stride+b*34;scale=struct.unpack_from('<e',raw,off)[0];q=struct.unpack_from('<32b',raw,off+2)
            local=0.0
            for i,v in enumerate(q):local=f32(local+f32(v*activation[b*32+i]))
            total=f32(total+f32(scale*local))
        out.append(bits(total))
    return out

def verify(binary,model):
    assert digest(model)==SHA
    with model.open('rb') as f:md,ts,_,_,base,_=parse(f.read(727136))
    assert base==727136 and len(ts)==57
    def run(*args,ok=True,exe=binary,prefix=()):
        r=subprocess.run([*map(str,prefix),str(exe),*map(str,args)],capture_output=True,timeout=90)
        if ok:assert r.returncode==0,(args,r.returncode,r.stderr[-800:]);return json.loads(r.stdout)
        assert r.returncode==2 and not r.stdout,(args,r.returncode,r.stdout[:100],r.stderr[-800:])
    rows=[];refusals=0
    with tempfile.TemporaryDirectory(prefix='altra-q8-soa-') as tmp:
        d=Path(tmp);cache=d/'cache';run('q8-repack-init',cache);assert cache.stat().st_mode&0o777==0o700
        assert (cache/'ALTRA-Q8-CACHE').read_bytes()==b'ALTRA-Q8-SOA-CACHE-1\n'
        cases=[('blk.0.attn_q.weight',3,32),('blk.0.ffn_down.weight',4,17),('token_embd.weight',100,512),('blk.0.ffn_down.weight',285,3)]
        for tensor,first,nrows in cases:
            dims,code,off=ts[tensor];width,total_rows=dims;assert code==8 and first+nrows<=total_rows
            stride=width//32*34
            with model.open('rb') as f:f.seek(base+off+first*stride);raw=f.read(nrows*stride)
            expected_payload=b''.join(raw[i:i+2] for i in range(0,len(raw),34))+b''.join(raw[i+2:i+34] for i in range(0,len(raw),34))
            args=(cache,model,SHA,tensor,first,nrows)
            x=d/f'{tensor}.f32';v=[f32(((i%17)-8)/8) for i in range(width)];x.write_bytes(struct.pack('<'+'f'*width,*v))
            run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1
            created=run('q8-repack-create',*args);key=created['key'];key_sha=created['key_sha256'];file=cache/(key_sha+'.q8soa');wire=file.read_bytes()
            magic,key_raw,ph,payload=wire.split(b'\n',3)
            assert magic==b'ALTRA-Q8-SOA-1' and hs(key_raw)==key_sha and json.loads(key_raw)==key
            assert key['model_sha256']==SHA and key['tensor']==tensor and key['tensor_offset']==base+off and key['tensor_bytes']==stride*total_rows and key['tensor_rows']==total_rows and key['first_row']==first and key['rows']==nrows and key['columns']==width and key['type_code']==8
            assert key['source_rows_sha256']==hs(raw) and key['binary_sha256']==digest(binary) and key['toolchain']=='BLOOD-0.0.28' and key['backend']=='cpu' and len(key['observed_isa_sha256'])==64 and len(key['hardware_sha256'])==64
            assert payload==expected_payload and ph.decode()==hs(payload)==created['payload_sha256'] and hs(wire)==created['cache_file_sha256'] and len(payload)==len(raw)
            assert file.stat().st_mode&0o777==0o600 and file.stat().st_nlink==1
            run('q8-repack-create',*args,ok=False);refusals+=1;assert file.read_bytes()==wire
            vals=[]
            for j in range(2):
                v=[f32(((i%17)-8)/8) if j==0 else f32((((i*17)%31)-15)/13) for i in range(width)]
                x.write_bytes(struct.pack('<'+'f'*width,*v));actual=run('q8-repack-run',*args,x,digest(x))
                expected=oracle(raw,width,v)
                assert actual['actual_cached_matvec'] and actual['ordinary_matvec_bit_exact'] and actual['source_packed_bytes_verified'] and not actual['fallback'] and not actual['whole_model_qualified']
                assert actual['output_bits']==expected,(tensor,j,actual['output_bits'][:8],expected[:8])
                assert [bits(z) for z in actual['values']]==expected and actual['output_bits_sha256']==hs(struct.pack('<'+'I'*len(expected),*expected))
                vals.append(actual['output_bits_sha256'])
            assert vals[0]!=vals[1] and file.read_bytes()==wire
            # Actual payload tampering, even if attacker recomputes checksum,
            # and key-header substitution must never execute or fall back.
            changed=bytes([payload[0]^1])+payload[1:]
            file.write_bytes(b'\n'.join([magic,key_raw,ph])+b'\n'+changed);run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1
            file.write_bytes(b'\n'.join([magic,key_raw,hs(changed).encode()])+b'\n'+changed);run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1
            different=dict(key);different['binary_sha256']='0'*64;file.write_bytes(b'\n'.join([magic,json.dumps(different,separators=(',',':')).encode(),ph])+b'\n'+payload);run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1
            file.write_bytes(wire);file.chmod(0o644);run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1;file.chmod(0o600)
            link=d/'extra-hard-link';os.link(file,link);run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1;link.unlink()
            content=file.read_bytes();file.unlink();target=d/'target';target.write_bytes(content);target.chmod(0o600);file.symlink_to(target);run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1;file.unlink();file.write_bytes(content);file.chmod(0o600);target.unlink()
            run('q8-repack-run',*args,x,'0'*64,ok=False);refusals+=1
            original_input=x.read_bytes();x.write_bytes(original_input[:-4]);run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1
            x.write_bytes(struct.pack('<I',0x7fc00000)+original_input[4:]);run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1;x.write_bytes(original_input)
            run('q8-repack-evict',cache,key_sha,'0'*64,ok=False);refusals+=1;assert file.read_bytes()==wire
            evicted=run('q8-repack-evict',cache,key_sha,hs(wire));assert evicted['evicted_exact_entry'] and not file.exists()
            run('q8-repack-run',*args,x,digest(x),ok=False);refusals+=1
            recreated=run('q8-repack-create',*args);assert recreated['key_sha256']==key_sha and file.read_bytes()==wire
            rows.append(dict(tensor=tensor,first_row=first,rows=nrows,columns=width,payload_bytes=len(payload),key_sha256=key_sha,cache_file_sha256=hs(wire),independent_output_bits_sha256=vals))
        # Incompatible exact binary and observed CPU-affinity keys must miss;
        # use disposable executable bytes, never alter original binary/model.
        tensor,first,nrows=cases[0];width=ts[tensor][0][0];x=d/f'{tensor}.f32';args=(cache,model,SHA,tensor,first,nrows)
        other=d/'other-binary';shutil.copyfile(binary,other)
        with other.open('ab') as f:f.write(b'\0')
        other.chmod(0o700);assert digest(other)!=digest(binary)
        run('q8-repack-run',*args,x,digest(x),ok=False,exe=other);refusals+=1
        affinity_test=False
        if hasattr(os,'sched_getaffinity') and len(os.sched_getaffinity(0))>1 and shutil.which('taskset'):
            run('q8-repack-run',*args,x,digest(x),ok=False,prefix=('taskset','-c',min(os.sched_getaffinity(0))));affinity_test=True;refusals+=1
        for bad in [(cache,model,'0'*64,tensor,0,1),(cache,model,SHA,'output_norm.weight',0,1),(cache,model,SHA,tensor,288,1),(cache,model,SHA,tensor,0,513),(cache,model,SHA,'missing.weight',0,1)]:run('q8-repack-create',*bad,ok=False);refusals+=1
        # Exact capacity bound, no automatic eviction or hidden replacement.
        for i in range(15-len(cases)):run('q8-repack-create',cache,model,SHA,tensor,i,1)
        assert len(list(cache.glob('*.q8soa')))==15
        contenders=[subprocess.Popen([str(binary),'q8-repack-create',str(cache),str(model),SHA,tensor,str(i),'1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for i in (12,13)]
        outcomes=[p.communicate(timeout=90) for p in contenders]
        assert sorted(p.returncode for p in contenders)==[0,2] and sum(bool(o[0]) for o in outcomes)==1
        assert len(list(cache.glob('*.q8soa')))==16
        run('q8-repack-create',cache,model,SHA,tensor,14,1,ok=False);refusals+=2
        assert len(list(cache.glob('*.q8soa')))==16
    assert digest(model)==SHA
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=SHA,actual_cases=rows,actual_rows=sum(x['rows'] for x in rows),independent_dot_values=sum(x['rows'] for x in rows)*2,refusals=refusals,affinity_incompatible_refusal=affinity_test,binary_incompatible_refusal=True,exact_source_bytes=True,lossless_soa=True,explicit_eviction_recreate=True,capacity_16_refused=True,concurrent_capacity_bound=True,model_unchanged=True,whole_model_qualified=False,performance_claimed=False)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--binary',type=Path,required=True);p.add_argument('--tiny',type=Path,required=True);a=p.parse_args();print(json.dumps(verify(a.binary.resolve(),a.tiny.resolve()),sort_keys=True))
