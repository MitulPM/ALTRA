#!/usr/bin/env python3
"""Pinned original Google BERT WordPiece reference; no weights/TensorFlow."""
import hashlib,importlib.util,json,subprocess,sys,tempfile,types
from pathlib import Path
VOCAB="07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3"
CONFIG="ce64fce797c24f68df90b40a3f74f579b336a493db14bd583fd520ea0d8c9a98"
REF="576f8e709eaa59c999a8aed3f32c581487d59ab47079fe64b3d3fa457bc7fb34"
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(binary,vocab,config,reference):
    assert digest(vocab)==VOCAB and digest(config)==CONFIG and digest(reference)==REF
    cfg=json.loads(config.read_text());vocab_lines=vocab.read_text().splitlines()
    assert list(cfg["model"]["vocab"])==vocab_lines
    assert cfg["model"]["continuing_subword_prefix"]=="##" and cfg["model"]["max_input_chars_per_word"]==100 and cfg["model"]["unk_token"]=="[UNK]"
    assert cfg["normalizer"]==dict(type="BertNormalizer",clean_text=True,handle_chinese_chars=True,strip_accents=None,lowercase=True)
    # Execute exact published source; shims supply only Python version flag
    # and ordinary local GFile equivalent. No external TensorFlow framework.
    tf=types.ModuleType("tensorflow");tf.gfile=types.SimpleNamespace(GFile=open)
    six=types.ModuleType("six");six.PY3=True;six.PY2=False
    sys.modules["tensorflow"]=tf;sys.modules["six"]=six
    spec=importlib.util.spec_from_file_location("pinned_google_bert_tokenization",reference)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    tokenizer=mod.FullTokenizer(str(vocab),do_lower_case=True)
    # Original Google implementation defaults to 200; the pinned HF
    # artifact explicitly configures 100. Set reference constructor to
    # that observed value rather than compare incompatible defaults.
    tokenizer.wordpiece_tokenizer=mod.WordpieceTokenizer(vocab=tokenizer.vocab,max_input_chars_per_word=cfg["model"]["max_input_chars_per_word"])
    cases=["Hello, world!","UNAFFABLE","Héllo Café Cafe\u0301","A\u030a Å","中文汉字、日本語","한글 테스트","ภาษาไทย","نَمَسْتِه שלום","Привет мир","नमस्ते दुनिया","😀🧑🏽‍💻","x\t\r\ny  z\u00a0","a\x01b\u200dc","abc123 - $100.50","unaffableX", "x"*100,"x"*101,"","\uFFFD","a\u0378b","[cls]"]
    rows=[]
    def call(text,policy="plain",v=vocab,vs=VOCAB,c=config,cs=CONFIG,ok=True):
        r=subprocess.run([str(binary),"wordpiece-tokenize",str(v),vs,str(c),cs,policy,text],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(text[:40],policy,r.returncode,r.stdout[:300],r.stderr[-500:])
        if not ok:assert not r.stdout;return
        return json.loads(r.stdout)
    for text in cases:
        expected=tokenizer.convert_tokens_to_ids(tokenizer.tokenize(text))
        a=call(text);b=call(text,"single")
        assert a["token_ids"]==expected,(text,a,expected)
        assert b["token_ids"]==[101]+expected+[102]
        assert a["unknown_count"]==expected.count(100) and not a["model_weights_loaded"] and not a["encoder_inference"]
        rows.append(dict(text=text,ids=expected,unknown_count=expected.count(100)))
    for x in ("[CLS]","[SEP]","[MASK]","[PAD]","[UNK]","ΟΣ","hello\u302e"):
        call(x,ok=False)
    call("hello",policy="auto",ok=False);call("hello",vs="0"*64,ok=False)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"vocab";p.write_bytes(vocab.read_bytes()+b"\n");call("hello",v=p,ok=False)
        q=Path(d)/"config";q.write_bytes(config.read_bytes()+b" ");call("hello",c=q,ok=False)
    return dict(schema=1,binary_sha256=digest(binary),vocab_sha256=VOCAB,tokenizer_json_sha256=CONFIG,google_reference_sha256=REF,cases=rows,exact_plain_and_single_vectors=len(rows)*2,refusals=11,encoder_model_inference=False,generic_wordpiece_or_unigram_claimed=False)
if __name__=="__main__":print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
