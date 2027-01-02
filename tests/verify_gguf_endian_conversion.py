#!/usr/bin/env python3
"""Independent GGUF endian oracle: raw header fields and pinned GGML block ABI.

Derived BE copies are test artifacts, never represented as publisher-issued BE
weights. Patterned synthetic blocks establish wire conversion, not inference.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import struct
import subprocess
import tempfile

TINY_SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
# Independent table from pinned ggml-org/llama.cpp b13368 quants.py,
# constants.py and ggml-common.h. Each record is (logical block, bytes,
# multibyte fields). Remaining packed byte arrays are left untouched.
WIRE={
    0:(1,4,((0,4),)),1:(1,2,((0,2),)),2:(32,18,((0,2),)),3:(32,20,((0,2),(2,2))),
    6:(32,22,((0,2),(2,4))),7:(32,24,((0,2),(2,2),(4,4))),8:(32,34,((0,2),)),
    10:(256,84,((80,2),(82,2))),11:(256,110,((108,2),)),12:(256,144,((0,2),(2,2))),
    13:(256,176,((0,2),(2,2))),14:(256,210,((208,2),)),20:(32,18,((0,2),)),
    23:(256,136,((0,2),(2,2))),24:(1,1,()),25:(1,2,((0,2),)),26:(1,4,((0,4),)),
    27:(1,8,((0,8),)),28:(1,8,((0,8),)),30:(1,2,((0,2),)),34:(256,54,((52,2),)),
    35:(256,66,((64,2),)),39:(32,17,()),40:(64,36,()),41:(128,18,((0,2),)),
    42:(64,18,((0,2),)),43:(1,1,()),143:(128,28,((26,2),)),
}
WIDTH={0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
FMT={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'B',10:'Q',11:'q',12:'d'}
def digest(b):return hashlib.sha256(b).hexdigest()
def wire(c,v):
    if c==8:
        b=v.encode() if isinstance(v,str) else v;return struct.pack('<Q',len(b))+b
    if c==9:
        inner,values=v;return struct.pack('<IQ',inner,len(values))+b''.join(wire(inner,x) for x in values)
    return struct.pack('<'+FMT[c],v)
def record(k,c,v):return wire(8,k)+struct.pack('<I',c)+wire(c,v)

def le_to_be(source):
    """Independent parser swaps every typed header field, preserves raw bits."""
    out=bytearray(source);pos=4;align=32
    def num(size):
        nonlocal pos
        value=int.from_bytes(source[pos:pos+size],'little');out[pos:pos+size]=source[pos:pos+size][::-1];pos+=size;return value
    def value(c):
        nonlocal pos
        if c in WIDTH:return num(WIDTH[c])
        if c==8:
            n=num(8);b=source[pos:pos+n];pos+=n;return b
        if c==9:
            k=num(4);n=num(8)
            for _ in range(n):value(k)
            return None
        raise ValueError(c)
    assert source[:4]==b'GGUF' and num(4)==3
    nt,nm=num(8),num(8)
    for _ in range(nm):
        key=value(8);c=num(4);v=value(c)
        if key==b'general.alignment':align=v
    tensors=[]
    for _ in range(nt):
        name=value(8);rank=num(4);dims=[num(8) for _ in range(rank)];c=num(4);rel=num(8);tensors.append((name,dims,c,rel))
    at=(pos+align-1)//align*align
    for _,dims,c,rel in tensors:
        block,stride,fields=WIRE[c];n=math.prod(dims)//block
        for i in range(n):
            start=at+rel+i*stride
            for offs,width in fields:
                a=start+offs;out[a:a+width]=source[a:a+width][::-1]
    return bytes(out),tensors,nm

def mixed_fixture():
    # Unknown metadata value records cover all types incl nested arrays,
    # Unicode, exact signed limits, raw NaN bits, and -0 bits.
    entries=[('general.alignment',4,64),('vendor.u8',0,254),('vendor.i8',1,-127),('vendor.u16',2,65532),('vendor.i16',3,-32767),('vendor.u32',4,2**32-3),('vendor.i32',5,-2**31),('vendor.f32',6,-0.0),('vendor.bool',7,1),('vendor.text',8,'中文 𐀀'),('vendor.u64',10,2**64-1),('vendor.i64',11,-2**63),('vendor.f64',12,float('nan')),('vendor.nested',9,(9,[(8,['α','🧪']), (9,[(11,[-2**63,11]),(7,[True,False])])]))]
    # Arrays of every scalar and string type exercise their typed swaps.
    for c,v in [(0,253),(1,-7),(2,530),(3,-301),(4,123456789),(5,-123456789),(6,1.25),(7,0),(8,'µ'),(10,2**60),(11,-2**61),(12,3.5)]:entries.append((f'vendor.array_{c}',9,(c,[v,v])))
    rng=random.Random(42);payload=bytearray();descs=[]
    for code,(block,stride,_) in sorted(WIRE.items()):
        payload.extend(bytes([0xEA])*(-len(payload)%64));pos=len(payload)
        data=rng.randbytes(stride*3);payload.extend(data);descs.append((f'fixture.{code}',block*3,code,pos))
    payload.extend(b'opaque trailing bytes')
    # Reverse descriptor order so physical spans are independent of table order.
    table=b''.join(wire(8,name)+struct.pack('<IQIQ',1,dims,code,pos) for name,dims,code,pos in reversed(descs))
    header=b'GGUF'+struct.pack('<IQQ',3,len(descs),len(entries))+b''.join(record(*e) for e in entries)+table
    return header+b'\0'*(-len(header)%64)+payload

def unsupported_be(code=9):
    h=b'GGUF'+struct.pack('>IQQ',3,1,0)+struct.pack('>Q',1)+b'x'+struct.pack('>IQIQ',1,32,code,0)
    return h+b'\0'*(-len(h)%32)+bytes(36)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--altra',type=Path,required=True);ap.add_argument('--tiny',type=Path,required=True);a=ap.parse_args()
    binary=a.altra.resolve(strict=True);tiny=a.tiny.resolve(strict=True);raw=tiny.read_bytes();assert digest(raw)==TINY_SHA
    def invoke(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=180)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stdout[-500:],r.stderr[-500:]);return r
    def convert(src,dst,sha=None,limit=None,ok=True):
        r=invoke('convert-gguf-endian',src,dst,sha or digest(src.read_bytes()),limit if limit is not None else src.stat().st_size,ok=ok)
        if not ok:assert r.returncode==2 and not r.stdout,(r.returncode,r.stderr,r.stdout)
        return json.loads(r.stdout) if ok else r
    def upgrade(src,dst,sha=None,limit=None,ok=True):
        r=invoke('upgrade-gguf-v2',src,dst,sha or digest(src.read_bytes()),limit if limit is not None else src.stat().st_size,ok=ok)
        if not ok:assert r.returncode==2 and not r.stdout,(r.returncode,r.stderr,r.stdout)
        return json.loads(r.stdout) if ok else r
    def generate(path):return json.loads(invoke('generate','--model',path,'--sha256',digest(path.read_bytes()),'--context','16','--max-tokens','2','--output','json','--ids','1','2').stdout)
    with tempfile.TemporaryDirectory(prefix='altra-endian-convert-') as folder:
        d=Path(folder);be,tensors,nm=le_to_be(raw);assert {x[2] for x in tensors}=={0,8}
        src=d/'tiny-derived-be.gguf';src.write_bytes(be);expected=d/'tiny-normalized-le.gguf'
        parsed=json.loads(invoke('inspect-gguf',src).stdout);assert parsed['big_endian'] and parsed['tensor_count']==len(tensors) and not parsed['generation_admitted']
        assert not invoke('generate','--model',src,'--max-tokens','1','--ids','1',ok=False).stdout
        receipt=convert(src,expected);assert receipt['readback_verified'] and receipt['source_unchanged'] and not receipt['generation_admitted']
        assert expected.read_bytes()==raw and receipt['sha256']==TINY_SHA and receipt['source_sha256']==digest(be)
        assert src.read_bytes()==be and tiny.read_bytes()==raw and generate(tiny)==generate(expected)
        # v2 uses the same header wire layout here; derived fixture, not an
        # official v2 publisher artifact. Proves native direct v2 generation.
        v2=d/'tiny-derived-v2.gguf';v2.write_bytes(raw[:4]+struct.pack('<I',2)+raw[8:]);assert generate(v2)==generate(tiny)
        v2original=v2.read_bytes();v3=d/'tiny-upgraded-v3.gguf';vr=upgrade(v2,v3)
        assert (vr['source_version'],vr['target_version'])==(2,3)
        assert vr['readback_verified'] and vr['source_unchanged'] and not vr['generation_admitted']
        assert vr['source_sha256']==digest(v2original) and vr['sha256']==TINY_SHA
        assert v3.read_bytes()==raw and v2.read_bytes()==v2original and generate(v3)==generate(tiny)
        migration_refusals=[]
        for label,data in [('v3',raw),('v3-be',be),('v2-be',be[:4]+struct.pack('>I',2)+be[8:]),('v1',raw[:4]+struct.pack('<I',1)+raw[8:]),('ggml',b'ggml'+raw[4:]),('truncated',v2original[:-64])]:
            bad=d/('upgrade-'+label+'.gguf');bad.write_bytes(data);target=d/('upgrade-'+label+'-out.gguf')
            upgrade(bad,target,ok=False);assert not target.exists() and bad.read_bytes()==data
            migration_refusals.append(label)
        for label,kwargs in [('hash',{'sha':'0'*64}),('budget',{'limit':len(raw)-1})]:
            target=d/('upgrade-'+label+'.gguf');upgrade(v2,target,ok=False,**kwargs);assert not target.exists();migration_refusals.append(label)
        upgrade(v2,v3,ok=False);assert v3.read_bytes()==raw;migration_refusals.append('existing')
        inputlink=d/'upgrade-source-link.gguf';inputlink.symlink_to(v2);target=d/'upgrade-source-link-out.gguf';upgrade(inputlink,target,ok=False);assert not target.exists();migration_refusals.append('source-symlink')
        target=d/'upgrade-destination-link.gguf';target.symlink_to(v3);upgrade(v2,target,ok=False);assert target.is_symlink() and v3.read_bytes()==raw;migration_refusals.append('destination-symlink')
        shared_upgrade=d/'upgrade-shared';shared_upgrade.mkdir();shared_upgrade.chmod(0o777);target=shared_upgrade/'out.gguf';upgrade(v2,target,ok=False);assert not target.exists();migration_refusals.append('shared-parent')
        assert v2.read_bytes()==v2original and tiny.read_bytes()==raw
        m=mixed_fixture();mb,mt,mm=le_to_be(m);mbe=d/'mixed-be.gguf';mle=d/'mixed-le.gguf';mbe.write_bytes(mb)
        mv2=d/'mixed-v2.gguf';mv2.write_bytes(m[:4]+struct.pack('<I',2)+m[8:]);mv3=d/'mixed-upgraded-v3.gguf'
        upgrade(mv2,mv3);assert mv3.read_bytes()==m
        mr=convert(mbe,mle);assert mle.read_bytes()==m and mbe.read_bytes()==mb and mr['metadata_count']==mm and mr['tensor_count']==len(WIRE)
        failures=[]
        for label,data in [('v2-be',be[:4]+struct.pack('>I',2)+be[8:]),('v1',raw[:4]+struct.pack('<I',1)+raw[8:]),('ggml',b'ggml'+raw[4:]),('unsupported-q8_1',unsupported_be()),('truncated',be[:-64]),('unpadded-metadata-only',b'GGUF'+struct.pack('>IQQ',3,0,0)),('malformed',b'X'+be[1:]),('already-le',raw)]:
            bad=d/(label+'.gguf');bad.write_bytes(data);dest=d/(label+'-out.gguf');r=convert(bad,dest,ok=False);assert not dest.exists() and bad.read_bytes()==data;failures.append(label)
            if label=='unsupported-q8_1':assert 'unsupported tensor wire type' in r.stderr
        for label,kwargs in [('wrong-sha',{'sha':'0'*64}),('budget',{'limit':len(be)-1})]:
            dest=d/(label+'.gguf');convert(src,dest,ok=False,**kwargs);assert not dest.exists();failures.append(label)
        old=d/'existing.gguf';old.write_bytes(b'preserve');convert(src,old,ok=False);assert old.read_bytes()==b'preserve';failures.append('existing')
        symlink=d/'symlink.gguf';symlink.symlink_to(old);convert(src,symlink,ok=False);assert symlink.is_symlink() and old.read_bytes()==b'preserve';failures.append('destination-symlink')
        inputlink=d/'inputlink.gguf';inputlink.symlink_to(src);target=d/'inputlink-out.gguf';convert(inputlink,target,ok=False);assert not target.exists() and inputlink.is_symlink();failures.append('source-symlink')
        shared=d/'shared';shared.mkdir(mode=0o777);shared.chmod(0o777);target=shared/'out.gguf';convert(src,target,ok=False);assert not target.exists();failures.append('shared-parent')
        assert src.read_bytes()==be and tiny.read_bytes()==raw
        print(json.dumps({'schema':1,'source_model_sha256':TINY_SHA,'derived_be_sha256':digest(be),'normalized_sha256':receipt['sha256'],'derived_model_tensor_count':len(tensors),'derived_model_metadata_count':nm,'actual_native_direct_le_v3_v2_and_normalized_generation':generate(expected),'synthetic_wire_types':sorted(WIRE),'synthetic_metadata_count':mm,'all_synthetic_bytes_preserved':True,'refusals':failures,'source_unchanged':True,'official_be_published_model':False,'v2_upgrade_exact_v3_sha256':vr['sha256'],'v2_upgrade_refusals':migration_refusals,'v2_upgrade_exact_mixed_container':True},sort_keys=True))
if __name__=='__main__':main()
