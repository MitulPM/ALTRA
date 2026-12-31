#!/usr/bin/env python3
"""Independent, offline tokenizer CLI witness against official pinned GGUF bytes.

Reads metadata directly with Python's struct parser; no external tokenizer or
model inference package. Models are operator-provided and opened read-only.
"""
import argparse
import hashlib
import json
import pathlib
import struct
import subprocess

SCALAR = {0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
PINNED = {
    "tiny": "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6",
    "lfm": "1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9",
    "smol": "a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220",
    "qwen": "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e",
}


def read_metadata(path):
    with path.open("rb") as f:
        def read(n):
            assert 0 <= n <= 64*1024*1024
            b = f.read(n)
            assert len(b) == n
            return b
        def u32(): return struct.unpack("<I",read(4))[0]
        def u64(): return struct.unpack("<Q",read(8))[0]
        def string(): return read(u64()).decode("utf-8")
        def value(code, depth=0):
            assert depth <= 8
            if code in SCALAR: return read(SCALAR[code])
            if code == 8: return string()
            assert code == 9
            t,n = u32(),u64()
            assert n <= 4194304
            return [value(t,depth+1) for _ in range(n)]
        assert read(4) == b"GGUF"
        version, _tensor_count, n = u32(),u64(),u64()
        assert version in (2,3) and n < 262144
        digest = hashlib.sha256(b"ALTRA tokenizer metadata revision v1\x00"+struct.pack("<IB",version,0))
        fields={}
        for _ in range(n):
            key, code = string(),u32()
            start = f.tell()
            v = value(code)
            end = f.tell()
            if key.startswith("tokenizer."):
                f.seek(start); raw = read(end-start)
                kb=key.encode()
                digest.update(struct.pack("<Q",len(kb))+kb+struct.pack("<IQ",code,len(raw))+raw)
                fields[key]=v
        return fields,digest.hexdigest(),f.tell()


def verify(binary, kind, path):
    with path.open("rb") as f:
        identity=hashlib.file_digest(f,"sha256").hexdigest()
    assert identity == PINNED[kind]
    meta,revision,metadata_read=read_metadata(path)
    tokens=meta["tokenizer.ggml.tokens"]
    bos=struct.unpack("<I",meta["tokenizer.ggml.bos_token_id"])[0]
    eos=struct.unpack("<I",meta["tokenizer.ggml.eos_token_id"])[0]
    assert metadata_read < path.stat().st_size
    def run(verb,*args,ok=True):
        p=subprocess.run([str(binary),verb,str(path),*map(str,args)],capture_output=True,timeout=60)
        assert (p.returncode==0)==ok,(verb,p.returncode,p.stderr[:500],p.stdout[:500])
        return p.stdout
    info=json.loads(run("tokenizer-info"))
    assert info["tokenizer_revision_sha256"]==revision and info["vocab_size"]==len(tokens)
    assert info["bos_token_id"]==bos and info["eos_token_id"]==eos
    assert info["model_loaded"] is False and info["model_payload_verified"] is False
    assert info["tokenizer_metadata_admitted"] is True
    template=meta.get("tokenizer.chat_template")
    assert info["template_sha256"]==(hashlib.sha256(template.encode()).hexdigest() if template is not None else None)
    if kind=="tiny":
        byte_ids={i:tokens.index(f"<0x{i:02X}>") for i in range(256)}
    else:
        kept=[*range(33,127),*range(161,173),*range(174,256)]
        extra=0
        symbols=[]
        for b in range(256):
            if b in kept: symbols.append(chr(b))
            else: symbols.append(chr(256+extra)); extra+=1
        byte_ids={i:tokens.index(s) for i,s in enumerate(symbols) if s in tokens}
    # Deliberately construct each scalar from individual byte fallback ids;
    # token-by-token decoding cannot assume token UTF8 validity.
    text=" A\t\r\n€🙂é世界\u0301 "
    raw=text.encode()
    ids=[bos]+[byte_ids[b] for b in raw]+[eos]
    frames=[json.loads(x) for x in run("detokenize-stream",*ids).splitlines()]
    assert frames[-1]=={"schema":1,"event":"done","token_count":len(ids)}
    data=frames[:-1]
    assert [e["id"] for e in data]==ids
    assert [e["index"] for e in data]==list(range(len(ids)))
    assert bytes.fromhex("".join(e["bytes_hex"] for e in data))==raw
    assert "".join(e["text"] for e in data)==text
    assert run("detokenize",*ids)==raw
    assert any(e["bytes_hex"] and not e["text"] for e in data)
    invalid_cases=[(b"\xe0\x80","invalid-utf8"),(b"\xed\xa0\x80","invalid-utf8"),
                   (b"\x80","invalid-utf8"),(b"\xf0\x9f","incomplete-utf8")]
    for payload,code in invalid_cases:
        ids=[byte_ids[b] for b in payload]
        out=[json.loads(x) for x in run("detokenize-stream",*ids,ok=False).splitlines()]
        assert out[-1]["event"]=="error" and out[-1]["code"]==code
        assert not any(e["event"]=="done" for e in out)
        assert run("detokenize",*ids)==payload
    prompts=["Hello,  world!"," A\t\r\n€🙂é世界\u0301 ","", "𐐀 𝟙𝟚"]
    for p in prompts:
        ids=[int(x) for x in run("tokenize-model",p).splitlines()]
        assert int(run("token-count-model",p))==len(ids)
        if ids:
            frames=[json.loads(x) for x in run("detokenize-stream",*ids).splitlines()]
            assert frames[-1]["event"]=="done"
            assert bytes.fromhex("".join(e["bytes_hex"] for e in frames[:-1]))==run("detokenize",*ids)
    return {"family":kind,"model_sha256":identity,"tokenizer_revision_sha256":revision,
            "template_sha256":info["template_sha256"],"vocab_size":len(tokens),
            "metadata_bytes_independent_read":metadata_read,"file_bytes":path.stat().st_size,
            "split_utf8_exact":True,"raw_invalid_bytes_exact":len(invalid_cases),
            "invalid_utf8_refusal_cases":len(invalid_cases),"count_matches_tokenize_cases":len(prompts)}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--binary",required=True,type=pathlib.Path)
    p.add_argument("--tiny",type=pathlib.Path)
    p.add_argument("--lfm",type=pathlib.Path)
    p.add_argument("--smol",type=pathlib.Path)
    p.add_argument("--qwen",type=pathlib.Path)
    a=p.parse_args()
    models=[(k,getattr(a,k)) for k in PINNED if getattr(a,k)]
    assert models
    rows=[verify(a.binary.resolve(),k,path.resolve()) for k,path in models]
    print(json.dumps({"schema":1,"passed":True,"models":rows},indent=2))

if __name__=="__main__": main()
