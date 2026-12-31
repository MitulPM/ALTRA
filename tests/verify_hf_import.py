#!/usr/bin/env python3
"""Independent local HF manifest/index import acceptance, no model execution.

Optional publisher Qwen metadata + two actual GGUF F32 norms are a derived
partial checkpoint witness, never represented as complete official safetensors.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

QWEN_SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
HF_REV='7ae557604adf67be50417f59c2c2f167def9a775'
HF_FILES={'config.json':'18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45','tokenizer.json':'c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539','tokenizer_config.json':'5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583'}

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(obj):return json.dumps(obj,separators=(',',':'),ensure_ascii=False).encode()
def write_json(p,obj):p.write_bytes(j(obj))
def tensorfile(rows):
    header={'__metadata__':{'format':'pt'}};payload=b''
    for name,dtype,shape,data in rows:
        header[name]={'dtype':dtype,'shape':shape,'data_offsets':[len(payload),len(payload)+len(data)]};payload+=data
    h=j(header);h+=b' '*(-len(h)%8)
    return struct.pack('<Q',len(h))+h+payload

def build_bundle(d,config,tokenizer,rows1,rows2,tc=None):
    d.mkdir(mode=0o700);write_json(d/'config.json',config);write_json(d/'tokenizer.json',tokenizer)
    if tc is not None:write_json(d/'tokenizer_config.json',tc)
    f1='model-00001-of-00002.safetensors';f2='model-00002-of-00002.safetensors'
    (d/f1).write_bytes(tensorfile(rows1));(d/f2).write_bytes(tensorfile(rows2))
    mapping={name:f1 for name,*_ in rows1};mapping.update({name:f2 for name,*_ in rows2})
    write_json(d/'model.safetensors.index.json',{'metadata':{'total_size':sum(len(row[3]) for row in rows1+rows2)},'weight_map':mapping})


def standard_config():return {'architectures':['LlamaForCausalLM'],'model_type':'llama','hidden_size':4,'num_hidden_layers':1,'num_attention_heads':2,'num_key_value_heads':1,'intermediate_size':8,'vocab_size':8,'max_position_embeddings':32,'bos_token_id':1,'eos_token_id':2,'torch_dtype':'bfloat16'}
def special(id,text):return {'id':id,'content':text,'single_word':False,'lstrip':False,'rstrip':False,'normalized':False,'special':True}
def standard_tokenizer():return {'version':'1.0','added_tokens':[special(1,'<s>'),special(2,'</s>')],'model':{'type':'BPE','vocab':{'<unk>':0,'<s>':1,'</s>':2,'a':3,'b':4,'ab':5,'x':6,'y':7},'merges':[['a','b']]}}
ROWS1=[('model.layers.0.input_layernorm.weight','F32',[4],struct.pack('<4f',1,2,3,4))]
ROWS2=[('model.layers.0.post_attention_layernorm.weight','BF16',[4],bytes.fromhex('803f004040408040'))]

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--altra',type=Path,required=True);ap.add_argument('--qwen',type=Path);ap.add_argument('--hf-metadata-dir',type=Path);a=ap.parse_args();binary=a.altra.resolve(strict=True)
    assert bool(a.qwen)==bool(a.hf_metadata_dir)
    def manifest(d,p):
        rows=[{'file':x.name,'bytes':x.stat().st_size,'sha256':sha(x)} for x in sorted(d.iterdir())]
        write_json(p,{'schema':1,'artifacts':rows});return sum(x['bytes'] for x in rows)
    def run(d,p,budget=None,expect=None,ok=True):
        if budget is None:budget=sum(x['bytes'] for x in json.loads(p.read_text())['artifacts'])
        before={x.name:(x.lstat().st_mode,x.lstat().st_size,os.readlink(x) if x.is_symlink() else sha(x)) for x in d.iterdir()}
        mhash=sha(p);r=subprocess.run([str(binary),'inspect-hf-import',str(d),str(p),expect or mhash,str(budget)],capture_output=True,text=True,timeout=180)
        assert before=={x.name:(x.lstat().st_mode,x.lstat().st_size,os.readlink(x) if x.is_symlink() else sha(x)) for x in d.iterdir()} and sha(p)==mhash
        assert r.returncode==(0 if ok else 2),(d,r.returncode,r.stderr[-600:],r.stdout[-600:])
        if not ok:assert not r.stdout;return r.stderr
        out=json.loads(r.stdout);assert out['exact_index_match'] and out['known_supplied_tensor_roles_shapes_verified']
        assert all(out[x] is False for x in ('architecture_graph_complete_checked','generation_admitted','gguf_conversion_performed','tokenizer_execution_verified','publisher_provenance_verified','remote_code_executed','network_requests','files_modified'))
        return out
    with tempfile.TemporaryDirectory(prefix='altra-hf-import-') as folder:
        work=Path(folder);base=work/'base';p=work/'owner-manifest.json';f1='model-00001-of-00002.safetensors';f2='model-00002-of-00002.safetensors';ix='model.safetensors.index.json'
        build_bundle(base,standard_config(),standard_tokenizer(),ROWS1,ROWS2,{'tokenizer_class':'LlamaTokenizerFast'})
        total=manifest(base,p);positive=run(base,p);assert positive['tensor_count']==2 and positive['shard_count']==2 and positive['payload_bytes']==24 and positive['tokenizer']['vocabulary_entries']==8
        for row,src in zip(positive['tensors'],ROWS1+ROWS2):assert (base/row['shard']).read_bytes()[row['absolute_offset']:row['absolute_offset']+row['bytes']]==src[3]
        refusals=[]
        def reject(label,change,update=True):
            d=work/label;shutil.copytree(base,d);m=work/(label+'.json');manifest(d,m)
            change(d,m)
            if update:manifest(d,m)
            run(d,m,ok=False);refusals.append(label)
        def patch(d,name,fn):
            q=d/name;v=json.loads(q.read_bytes());fn(v);write_json(q,v)
        run(base,p,total-1,ok=False);refusals.append('byte-budget');run(base,p,total,expect='0'*64,ok=False);refusals.append('manifest-sha')
        reject('artifact-sha',lambda d,m:(d/f1).write_bytes((d/f1).read_bytes()[:-1]+b'\xff'),False)
        reject('artifact-size',lambda d,m:(d/f1).write_bytes((d/f1).read_bytes()+b'0'),False)
        reject('extra-python',lambda d,m:(d/'modeling_custom.py').write_text('raise RuntimeError()'),False)
        reject('pickle-artifact',lambda d,m:(d/'model.bin').write_bytes(b'pickle-data'))
        reject('path-traversal',lambda d,m:patch(d.parent,m.name,lambda x:x['artifacts'][0].update(file='../config.json')),False)
        reject('duplicate-manifest',lambda d,m:patch(d.parent,m.name,lambda x:x['artifacts'].append(x['artifacts'][0])),False)
        reject('missing-shard',lambda d,m:(d/f2).unlink(),False)
        reject('symlink-shard',lambda d,m:((d/f2).unlink(),(d/f2).symlink_to(base/f2)),False)
        reject('hardlinked-shards',lambda d,m:((d/f2).unlink(),os.link(d/f1,d/f2)))
        reject('index-missing',lambda d,m:patch(d,ix,lambda x:x['weight_map'].pop(ROWS1[0][0])))
        reject('index-total',lambda d,m:patch(d,ix,lambda x:x['metadata'].update(total_size=999)))
        reject('index-wrong-shard',lambda d,m:patch(d,ix,lambda x:x['weight_map'].update({ROWS1[0][0]:f2,ROWS2[0][0]:f1})))
        reject('index-duplicate-key',lambda d,m:(d/ix).write_text('{"metadata":{"total_size":24},"weight_map":{"'+ROWS1[0][0]+'":"'+f1+'","'+ROWS1[0][0]+'":"'+f2+'"}}'))
        reject('duplicate-tensor',lambda d,m:(d/f2).write_bytes(tensorfile(ROWS1)))
        reject('wrong-role-shape',lambda d,m:(d/f2).write_bytes(tensorfile([(ROWS2[0][0],'BF16',[2,2],ROWS2[0][3])])) )
        reject('bad-payload-offset',lambda d,m:(d/f1).write_bytes((d/f1).read_bytes()+b'\0'))
        reject('fp8-tensor',lambda d,m:(d/f2).write_bytes(tensorfile([(ROWS2[0][0],'F8_E4M3',[4],b'1234')])))
        reject('int8-tensor',lambda d,m:(d/f2).write_bytes(tensorfile([(ROWS2[0][0],'I8',[4],b'1234')])))
        reject('unknown-arch',lambda d,m:patch(d,'config.json',lambda x:x.update(model_type='custom')))
        reject('wrong-heads',lambda d,m:patch(d,'config.json',lambda x:x.update(num_attention_heads=3)))
        reject('remote-code',lambda d,m:patch(d,'config.json',lambda x:x.update(auto_map={'AutoModel':'custom.Harmful'})))
        reject('trust-remote',lambda d,m:patch(d,'config.json',lambda x:x.update(trust_remote_code=True)))
        for quant in ('gptq','awq','bitsandbytes','fp8'):
            reject(quant,lambda d,m,q=quant:patch(d,'config.json',lambda x:x.update(quantization_config={'quant_method':q})))
        reject('token-duplicate-id',lambda d,m:patch(d,'tokenizer.json',lambda x:x['model']['vocab'].update(b=3)))
        reject('token-added-conflict',lambda d,m:patch(d,'tokenizer.json',lambda x:x['added_tokens'][0].update(content='wrong')))
        reject('token-out-of-range',lambda d,m:patch(d,'tokenizer.json',lambda x:x['model']['vocab'].update(a=99)))
        reject('tokenizer-custom',lambda d,m:patch(d,'tokenizer.json',lambda x:x['model'].update(type='custom')))
        reject('tokenizer-remote-code',lambda d,m:patch(d,'tokenizer.json',lambda x:x.update(pre_tokenizer={'type':'custom','auto_map':{'x':'remote'}})))
        reject('tokenizer-config-remote',lambda d,m:patch(d,'tokenizer_config.json',lambda x:x.update(auto_map={'AutoTokenizer':'custom.Remote'})))
        reject('duplicate-config-key',lambda d,m:(d/'config.json').write_bytes((d/'config.json').read_bytes().replace(b'"hidden_size":4',b'"hidden_size":4,"hidden_size":4')))
        actual=None
        if a.qwen:
            # Pin original publisher GGUF and HF config/tokenizer revision.
            from verify_gguf_defensive_admission import parse as parse_gguf
            qwen=a.qwen.resolve(strict=True);official=a.hf_metadata_dir.resolve(strict=True);assert sha(qwen)==QWEN_SHA
            for name,expected in HF_FILES.items():assert sha(official/name)==expected
            with qwen.open('rb') as f:
                _,ts,_,_,base_offset,_=parse_gguf(f.read(16*1024*1024));derived=[]
                for gguf_name,hf_name in [('blk.0.attn_norm.weight','model.layers.0.input_layernorm.weight'),('blk.0.ffn_norm.weight','model.layers.0.post_attention_layernorm.weight')]:
                    dims,code,rel=ts[gguf_name];assert dims==(896,) and code==0
                    f.seek(base_offset+rel);data=f.read(896*4);assert len(data)==896*4
                    derived.append((hf_name,'F32',[896],data))
            d=work/'publisher-derived';d.mkdir(mode=0o700)
            for name in HF_FILES:shutil.copyfile(official/name,d/name)
            (d/f1).write_bytes(tensorfile([derived[0]]));(d/f2).write_bytes(tensorfile([derived[1]]))
            write_json(d/ix,{'metadata':{'total_size':7168},'weight_map':{derived[0][0]:f1,derived[1][0]:f2}})
            m=work/'publisher-derived-manifest.json';manifest(d,m);o=run(d,m)
            assert o['architecture']=='Qwen2ForCausalLM' and o['config']['hidden_size']==896 and o['config']['declared_vocab_size']==151936
            assert o['tokenizer']['vocabulary_entries']==151643 and o['tokenizer']['added_tokens']==22 and o['tokenizer']['merge_count']==151387
            assert o['payload_bytes']==7168 and len(o['tensors'])==2 and not o['architecture_graph_complete_checked']
            for row,src in zip(o['tensors'],derived):assert (d/row['shard']).read_bytes()[row['absolute_offset']:row['absolute_offset']+row['bytes']]==src[3]
            assert sha(qwen)==QWEN_SHA and all(sha(official/name)==expected for name,expected in HF_FILES.items())
            actual={'hf_revision':HF_REV,'hf_metadata_sha256':HF_FILES,'original_qwen_gguf_sha256':QWEN_SHA,'derived_shards':2,'derived_tensor_count':2,'actual_publisher_hf_metadata':o['config'],'actual_tokenizer_structure':o['tokenizer'],'tensor_byte_sha256':[hashlib.sha256(x[3]).hexdigest() for x in derived],'not_complete_official_checkpoint':True}
        print(json.dumps({'schema':1,'synthetic_two_shard':{'tensor_count':positive['tensor_count'],'payload_bytes':positive['payload_bytes']},'refusals':refusals,'publisher_derived_fixture':actual,'all_bundles_unchanged':True,'conversion_performed':False,'generation_admitted':False},sort_keys=True))
if __name__=='__main__':main()
