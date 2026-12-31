#!/usr/bin/env python3
"""Exact official T5 tokenizer metadata + actual Google SentencePiece reference."""
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
import sentencepiece
PIN="d2acde0d8d71dd30a711834b07781b9c89feaac33fd332f60507699282740066"
SP="d60acb128cf7b7f2536e8f38a5b18a05535c9e14c7a355904270e15b0945ea86"
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(binary,config,model):
    assert digest(config)==PIN and digest(model)==SP and sentencepiece.__version__=="0.2.1"
    doc=json.loads(config.read_text());entries=doc["model"]["vocab"]
    assert doc["model"]["unk_id"]==2 and len(entries)==32100
    assert doc["normalizer"]["type"]=="Precompiled"
    assert doc["pre_tokenizer"]["pretokenizers"]==[{"type":"WhitespaceSplit"},{"type":"Metaspace","replacement":"▁","str_rep":"▁","add_prefix_space":True}]
    assert doc["post_processor"]["special_tokens"]["</s>"]["ids"]==[1]
    sp=sentencepiece.SentencePieceProcessor(model_file=str(model))
    assert sp.get_piece_size()==32000 and sp.unk_id()==2 and sp.eos_id()==1
    for i,(piece,score) in enumerate(entries[:32000]):
        assert sp.id_to_piece(i)==piece and sp.get_score(i)==score
    # Separately implement dynamic programming over the complete exact score
    # table, rather than accepting any native segmentation as its own oracle.
    vocab={piece:(i,s) for i,(piece,s) in enumerate(entries[3:32000],3)}
    minscore=min(s for _,s in vocab.values())
    def oracle_word(word):
        x="▁"+word;best=[None]*(len(x)+1);best[0]=(0.,[])
        for i in range(len(x)):
            if best[i] is None:continue
            score,ids=best[i]
            edges=[]
            for j in range(i+1,len(x)+1):
                v=vocab.get(x[i:j])
                if v is not None:edges.append((j,*v))
            if x[i:i+1] not in vocab:edges.append((i+1,2,minscore-10))
            for j,n,v in edges:
                candidate=score+v
                if best[j] is None or candidate>best[j][0]:best[j]=(candidate,ids+[n])
        fused=[]
        for n in best[-1][1]:
            if n!=2 or not fused or fused[-1]!=2:fused.append(n)
        return fused
    def oracle(text):
        # Exact scoped subset only: fullwidth ASCII and explicit whitespace.
        t="".join(chr(ord(c)-0xfee0) if 0xff01<=ord(c)<=0xff5e else c for c in text)
        return [i for w in t.split() for i in oracle_word(w)]
    cases=["Hello, world!","HELLO hello","Café déjà vu","résumé Straße","中文汉字","😀💻","a😀💻b","é","ＦＵＬＬ！","alpha-beta","A\u00a0B","A\u3000B","  hello\tworld\r\n","1234567890","the there their","unaffable","antidisestablishmentarianism","a-b_c","\t  ","","éÉ"]
    def call(text,policy="plain",path=config,sha=PIN,ok=True):
        p=subprocess.run([str(binary),"unigram-tokenize",str(path),sha,policy,text],capture_output=True,timeout=120)
        assert (p.returncode==0)==ok,(text,policy,p.returncode,p.stdout[:300],p.stderr[-500:])
        if not ok:assert not p.stdout;return
        return json.loads(p.stdout)
    rows=[]
    for text in cases:
        ref=sp.encode(text,out_type=int)
        expected=oracle(text)
        assert ref==expected,(text,ref,expected)
        a=call(text);b=call(text,"single")
        assert a["token_ids"]==ref,(text,a,ref)
        assert b["token_ids"]==ref+[1] and a["unknown_count"]==ref.count(2)
        assert not a["byte_fallback"] and not a["model_weights_loaded"] and not a["encoder_inference"]
        rows.append(dict(text=text,ids=ref,unknown_count=ref.count(2)))
    for text in ("Cafe\u0301","\u200d","你好\ufe0f","<extra_id_0>","</s>","<pad>","<unk>","\x01","مرحبا"):
        call(text,ok=False)
    call("hello",policy="auto",ok=False);call("hello",sha="0"*64,ok=False)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"altered.json";p.write_bytes(config.read_bytes()+b" ");call("hello",path=p,ok=False)
    return dict(schema=1,binary_sha256=digest(binary),tokenizer_json_sha256=PIN,sentencepiece_model_sha256=SP,reference_version=sentencepiece.__version__,official_piece_scores_matched=32000,actual_vectors=rows,exact_plain_and_single_vectors=len(rows)*2,refusals=12,byte_fallback=False,arbitrary_charsmap_or_encoder_inference=False)
if __name__=="__main__":print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
