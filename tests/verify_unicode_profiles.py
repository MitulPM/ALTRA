#!/usr/bin/env python3
"""Actual pinned tokenizer corpora, comparator IDs, reversible bytes, negative UTF8."""
import hashlib,json,subprocess,sys,struct
from pathlib import Path
from verify_token_api import read_metadata,PINNED
PINNED={**PINNED,"coder":"e1a77721fa97d412f121878223eec81fb4ae6f271e18f922d746711f67b344d1"}
# Each line exercises a distinct script, normalization or fallback edge.
CASES=[
 ("cjk","中文汉字，日本語のテスト 한글 테스트"),
 ("devanagari","नमस्ते दुनिया १२३"),
 ("rtl","مرحبًا بالعالم ١٢٣ שלום עולם"),
 ("sea","ภาษาไทยทดสอบ Tiếng Việt"),
 ("cyrillic","Привет мир українська"),
 ("combining","Cafe\u0301 café A\u030a Å"),
 ("emoji","😀🧑🏽‍💻🏳️‍🌈"),
 ("supplementary","𠀀𐀀𐐷"),
 ("unassigned","a\u0378b\ue000\ufdd0"),
 ("numeric","١٢٣٤٥۶۷८९ １２３４ Ⅷ²³₄"),
 ("controls","a\x01b\x04c\x7f"),
 ("whitespace","\t\r\n\t a  b\u00a0c\u202fd\u2003e"),
 ("noncharacter","a\U0010ffffb"),
 ("sparse-high-plane","\U00040000\U00080000"),
 ("literal-backslashes","a\\n b\\t"),
 ("ascii","Hello, world!"),
]
def verify(binary,comparator,models):
    rows=[]
    def call(*a):
        return subprocess.run([str(a[0]),*map(str,a[1:])],capture_output=True,timeout=120)
    for kind,path in models:
        with path.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==PINNED[kind]
        meta,rev,_=read_metadata(path);tokens=meta["tokenizer.ggml.tokens"]
        types=[struct.unpack("<i",x)[0] for x in meta["tokenizer.ggml.token_type"]]
        bos=int.from_bytes(meta["tokenizer.ggml.bos_token_id"],"little")
        def native(text,policy="no-bos"):
            return call(binary,"tokenizer-special-policy",path,rev,"encode",policy,text)
        def decode(ids):
            if not ids:return b""
            r=call(binary,"tokenizer-special-policy",path,rev,"decode","skip",*ids)
            assert r.returncode==0,(kind,ids,r.stderr[-200:])
            return bytes.fromhex(json.loads(r.stdout)["result"]["bytes_hex"])
        # Independent byte alphabet, including actual sparse Smol entries.
        if kind=="tiny":
            byteids={i:tokens.index(f"<0x{i:02X}>") for i in range(256)}
        else:
            kept=set(range(33,127))|set(range(161,173))|set(range(174,256));n=0;byteids={}
            index={t:i for i,t in enumerate(tokens)}
            for b in range(256):
                if b in kept:s=chr(b)
                else:s=chr(256+n);n+=1
                if s in index:byteids[b]=index[s]
        def independent_decode(ids):
            inverse={v:k for k,v in byteids.items()}
            out=bytearray()
            if kind=="tiny":
                for i in ids:
                    if i in inverse:out.append(inverse[i])
                    elif types[i]==1:out.extend(tokens[i].replace("▁"," ").encode())
            else:
                kept=set(range(33,127))|set(range(161,173))|set(range(174,256));n=0;chars={}
                for b in range(256):
                    if b in kept:s=chr(b)
                    else:s=chr(256+n);n+=1
                    chars[s]=b
                for i in ids:
                    if types[i]==1:out.extend(chars[c] for c in tokens[i])
            return bytes(out)
        vectors=[]
        for label,text in CASES:
            ref=call(comparator,"-m",path,"--offline","--ids","--no-bos","--no-parse-special","--no-escape","-p",text)
            assert ref.returncode==0,(kind,label,ref.stderr[-500:])
            refids=json.loads(ref.stdout)
            native_result=native(text)
            expected_bytes=text.encode()
            # Tiny's established SentencePiece adds a leading space to nonempty text.
            target=b" "+expected_bytes if kind=="tiny" else expected_bytes
            refbytes=independent_decode(refids)
            if native_result.returncode!=0:
                # Smol's documented sparse byte alphabet may lose bytes in
                # comparator; ALTRA must refuse, never silently drop them.
                assert kind=="smol" and not native_result.stdout and refbytes!=target,(kind,label,native_result.stderr[-300:],refids)
                vectors.append(dict(case=label,lossy_reference_refused=True,reference_bytes_hex=refbytes.hex()));continue
            ids=json.loads(native_result.stdout)["result"]["token_ids"]
            assert ids==refids,(kind,label,ids,refids)
            decoded=decode(ids)
            assert decoded==refbytes==target,(kind,label,decoded.hex(),refbytes.hex(),target.hex())
            vectors.append(dict(case=label,id_count=len(ids),exact_reference_ids=True,exact_bytes=True))
        # Malformed byte streams must yield precise error without done. Raw
        # decoder still preserves bytes, even when no valid Unicode exists.
        malformed=0
        for payload,expected in ((b"\xe0\x80","invalid-utf8"),(b"\xed\xa0\x80","invalid-utf8"),(b"\x80","invalid-utf8"),(b"\xf0\x9f","incomplete-utf8")):
            if not all(b in byteids for b in payload):continue
            ids=[byteids[b] for b in payload]
            r=call(binary,"detokenize-stream",path,*ids)
            assert r.returncode!=0
            events=[json.loads(x) for x in r.stdout.splitlines()]
            assert events[-1]["event"]=="error" and events[-1]["code"]==expected
            assert not any(e["event"]=="done" for e in events)
            assert decode(ids)==payload;malformed+=1
        # Actual embedded NUL byte, reversible through raw byte IDs. Standard
        # process argv cannot represent NUL; do not pretend text argv can.
        assert decode([byteids[0]])==b"\0"
        rows.append(dict(profile=kind,model_sha256=PINNED[kind],tokenizer_revision=rev,vectors=vectors,malformed_utf8_refusals=malformed,raw_nul_exact=True))
    return dict(schema=1,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),profiles=rows,reference="llama.cpp b13368 no BOS/no parse special/no escape",exact_vectors=sum(v.get("exact_reference_ids",False) for row in rows for v in row["vectors"]),lossy_reference_refusals=sum(v.get("lossy_reference_refused",False) for row in rows for v in row["vectors"]),malformed_utf8_refusals=sum(row["malformed_utf8_refusals"] for row in rows),unsupported_generic_tokenizers_claimed=False)
if __name__=="__main__":print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]),[(n,Path(p)) for n,p in (x.split("=",1) for x in sys.argv[3:])]),indent=2))
