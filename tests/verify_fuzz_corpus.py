#!/usr/bin/env python3
"""Independent bounded model-free process corpus for native ALTRA CLI.

Every invocation must exit normally with exact success/refusal, never timeout,
crash, or malformed output. No randomness beyond the retained fixed seeds.
"""
import argparse, hashlib, json, random, struct, subprocess, tempfile, time
from pathlib import Path

SEEDS = (1, 17, 65537, 20261231)

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def fixture(endian, version):
    def st(s):
        raw=s.encode('utf-8');return struct.pack(endian+'Q',len(raw))+raw
    result=b'GGUF'+struct.pack(endian+'IQQ',version,1,2)
    result+=st('general.architecture')+struct.pack(endian+'I',8)+st('llama')
    result+=st('test.unknown')+struct.pack(endian+'I',7)+b'\x01'
    result+=st('weight')+struct.pack(endian+'IQQIQ',2,32,2,8,0)
    data_offset=(len(result)+31)//32*32
    return result+b'\0'*(data_offset-len(result))+b'\0'*68,data_offset

def main():
    p=argparse.ArgumentParser();p.add_argument('binary',type=Path);a=p.parse_args();binary=a.binary.resolve()
    began=time.monotonic();counts={'exact_success':0,'exact_refusal':0,'mutation_success':0,'mutation_refusal':0,'profile_success':0,'profile_refusal':0}
    corpus_hash=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='altra-fuzz-corpus-') as temp:
        d=Path(temp);model=d/'test.gguf';profile=d/'test.altra-profile'
        def invoke(*args):
            r=subprocess.run([binary,*args],capture_output=True,timeout=10,cwd=d)
            assert r.returncode in (0,2),(args,r.returncode,r.stderr[-1024:])
            return r
        def model_case(name,data,expected=None):
            corpus_hash.update(name.encode()+b'\0'+hashlib.sha256(data).digest());model.write_bytes(data)
            r=invoke('inspect-gguf',str(model),'--hash');obj=json.loads(r.stdout)
            assert sha(model)==hashlib.sha256(data).hexdigest(),name
            if expected is not None:assert r.returncode==expected,(name,r.returncode,obj)
            if r.returncode==0:
                assert obj['status']=='structurally-verified' and obj['generation_admitted'] is False and obj['actual_availability']['runtime_verified'] is False
                assert obj['file_bytes']==len(data) and obj['actual_availability']['file_sha256']==sha(model)
                assert len(obj['tensors'])==obj['tensor_count'] and len(obj['metadata'])==obj['metadata_count']
                assert obj['data_offset']<=len(data) and obj['alignment']>0 and obj['data_offset']%obj['alignment']==0
                spans=[]
                for t in obj['tensors']:
                    assert 1<=len(t['dims'])<=4 and all(x>0 for x in t['dims'])
                    assert obj['data_offset']<=t['offset']<=len(data) and 0<t['bytes']<=len(data)-t['offset']
                    assert t['offset']%obj['alignment']==0
                    spans.append((t['offset'],t['offset']+t['bytes']))
                spans.sort();assert all(a[1]<=b[0] for a,b in zip(spans,spans[1:]))
                counts['exact_success' if expected is not None else 'mutation_success']+=1
            else:
                assert obj['status']=='refused' and isinstance(obj['error'],str) and obj['error']
                counts['exact_refusal' if expected is not None else 'mutation_refusal']+=1
        for endian,version in (('<',2),('<',3),('>',3)):
            original,at=fixture(endian,version);prefix=f'{endian}{version}'
            model_case(prefix+'-exact',original,0)
            for n in (0,1,4,8,23,at-1,len(original)-1):model_case(prefix+f'-trunc{n}',original[:n],2)
            model_case(prefix+'-badmagic',b'BAD!'+original[4:],2)
            model_case(prefix+'-badversion',original[:4]+struct.pack(endian+'I',4)+original[8:],2)
            model_case(prefix+'-exabyte-count',original[:8]+struct.pack(endian+'Q',2**64-1)+original[16:],2)
            for seed in SEEDS:
                rng=random.Random(seed)
                for n in range(8):
                    # Payload mutations remain structurally valid but acquire
                    # their own exact file identities (no execution claim).
                    value=bytearray(original);value[at+rng.randrange(68)]^=1<<rng.randrange(8)
                    model_case(f'{prefix}-{seed}-{n}-payload',bytes(value),0)
                    value=bytearray(original);i=rng.randrange(len(value));value[i]^=1<<rng.randrange(8)
                    model_case(f'{prefix}-{seed}-{n}-mixed',bytes(value))
        good=b'ALTRA_PROFILE_V1\nmode=scalar\nthreads=1\n'
        for seed in SEEDS:
            rng=random.Random(seed)
            for i in range(8):
                count=1+rng.randrange(255)
                for data,expected in ((good+b'# '+bytes([32+rng.randrange(95)])*count+b'\n',0),(good+b'threads=2\n',2),(good+b'mode=../../bad\n',2),(good+b'\xff'*count,2)):
                    corpus_hash.update(b'profile\0'+hashlib.sha256(data).digest());profile.write_bytes(data)
                    r=invoke('config-show',str(profile));assert r.returncode==expected,(r.returncode,r.stdout,r.stderr)
                    assert sha(profile)==hashlib.sha256(data).hexdigest()
                    if expected==0:assert r.stdout==good;counts['profile_success']+=1
                    else:assert not r.stdout;counts['profile_refusal']+=1
    print(json.dumps({'status':'passed','binary_sha256':sha(binary),'corpus_sha256':corpus_hash.hexdigest(),'fixed_seeds':SEEDS,'cases':counts,'total_invocations':sum(counts.values()),'elapsed_ms':round((time.monotonic()-began)*1000),'model_free':True,'sanitizer_claim':False,'process_crash_timeout_or_unexpected_exit':0}))

if __name__=='__main__':main()
