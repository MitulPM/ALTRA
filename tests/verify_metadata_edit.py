"""Independent GGUF metadata-only copy and real separate draft execution."""
import argparse,hashlib,json,os,struct,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse,rewrite
p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--tiny',type=Path,required=True);a=p.parse_args()
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def hs(b):return hashlib.sha256(b).hexdigest()
raw=a.tiny.read_bytes();assert hs(raw)==SHA
md,ts,_,_,base,_=parse(raw)
def call(*args,ok=True):
    q=subprocess.run([str(a.binary.resolve()),*map(str,args)],capture_output=True,timeout=180)
    assert (q.returncode==0)==ok,(args,q.returncode,q.stderr[-1400:],q.stdout[:500])
    if not ok:assert not q.stdout
    return q.stdout
def edit(src,dst,key,op,value=None,ok=True,expected=None,budget=64*1024*1024):
    return call('metadata-edit-copy',src,dst,expected or hs(src.read_bytes()),budget,key,op,*([value] if value is not None else []),ok=ok)
def verify(src,dst,key,expected):
    a0,b0=src.read_bytes(),dst.read_bytes();am,at,_,_,ab,_=parse(a0);bm,bt,_,_,bb,_=parse(b0)
    assert at==bt and a0[ab:]==b0[bb:]
    assert {k:v[:2] for k,v in am.items() if k!=key}=={k:v[:2] for k,v in bm.items() if k!=key}
    if expected is None:assert key not in bm
    else:
        typ,value,*_=bm[key];assert typ==8 and struct.unpack_from('<Q',value)[0]==len(expected.encode()) and value[8:]==expected.encode()
    return {'source_sha256':hs(a0),'output_sha256':hs(b0),'tensor_count':len(at),'payload_bytes':len(a0)-ab,'key':key}
rows=[]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);named=root/'named.gguf';noted=root/'noted.gguf';dropped=root/'dropped.gguf'
    val='Editorial note — Unicode 🧪'
    r=json.loads(edit(a.tiny,named,'general.name','set-string',val));assert r['payload_exact_readback'] and r['source_unchanged'] and r['directory_synced']
    rows.append(verify(a.tiny,named,'general.name',val))
    edit(named,noted,'altra.note.review','set-string','scoped conversion')
    rows.append(verify(named,noted,'altra.note.review','scoped conversion'))
    edit(noted,dropped,'altra.note.review','drop')
    rows.append(verify(noted,dropped,'altra.note.review',None))
    assert hs(named.read_bytes())==hs(dropped.read_bytes())
    # Exact graph behavior survives purely descriptive copy; target pin is
    # caller-provided new digest, no automatic publisher claim.
    base_ids=call('generate','--model',a.tiny,'--sha256',SHA,'--context',128,'--max-tokens',8,'--ids',1,9038,2501)
    assert base_ids==call('generate','--model',named,'--sha256',hs(named.read_bytes()),'--context',128,'--max-tokens',8,'--ids',1,9038,2501)
    # Existing separate draft witness deliberately perturbs one output row.
    tokens=list(map(int,base_ids.split()));draft=root/'draft.gguf';altered=bytearray(raw)
    dims,code,off=ts['output.weight'];assert code==8
    stride=dims[0]//32*34;start=base+off+tokens[1]*stride;altered[start:start+stride]=bytes(stride);draft.write_bytes(altered)
    copy=root/'draft-note.gguf';edit(draft,copy,'altra.note.review','set-string','different header, identical tokenizer and roles')
    rows.append(verify(draft,copy,'altra.note.review','different header, identical tokenizer and roles'))
    args=[a.tiny,SHA,copy,hs(copy.read_bytes()),128,8,4,0,'cpu',1,'f32','q8-tokenizer-exact',1024**3,'refuse',1,9038,2501]
    docs=[json.loads(x) for x in call('tiny-draft-verify',*args).splitlines()]
    assert docs[0]['semantic_descriptive_exclusions'] and docs[0]['draft_quant']=='exact-tokenizer-roles'
    assert docs[-1]['token_ids']==tokens and docs[-1]['mismatch_windows']>0 and docs[-1]['accepted_tokens']>0
    args[11]='q8-header-exact';call('tiny-draft-verify',*args,ok=False)
    # Structurally valid tokenizer attribute mutation: exact match refuses
    # even when the graph dimensions/payload stay the same.
    bad=root/'bad-tokenizer.gguf'
    key='tokenizer.ggml.bos_token_id';assert key in md
    bad.write_bytes(rewrite(copy.read_bytes(),[(key,4,3)],drop=(key,)))
    args[2]=bad;args[3]=hs(bad.read_bytes());args[11]='q8-tokenizer-exact';call('tiny-draft-verify',*args,ok=False)
    rejected=0
    for key in ('general.architecture','general.alignment','general.license','general.file_type','llama.embedding_length','tokenizer.ggml.tokens','altra.quant.extension.143','altra.requant.source_sha256'):
        dest=root/'refused.gguf';edit(a.tiny,dest,key,'set-string','bad',ok=False);assert not dest.exists();rejected+=1
    edit(a.tiny,root/'refused.gguf','altra.note.missing','drop',ok=False)
    edit(a.tiny,named,'general.name','set-string','overwrite',ok=False)
    edit(a.tiny,root/'refused.gguf','general.name','set-string','wrong SHA',ok=False,expected='0'*64)
    edit(a.tiny,root/'refused.gguf','general.name','set-string','too small',ok=False,budget=1)
    link=root/'linked.gguf';link.symlink_to(a.tiny.resolve());edit(a.tiny,link,'general.name','set-string','symlink',ok=False)
    assert hs(a.tiny.read_bytes())==SHA
print(json.dumps({'binary_sha256':hs(a.binary.read_bytes()),'actual_metadata_copy_cases':rows,'actual_target_tokens':tokens,'draft_accepted_tokens':docs[-1]['accepted_tokens'],'draft_mismatch_windows':docs[-1]['mismatch_windows'],'exact_tokenizer_metadata_sha256':docs[0]['tokenizer_metadata_sha256'],'invariant_key_refusals':rejected,'separate_strict_header_refused':True,'mismatching_tokenizer_refused':True,'additional_safe_copy_refusals':5,'source_unchanged':True,'auxiliary_multimodal_execution_claimed':False},indent=2))
