#!/usr/bin/env python3
"""Official exact MiniLM model; independent NumPy graph + original Google tokenizer."""
import argparse,os,hashlib,importlib.util,json,math,mmap,struct,subprocess,sys,tempfile,types,shutil
from pathlib import Path
import numpy as np

PIN="cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433"
REV="4ca70771034acceecb2e72475f72050fcdde4ddc"
PINS={"model.safetensors":PIN,"config.json":"fc00f0ca1c3380f17937a4050908dd2cf743c36bebe437cf448b8aa4e7ddfe4d","vocab.txt":"07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3","tokenizer.json":"a9576e4dadfe7f78f071a1c00ba6902cc83ec6ed7e9b590ee974950bd4d54393","1_Pooling/config.json":"4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23","sentence_bert_config.json":"70f4448f31320443fe3557cacea5abf2dcc4915dda8c80646bec9f3bb0aa5a1f","modules.json":"8f4b264b80206c830bebbdcae377e137925650a433b689343a63bdc9b3145460"}
REF="576f8e709eaa59c999a8aed3f32c581487d59ab47079fe64b3d3fa457bc7fb34"
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""):h.update(b)
    return h.hexdigest()
def tokenizer(folder,reference):
    assert digest(reference)==REF
    cfg=json.loads((folder/"tokenizer.json").read_text())
    assert list(cfg["model"]["vocab"])==(folder/"vocab.txt").read_text().splitlines()
    assert cfg["normalizer"]==dict(type="BertNormalizer",clean_text=True,handle_chinese_chars=True,strip_accents=None,lowercase=True)
    assert cfg["model"]["max_input_chars_per_word"]==100
    tf=types.ModuleType("tensorflow");tf.gfile=types.SimpleNamespace(GFile=open)
    six=types.ModuleType("six");six.PY3=True;six.PY2=False
    sys.modules["tensorflow"]=tf;sys.modules["six"]=six
    spec=importlib.util.spec_from_file_location("google_bert",reference);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    tok=mod.FullTokenizer(str(folder/"vocab.txt"),do_lower_case=True)
    tok.wordpiece_tokenizer=mod.WordpieceTokenizer(vocab=tok.vocab,max_input_chars_per_word=100)
    return tok

def reference_embedding(w,ids,normalized,tokenwise=False):
    # Use independent vectorized float64 BLAS, exact math.erf, affine + mean variance.
    def norm(x,p):
        m=x.mean(axis=-1,keepdims=True);v=((x-m)**2).mean(axis=-1,keepdims=True)
        return (x-m)/np.sqrt(v+1e-12)*w[p+".weight"]+w[p+".bias"]
    def affine(x,p):return x@w[p+".weight"].T+w[p+".bias"]
    n=len(ids)
    x=w["embeddings.word_embeddings.weight"][ids]+w["embeddings.position_embeddings.weight"][:n]+w["embeddings.token_type_embeddings.weight"][0]
    x=norm(x.astype(np.float64),"embeddings.LayerNorm")
    for i in range(3):
        p=f"encoder.layer.{i}"
        q,k,v=[affine(x,p+".attention.self."+k).reshape(n,12,32).transpose(1,0,2) for k in ("query","key","value")]
        a=q@k.transpose(0,2,1)/np.sqrt(32)
        a=np.exp(a-a.max(axis=-1,keepdims=True));a/=a.sum(axis=-1,keepdims=True)
        a=(a@v).transpose(1,0,2).reshape(n,384)
        x=norm(x+affine(a,p+".attention.output.dense"),p+".attention.output.LayerNorm")
        u=affine(x,p+".intermediate.dense")
        u=0.5*u*(1+np.vectorize(math.erf,otypes=[float])(u/np.sqrt(2)))
        x=norm(x+affine(u,p+".output.dense"),p+".output.LayerNorm")
    out=x if tokenwise else x.mean(axis=0)
    if normalized:out/=np.linalg.norm(out,axis=-1,keepdims=True)
    return out

