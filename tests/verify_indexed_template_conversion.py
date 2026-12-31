#!/usr/bin/env python3
"""Complete derived TinyStories indexed safetensors -> template GGUF witness.

Source weights are independently decoded from the pinned official GGUF using
NumPy. The caller explicitly supplies exact GGUF tokenizer snapshot and config
metadata authority; no synthetic HF tokenizer behavior is claimed.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import numpy as np
from verify_gguf_defensive_admission import parse as parse_gguf, record, enc

TINY_SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(obj):return json.dumps(obj,separators=(',',':'),ensure_ascii=False).encode()
def wj(path,obj):path.write_bytes(j(obj))
def role(name):
    top={'token_embd.weight':'model.embed_tokens.weight','output.weight':'lm_head.weight','output_norm.weight':'model.norm.weight'}
    if name in top:return top[name]
    _,i,r,_=name.split('.')
    return f'model.layers.{i}.'+{'attn_norm':'input_layernorm','ffn_norm':'post_attention_layernorm','attn_q':'self_attn.q_proj','attn_k':'self_attn.k_proj','attn_v':'self_attn.v_proj','attn_output':'self_attn.o_proj','ffn_gate':'mlp.gate_proj','ffn_up':'mlp.up_proj','ffn_down':'mlp.down_proj'}[r]+'.weight'
def unpack_array(meta,name,kind):
    code,buf,*_=meta[name];assert code==9;item,n=struct.unpack_from('<IQ',buf);at=12
    if kind=='str':
        assert item==8;out=[]
        for _ in range(n):
            size,=struct.unpack_from('<Q',buf,at);at+=8;out.append(buf[at:at+size].decode());at+=size
        assert at==len(buf);return out
    assert item==({'bits':6,'int':5}[kind]);return list(struct.unpack_from('<'+('I' if kind=='bits' else 'i')*n,buf,at))
def u32(meta,key):return struct.unpack('<I',meta[key][1])[0]
def f32(meta,key):return struct.unpack('<f',meta[key][1])[0]
def decoded(template):
    raw=template.read_bytes();assert hashlib.sha256(raw).hexdigest()==TINY_SHA
    md,ts,_,_,base,alignment=parse_gguf(raw);out=[]
    for name,(dims,code,off) in ts.items():
        n=math.prod(dims)
        if code==0:data=raw[base+off:base+off+n*4]
        elif code==8:
            blocks=np.frombuffer(raw,offset=base+off,count=n//32*34,dtype=np.uint8).reshape(-1,34)
            scale=blocks[:,:2].copy().view('<f2').astype('<f4');q=blocks[:,2:].view(np.int8).astype('<f4')
            data=(q*scale).astype('<f4').tobytes()
        else:raise AssertionError(code)
        assert len(data)==n*4;out.append({'name':name,'hf':role(name),'dims':dims,'code':0,'dtype':'F32','data':data})
    config={'architectures':['LlamaForCausalLM'],'model_type':'llama','hidden_size':u32(md,'llama.embedding_length'),'num_hidden_layers':u32(md,'llama.block_count'),'num_attention_heads':u32(md,'llama.attention.head_count'),'num_key_value_heads':u32(md,'llama.attention.head_count'),'head_dim':u32(md,'llama.rope.dimension_count'),'intermediate_size':u32(md,'llama.feed_forward_length'),'vocab_size':len(unpack_array(md,'tokenizer.ggml.tokens','str')),'max_position_embeddings':u32(md,'llama.context_length'),'bos_token_id':u32(md,'tokenizer.ggml.bos_token_id'),'eos_token_id':u32(md,'tokenizer.ggml.eos_token_id'),'unk_token_id':u32(md,'tokenizer.ggml.unknown_token_id'),'rms_norm_eps':f32(md,'llama.attention.layer_norm_rms_epsilon'),'rope_theta':10000.0,'hidden_act':'silu','tie_word_embeddings':False,'torch_dtype':'float32'}
    token={'schema':1,'kind':'altra-gguf-template-v1','template_sha256':TINY_SHA,'model':'llama','tokens':unpack_array(md,'tokenizer.ggml.tokens','str'),'score_bits':unpack_array(md,'tokenizer.ggml.scores','bits'),'token_types':unpack_array(md,'tokenizer.ggml.token_type','int'),'special_ids':{k:u32(md,'tokenizer.ggml.'+k) for k in ('bos_token_id','eos_token_id','unknown_token_id','seperator_token_id','padding_token_id')}}
    return raw,md,alignment,out,config,token

def write_bundle(folder,rows,config,token):
    folder.mkdir(mode=0o700);wj(folder/'config.json',config);wj(folder/'tokenizer.json',token)
    mapping={};groups=[rows[:19],rows[19:38],rows[38:]]
    for i,group in enumerate(groups,1):
        name=f'model-{i:05d}-of-00003.safetensors';header={'__metadata__':{'format':'pt'}};offset=0
        for row in group:
            size=len(row['data']);header[row['hf']]={'dtype':row['dtype'],'shape':list(reversed(row['dims'])),'data_offsets':[offset,offset+size]};offset+=size;mapping[row['hf']]=name
        h=j(header);h+=b' '*(-len(h)%8)
        with (folder/name).open('wb') as f:
            f.write(struct.pack('<Q',len(h)));f.write(h)
            for row in group:f.write(row['data'])
    wj(folder/'model.safetensors.index.json',{'metadata':{'total_size':sum(len(r['data']) for r in rows)},'weight_map':mapping})

def manifest(folder,path):
    data=[{'file':p.name,'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(folder.iterdir())];wj(path,{'schema':1,'artifacts':data});return sum(x['bytes'] for x in data),sha(path)

def oracle(path,raw,md,align,rows,manifest_sha):
    # Independent expected GGUF: exact template metadata records, explicit
    # stale quantization hint removal and provenance fields, own role table.
    keep=[k for k in md if k not in ('general.file_type','general.quantization_version')]
    role_text='ALTRA-INDEXED-TEMPLATE-MAP-v1\n'+''.join(f'{r["hf"]}:{r["name"]}:{r["dtype"]}:{len(r["data"])}\n' for r in rows)
    map_sha=hashlib.sha256(role_text.encode()).hexdigest();extra=[('altra.import.manifest_sha256',8,manifest_sha),('altra.import.template_sha256',8,TINY_SHA),('altra.import.role_map_sha256',8,map_sha)]
    header=b'GGUF'+struct.pack('<IQQ',3,len(rows),len(keep)+len(extra))+b''.join(raw[md[k][2]:md[k][3]] for k in keep)+b''.join(record(*e) for e in extra)
    off=0
    for r in rows:
        off=(off+align-1)//align*align;header+=enc(8,r['name'])+struct.pack('<I',len(r['dims']))+b''.join(struct.pack('<Q',x) for x in r['dims'])+struct.pack('<IQ',r['code'],off);off+=len(r['data'])
    header+=bytes((-len(header))%align)
    with path.open('wb') as f:
        f.write(header);at=0
        for r in rows:
            pad=(-at)%align;f.write(bytes(pad));f.write(r['data']);at+=pad+len(r['data'])
        f.write(bytes((-at)%align))
    return map_sha

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--altra',type=Path,required=True);ap.add_argument('--tiny',type=Path,required=True);a=ap.parse_args();binary=a.altra.resolve(strict=True);tiny=a.tiny.resolve(strict=True)
    raw,md,alignment,rows,config,token=decoded(tiny);assert len(rows)==57 and len(token['tokens'])==32000
    def invoke(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=180)
        assert r.returncode==(0 if ok else 2),(args,r.returncode,r.stderr[-600:],r.stdout[-600:])
        if not ok:assert not r.stdout
        return r
    def gen(path):return [int(x) for x in invoke('llama-run-ids',path,16,2,'scalar',1,2).stdout.split()]
    def convert(bundle,mp,msha,out,ib,ob,tsha=TINY_SHA,ok=True):
        r=invoke('convert-indexed-template',bundle,mp,msha,tiny,tsha,out,ib,ob,ok=ok);return json.loads(r.stdout) if ok else None
    with tempfile.TemporaryDirectory(prefix='altra-indexed-template-') as folder:
        d=Path(folder);bundle=d/'input';mp=d/'manifest.json';write_bundle(bundle,rows,config,token);ib,msha=manifest(bundle,mp);reference=d/'reference.gguf';map_sha=oracle(reference,raw,md,alignment,rows,msha);ob=reference.stat().st_size;out=d/'converted.gguf'
        saved={x.name:sha(x) for x in bundle.iterdir()};receipt=convert(bundle,mp,msha,out,ib,ob)
        assert receipt['sha256']==sha(out)==sha(reference) and receipt['role_map_sha256']==map_sha and receipt['tensor_count']==57
        assert receipt['exact_complete_template_roles'] and receipt['template_tokenizer_snapshot_exact'] and receipt['weight_bytes_preserved'] and not receipt['quantization_performed'] and not receipt['generation_admitted'] and not receipt['generic_hf_tokenizer_conversion']
        generation=gen(out);assert generation==gen(reference) and len(generation)==2
        assert {x.name:sha(x) for x in bundle.iterdir()}==saved and sha(tiny)==TINY_SHA
        # Standard HF import must not accept our explicitly custom snapshot as a
        # semantic HF tokenizer. Only the pinned template command may consume it.
        invoke('inspect-hf-import',bundle,mp,msha,ib,ok=False)
        refusals=['ordinary-hf-custom-snapshot'];bad=d/'refused.gguf'
        for label,kwargs in [('manifest-sha',{'msha':'0'*64}),('template-sha',{'tsha':'0'*64}),('input-budget',{'ib':ib-1}),('output-budget',{'ob':ob-1})]:
            values={'bundle':bundle,'mp':mp,'msha':msha,'out':bad,'ib':ib,'ob':ob,'ok':False};values.update(kwargs);convert(**values);assert not bad.exists();refusals.append(label)
        old=d/'existing.gguf';old.write_bytes(b'preserve');convert(bundle,mp,msha,old,ib,ob,ok=False);assert old.read_bytes()==b'preserve';refusals.append('existing-output')
        for label,name,change in [('token-score-bits','tokenizer.json',lambda v:v['score_bits'].__setitem__(10,v['score_bits'][10]^1)),('token-type','tokenizer.json',lambda v:v['token_types'].__setitem__(10,1)),('config-epsilon','config.json',lambda v:v.update(rms_norm_eps=1e-3)),('config-rope','config.json',lambda v:v.update(rope_theta=9999)),('missing-index-role','model.safetensors.index.json',lambda v:v['weight_map'].pop(rows[0]['hf']))]:
            p=bundle/name;old=p.read_bytes();v=json.loads(old);change(v)
            # Tiny token 10 already byte type 6, so replacing with type 1 is material.
            wj(p,v);budget,h=manifest(bundle,mp);convert(bundle,mp,h,bad,budget,ob,ok=False);assert not bad.exists();p.write_bytes(old);refusals.append(label)
        ib,msha=manifest(bundle,mp);assert {x.name:sha(x) for x in bundle.iterdir()}==saved
        # The manifest, shards, tokenizer snapshot, config and weight index can
        # all agree while a required graph role is absent. Conversion must
        # refuse that structurally consistent partial checkpoint, not fill it.
        partial=d/'partial';write_bundle(partial,rows[:-1],config,token);partial_manifest=d/'partial-manifest.json';pib,pms=manifest(partial,partial_manifest)
        before_partial={x.name:sha(x) for x in partial.iterdir()};convert(partial,partial_manifest,pms,bad,pib,ob,ok=False)
        assert not bad.exists() and {x.name:sha(x) for x in partial.iterdir()}==before_partial;shutil.rmtree(partial);refusals.append('complete-index-but-missing-required-role')
        f32_sha=sha(out);f32_bytes=out.stat().st_size;shutil.rmtree(bundle);out.unlink();reference.unlink()
        # A second complete derived model uses two explicitly changed matrix
        # encodings. The native converter copies those exact F16/BF16 bytes;
        # conversion from F32 to those types is independent fixture construction.
        mixed=[dict(r) for r in rows]
        for r,dtype in zip((next(x for x in mixed if x['name']=='blk.0.attn_q.weight'),next(x for x in mixed if x['name']=='blk.0.attn_k.weight')),('F16','BF16')):
            f=np.frombuffer(r['data'],dtype='<f4')
            if dtype=='F16':r['data']=f.astype('<f2').tobytes();r['code']=1
            else:
                bits=f.view('<u4');rounded=bits+np.uint32(0x7fff)+((bits>>16)&1);r['data']=(rounded>>16).astype('<u2').tobytes();r['code']=30
            r['dtype']=dtype
        bundle=d/'mixed-input';write_bundle(bundle,mixed,config,token);ib,msha=manifest(bundle,mp);oracle_path=d/'mixed-reference.gguf';oracle(oracle_path,raw,md,alignment,mixed,msha);mixout=d/'mixed-converted.gguf';before={x.name:sha(x) for x in bundle.iterdir()};r=convert(bundle,mp,msha,mixout,ib,oracle_path.stat().st_size)
        assert sha(mixout)==sha(oracle_path)==r['sha256'] and {0,1,30}=={x[1] for x in parse_gguf(mixout.read_bytes())[1].values()}
        mixed_generation=gen(mixout);assert mixed_generation==gen(oracle_path) and {x.name:sha(x) for x in bundle.iterdir()}==before and sha(tiny)==TINY_SHA
        print(json.dumps({'schema':1,'original_official_gguf_sha256':TINY_SHA,'derived_complete_f32_shards':3,'tensor_count':57,'tokenizer_snapshot_entries':32000,'f32_native_output_sha256':f32_sha,'f32_output_bytes':f32_bytes,'f32_independent_reference_generation':generation,'mixed_dtype_wire_codes':[0,1,30],'mixed_native_output_sha256':r['sha256'],'mixed_independent_reference_generation':mixed_generation,'strict_refusals':refusals,'source_unchanged':True,'generic_hf_tokenizer_conversion':False,'new_weights_downloaded':False},sort_keys=True))
if __name__=='__main__':main()
