#!/usr/bin/env python3
"""Independent installed GGUF structure/metadata preservation and admission witness."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
TINY_SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def hs(x):return hashlib.sha256(x).hexdigest()
FMT={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'B',10:'Q',11:'q',12:'d'}
def enc(c,v,e='<'):
    if c==8:
        b=v.encode() if isinstance(v,str) else v
        return struct.pack(e+'Q',len(b))+b
    if c==9:
        t,a=v;return struct.pack(e+'IQ',t,len(a))+b''.join(enc(t,x,e) for x in a)
    return struct.pack(e+FMT[c],v)
def record(k,c,v,e='<'):return enc(8,k,e)+struct.pack(e+'I',c)+enc(c,v,e)
def parse(b):
    e='<' if b[4] in (2,3) else '>';at=4
    def n(f):
        nonlocal at
        x,=struct.unpack_from(e+f,b,at);at+=struct.calcsize(f);return x
    def v(c):
        nonlocal at
        if c==8:
            z=n('Q');x=b[at:at+z];at+=z;return x
        if c==9:
            t=n('I');z=n('Q')
            for _ in range(z):v(t)
            return
        return n(FMT[c])
    ver=n('I');nt=n('Q');nm=n('Q');md={};align=32
    for _ in range(nm):
        start=at;k=v(8).decode();c=n('I');rawstart=at;x=v(c)
        md[k]=(c,b[rawstart:at],start,at)
        if k=='general.alignment':align=x
    table=at;ts={}
    for _ in range(nt):
        name=v(8).decode();rank=n('I');dims=tuple(n('Q') for _ in range(rank));c=n('I');offset=n('Q')
        ts[name]=(dims,c,offset)
    end=at;base=(at+align-1)//align*align
    return md,ts,table,end,base,align
def rewrite(raw,entries,drop=()):
    md,ts,table,end,base,align=parse(raw)
    keep=b''.join(raw[x[2]:x[3]] for k,x in md.items() if k not in drop)
    new=b'GGUF'+struct.pack('<IQQ',3,len(ts),len(md)-len(drop)+len(entries))+keep+b''.join(record(*z) for z in entries)+raw[table:end]
    return new+b'\0'*(-len(new)%align)+raw[base:]
def synth(e='<',entries=(),tensors=(),payload=4,padbyte=0,align=32):
    out=b'GGUF'+struct.pack(e+'IQQ',3,len(tensors),len(entries))+b''.join(record(*row,e) for row in entries)
    for name,dims,code,rel in tensors:
        out+=enc(8,name,e)+struct.pack(e+'I',len(dims))+b''.join(struct.pack(e+'Q',d) for d in dims)+struct.pack(e+'IQ',code,rel)
    return out+bytes([padbyte])*(-len(out)%align)+b'\0'*payload
def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--tiny',type=Path,required=True);p.add_argument('--dense',type=Path);p.add_argument('--qwen',type=Path);p.add_argument('--smol',type=Path);a=p.parse_args();b=a.binary.resolve();tiny=a.tiny.resolve();original=tiny.read_bytes();assert hs(original)==TINY_SHA
    def call(*args,ok=True):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=180)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stderr[:400],r.stdout[:400])
        return r
    with tempfile.TemporaryDirectory(prefix='altra-gguf-admission-') as tmp:
        d=Path(tmp)
        extensions=[('vendor.future_note',8,'Unicode 🧪 label'),('vendor.exact_id',10,2**64-1),('vendor.nested',9,(9,[(7,[True,False]),(11,[-2**63,4])]))]
        mutated=rewrite(original,extensions);src=d/'unknown-metadata.gguf';src.write_bytes(mutated);original_md,original_ts,_,_,base,_=parse(mutated)
        pristine=call('generate','--model',tiny,'--sha256',TINY_SHA,'--max-tokens',2,'--ids',1).stdout
        assert pristine==b'9038\n2501\n'
        assert call('generate','--model',src,'--sha256',hs(mutated),'--max-tokens',2,'--ids',1).stdout==pristine
        shards=d/'split';call('split-gguf',src,shards,20)
        first=sorted(shards.glob('*.gguf'))[0]
        call('verify-split',first)
        first_md,*_=parse(first.read_bytes())
        merge=d/'merged.gguf';call('merge-gguf',first,merge)
        merged=merge.read_bytes();mm,mt,_,_,mb,_=parse(merged)
        # Every metadata value (known or unknown) exact wire type+bytes.
        assert {k:v[:2] for k,v in original_md.items()}=={k:v[:2] for k,v in mm.items()}
        for k,*_ in extensions:assert first_md[k][:2]==original_md[k][:2]
        assert set(original_ts)==set(mt)
        # Compare all packed tensor bytes using independent type size table
        # for actual Tiny's F32 and Q8_0 mixed role encodings.
        for k,(dims,c,offset) in original_ts.items():
            mdims,mc,mo=mt[k];assert (dims,c)==(mdims,mc)
            import math
            n=math.prod(dims);size=n*4 if c==0 else n//32*34
            assert c in (0,8) and mutated[base+offset:base+offset+size]==merged[mb+mo:mb+mo+size]
        assert call('generate','--model',merge,'--sha256',hs(merged),'--max-tokens',2,'--ids',1).stdout==pristine
        rq=d/'requant.gguf';call('requantize-gguf',src,rq,hs(mutated),2,'allow-lossy','all-linear')
        rraw=rq.read_bytes();rm,rt,_,_,rb,_=parse(rraw)
        for k,v in original_md.items():
            if k!='general.file_type':assert rm[k][:2]==v[:2],k
        assert 'general.file_type' not in rm
        assert {c for dims,c,offset in rt.values()}=={0,2,8}
        # Only structural+direct generic execution of explicitly supported
        # mixed types claimed; generations may differ after lossy conversion.
        assert len(call('llama-run-ids',rq,128,2,'scalar',1).stdout.split())==2
        # A local, exact hash is artifact authority, not executable-graph
        # authority. Catalogue records explicitly remain unvalidated.
        catalog=d/'trust-catalog';call('catalog-init',catalog)
        receipt=json.loads(call('catalog-add-reference',catalog,'derived',src,hs(mutated)).stdout)
        assert receipt['receipt']['runtime_validated'] is False
        assert call('catalog-generate',catalog,'derived','--max-tokens',2,'--ids',1).stdout==pristine
        for i,(entries,drop) in enumerate((
            ([('llama.attention.sliding_window',4,16)],()),
            ([('adapter.type',8,'lora')],()),
            ([('general.type',8,'adapter')],()),
            ([('qwen2.block_count',4,6)],()),
            ([('llama.attention.layer_norm_rms_epsilon',6,float('nan'))],('llama.attention.layer_norm_rms_epsilon',)),
            ([],('llama.block_count',)),
            ([('general.architecture',8,'unknown_future')],('general.architecture',)),
        )):
            f=d/f'bad-execution-{i}.gguf';f.write_bytes(rewrite(original,entries,drop))
            assert json.loads(call('inspect-gguf',f).stdout)['generation_admitted'] is False
            assert not call('generate','--model',f,'--max-tokens',1,'--ids',1,ok=False).stdout
            actual=hs(f.read_bytes())
            assert not call('generate','--model',f,'--sha256',actual,'--max-tokens',1,'--ids',1,ok=False).stdout
            assert not call('generate','--model',f,'--sha256',actual,'--max-tokens',1,'--prompt','Once upon','--output','text',ok=False).stdout
            if i==0:
                bad_receipt=json.loads(call('catalog-add-reference',catalog,'incompatible',f,actual).stdout)
                assert bad_receipt['receipt']['runtime_validated'] is False
                assert not call('catalog-generate',catalog,'incompatible','--max-tokens',1,'--ids',1,ok=False).stdout
                assert json.loads(call('catalog-show',catalog,'incompatible').stdout)['receipt']['runtime_validated'] is False
        assert not call('generate','--model',tiny,'--sha256','0'*64,'--max-tokens',1,'--ids',1,ok=False).stdout
        neg=0
        for e in ('<','>'):
            t=[('x',[1],0,0)]
            malformed=[
                (synth(e,tensors=[('x',[],0,0)]),'invalid-shape'),
                (synth(e,tensors=[('x',[0],0,0)]),'invalid-shape'),
                (synth(e,tensors=[('x',[31],8,0)],payload=34),'invalid-block'),
                (synth(e,entries=[('general.alignment',4,3)],tensors=t),'invalid-alignment'),
                (synth(e,tensors=t,padbyte=1),'invalid-padding'),
                (synth(e,tensors=[('x',[2**63,4],0,0)],payload=0),'overflow'),
                (synth(e,tensors=[('x',[1],0,0),('y',[1],0,0)]),'overlapping-tensors'),
                (synth(e,tensors=t,payload=3),'tensor-out-of-bounds'),
                (synth(e,entries=[('vendor.invalid',8,b'\xff')],tensors=t),'invalid-utf8'),
                (synth(e,entries=[('vendor.dupe',4,1),('vendor.dupe',4,2)],tensors=t),'duplicate-metadata'),
                (synth(e,tensors=[('x',[1],0,0),('x',[1],0,32)],payload=36),'duplicate-tensor'),
                (synth(e,tensors=[('x',[1],9999,0)]),'unsupported-tensor-type'),
                (synth(e,entries=[('vendor.invalid',7,2)],tensors=t),'invalid-boolean'),
            ]
            for i,(raw,error) in enumerate(malformed):
                f=d/f'bad-{ord(e)}-{i}.gguf';f.write_bytes(raw)
                observed=json.loads(call('inspect-gguf',f,ok=False).stdout)
                assert observed['status']=='refused' and observed['error']==error,(i,error,observed)
                neg+=1
        witness=call('host-session-proof')
        assert 'PASS same inode mutation' in witness.stderr.decode()
        assert json.loads(witness.stdout)['mapped_replacement']
        assert hs(tiny.read_bytes())==TINY_SHA and hs(src.read_bytes())==hs(mutated)
        other_profiles=[]
        for path,expected in [(a.dense,'1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9'),(a.qwen,'ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'),(a.smol,'a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220')]:
            if path is None:continue
            with path.open('rb') as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==expected
            result=json.loads(call('architecture-check',path,128).stdout)
            assert result['core_roles_passed'] and result['additional_header_preflight_passed'] and not result['runtime_validated'],result
            other_profiles.append({'sha256':expected,'family':result['family'],'header_graph_preflight':True})
        if a.dense:
            with a.dense.open('rb') as f:prefix=f.read(32*1024*1024)
            _,_,_,_,oldbase,_=parse(prefix)
            bad=rewrite(prefix,[('lfm2.attention.sliding_window',4,16)])
            _,_,_,_,newbase,_=parse(bad)
            path=d/'dense-unknown-graph-header.gguf'
            # Disposable sparse extent validates only the header; no weight
            # read or generation is attempted or claimed.
            with path.open('wb') as f:
                f.write(bad[:newbase]);f.truncate(a.dense.stat().st_size-oldbase+newbase)
            refusal=json.loads(call('architecture-check',path,128,ok=False).stdout)
            assert not refusal['additional_header_preflight_passed']
            other_profiles.append({'family':'lfm2-unknown-graph-header','header_graph_preflight_refused':True,'fixture':'sparse-header-only'})
        print(json.dumps({'other_profiles':other_profiles,'status':'pass','unknown_metadata_keys':len(extensions),'metadata_records_preserved':len(original_md),'tensor_payloads_exact':len(original_ts),'split_merge_requant_preserved':True,'mixed_role_execution':True,'unknown_executable_semantics_refused':7,'correct_local_sha_semantic_refusals':14,'catalog_reference_not_runtime_authority':True,'malformed_le_be_refused':neg,'retained_mapping_same_inode_and_replacement':True,'wrong_digest_refused':True,'original_unchanged':True}))
if __name__=='__main__':main()