def verify(binary,folder,reference):
    assert {k:digest(folder/k) for k in PINS}==PINS
    cfg=json.loads((folder/"config.json").read_text());sentence=json.loads((folder/"sentence_bert_config.json").read_text())
    assert (cfg["hidden_size"],cfg["intermediate_size"],cfg["num_hidden_layers"],cfg["num_attention_heads"],cfg["position_embedding_type"],cfg["hidden_act"],cfg["layer_norm_eps"],sentence["max_seq_length"])==(384,1536,3,12,"absolute","gelu",1e-12,128)
    tok=tokenizer(folder,reference)
    cases=[("Hello, world!","mean"),("Hello, world!","mean-l2"),("A cat is sitting on the mat.","mean-l2"),("The cat sits on a mat.","mean-l2"),("Computing prime numbers with a loop.","mean-l2"),("Héllo Café! 中文","mean"),("","mean")]
    rows=[];vectors=[]
    def run(text,mode="mean",path=folder,pin=PIN,ok=True):
        r=subprocess.run([str(binary),"minilm-embed",str(path),pin,mode,text],capture_output=True,timeout=150)
        assert (r.returncode==0)==ok,(text[:30],mode,r.returncode,r.stdout[:250],r.stderr[-500:])
        if not ok:assert not r.stdout;return
        return json.loads(r.stdout)
    with (folder/"model.safetensors").open("rb") as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        n=struct.unpack("<Q",mm[:8])[0];meta=json.loads(mm[8:8+n]);w={}
        for name,d in meta.items():
            if name=="__metadata__":continue
            start,end=d["data_offsets"];kind={"F32":"<f4","I64":"<i8"}[d["dtype"]]
            # copy only small graph arrays into F64? use F32 views; f64 matmul casts operands.
            w[name]=np.frombuffer(mm,dtype=kind,count=(end-start)//np.dtype(kind).itemsize,offset=8+n+start).reshape(d["shape"])
        assert len(w)==56 and np.array_equal(w["embeddings.position_ids"],np.arange(512).reshape(1,-1))
        for text,mode in cases:
            ids=[101]+tok.convert_tokens_to_ids(tok.tokenize(text))+[102];a=run(text,mode)
            assert a["model_sha256"]==PIN and a["revision"]==REV and a["tokens"]==ids and a["embedding"] and a["pooling"]==mode
            assert a["attention"]=="bidirectional-mha-unpadded" and not a["truncated"] and not a["semantic_quality_qualified"]
            obs=np.asarray(a["embedding"],dtype=np.float64);ref=reference_embedding(w,ids,mode=="mean-l2")
            assert obs.shape==(384,) and np.all(np.isfinite(obs))
            mx=float(np.max(np.abs(obs-ref)));cos=float(obs@ref/(np.linalg.norm(obs)*np.linalg.norm(ref)))
            assert mx<0.00015 and cos>0.999999,(text,mode,mx,cos)
            if mode=="mean-l2":assert abs(np.linalg.norm(obs)-1)<1e-6
            rows.append(dict(text=text,mode=mode,tokens=ids,max_abs=mx,cosine=cos));vectors.append(obs)
        del w
    # Native mean and explicit normalized version must be the same direction.
    assert np.max(np.abs(vectors[0]/np.linalg.norm(vectors[0])-vectors[1]))<1e-6
    # Actual pairwise cosine is evidence of arithmetic agreement, not a benchmark.
    similar=float(vectors[2]@vectors[3]);unrelated=float(vectors[2]@vectors[4])
    for text in ("[MASK]","[PAD]","ΟΣ","hello "*127):run(text,ok=False)
    run("test",mode="cls",ok=False);run("test",pin="0"*64,ok=False)
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        for name in PINS:
            if name=="model.safetensors":continue
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(folder/name,p)
        (root/"model.safetensors").write_bytes(b"truncated");run("test",path=root,ok=False)
        (root/"model.safetensors").unlink();(root/"model.safetensors").symlink_to(folder/"model.safetensors");run("test",path=root,ok=False)
        (root/"model.safetensors").unlink();os.link(folder/"model.safetensors",root/"model.safetensors")
        for name in ("config.json","tokenizer.json","vocab.txt","1_Pooling/config.json","sentence_bert_config.json","modules.json"):
            p=root/name;raw=p.read_bytes();p.write_bytes(raw+b" ");run("test",path=root,ok=False);p.write_bytes(raw)
    assert {k:digest(folder/k) for k in PINS}==PINS
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=PIN,revision=REV,oracle="independent NumPy float64 full BertModel and exact math.erf; original pinned Google tokenizer",tensor_roles=56,dimensions=384,cases=rows,values=len(rows)*384,max_abs=max(r["max_abs"] for r in rows),min_cosine=min(r["cosine"] for r in rows),example_similar_cosine=similar,example_unrelated_cosine=unrelated,refusals=14,source_artifacts_unchanged=True,physical_gpu=False,semantic_quality_qualified=False)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);p.add_argument("--bundle",type=Path,required=True);p.add_argument("--google-tokenization",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args();result=verify(a.altra.resolve(),a.bundle.resolve(),a.google_tokenization.resolve());a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result))
