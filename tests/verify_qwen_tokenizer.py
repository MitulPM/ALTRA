#!/usr/bin/env python3
"""Compare pinned Qwen2 ordinary text against llama.cpp b13368, no chat claims."""
import argparse
import hashlib
import json
import pathlib
import subprocess

PARSER = argparse.ArgumentParser()
PARSER.add_argument("--altra", required=True)
PARSER.add_argument("--llama-tokenize", required=True)
PARSER.add_argument("--model", required=True)
PARSER.add_argument("--output", required=True)
ARGS = PARSER.parse_args()
SHA = "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
with open(ARGS.model, "rb") as fh:
    assert hashlib.file_digest(fh, "sha256").hexdigest() == SHA

def call(argv, input_bytes=None):
    return subprocess.run(argv, input=input_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)

cases = [
    "", "Hello 123", "hello, world!", "I'm I'M we're WE'RE I'll 'VE 'd", "'LL 'Re 'S 'T",
    "1234567890", " 123", "012.345,678", "١٢٣٤٥۶۷८९", "１２３４", "Ⅷ²³₄", "1e-10",
    "   leading", "trailing  ", "   ", "\t\r\n\t ", "a\r\n\t b", "!?\r\n", " x\n\t y",
    "a\x01b", "a\x04b", "\x1f\x7f", "a\xad\u200db", "a\u00a0b\u202fc",
    "a\u1680b\u2003c\u2028d\u2029e", "a\u0085b", "Cafe\u0301 café",
    "中文汉字，测试。", "日本語のテスト123", "ภาษาไทยทดสอบ", "नमस्ते दुनिया १२३",
    "مرحبًا بالعالم ١٢٣", "שלום עולם", "Привет мир", "한글 테스트", "Tiếng Việt",
    "😀🧑🏽‍💻🏳️‍🌈", "a\U0001f100b", "𠀀𐀀𐐷", "a\U0010ffffb", "\ue000\ufdd0",
    "a\u0378b", "𑁦𑁧𑁨", "a⓪b", "x—y… z", "fn main(){\n\tprintln!(\"ok\");\n}", 
    '{"a": true, "b": 123}', "https://example.org/a-b?x=1", "a\\n b\\t", 
    "a    1     b", "  \r\n   !", "a\n\n\n\t\t1", "r=42; # test",
]
records=[]
for prompt in cases:
    ref = [ARGS.llama_tokenize, "-m", ARGS.model, "--ids", "--no-bos", "--no-parse-special", "--no-escape"]
    # The reference CLI refuses an empty -p argument before tokenization.
    p = call(ref + (["-p", prompt] if prompt else ["--stdin"]), None if prompt else b"")
    row = {"prompt": prompt, "ref_exit": p.returncode}
    if p.returncode == 0:
        try:
            row["reference"] = json.loads(p.stdout)
        except ValueError:
            row["reference_error"] = p.stdout.decode(errors="replace")
    else:
        row["reference_error"] = p.stderr.decode(errors="replace")[-1000:]
    records.append(row)
native=call([ARGS.altra, "qwen-tokenize-batch", ARGS.model, "model", *cases])
lines=native.stdout.splitlines()
for i,row in enumerate(records):
    if i < len(lines):
        row["actual"]=json.loads(lines[i])
    row["exact"]= "reference" in row and row["reference"] == row.get("actual")
    if row["exact"] and i in (1, 3, 8, 15, 19, 27, 28, 36, 40, 46, 49, 50):
        dec=call([ARGS.altra,"qwen-detokenize",ARGS.model,"skip",*map(str,row["actual"])])
        row["roundtrip"]=dec.returncode==0 and dec.stdout==cases[i].encode("utf8")
special=[]
for literal in ("<|im_start|>", "<|im_end|>", "<|endoftext|>", "<tool_call>", "</tool_call>", "[PAD151665]", "<|"):
    p=call([ARGS.altra,"qwen-tokenize",ARGS.model,"model",literal])
    special.append({"literal":literal,"refused":p.returncode==2 and not p.stdout})
extra = {}
for mode in ("no-bos","bos"):
    p=call([ARGS.altra,"qwen-tokenize",ARGS.model,mode,"Hello 123"])
    ids = [int(v) for v in p.stdout.splitlines()] if p.returncode==0 else []
    extra[mode] = {"ids":ids,"exact":ids==([151643] if mode=="bos" else [])+records[1]["reference"]}
report={"model_sha256":SHA, "reference":"llama.cpp b13368 --ids --no-bos --no-parse-special --no-escape",
 "scope":"ordinary bounded text only; native text does not interpret special-marker or chat syntax",
 "batch_exit":native.returncode,"batch_stderr":native.stderr.decode(errors="replace"),"records":records,
 "special_refusal":special, "bos":extra}
pathlib.Path(ARGS.output).write_text(json.dumps(report,ensure_ascii=True,indent=2)+"\n")
print(f"{sum(r['exact'] for r in records)}/{len(records)} token-ID parity; "+ 
      f"{sum(r.get('roundtrip',False) for r in records)}/{sum('roundtrip' in r for r in records)} roundtrip; "+
      f"{sum(r['refused'] for r in special)}/{len(special)} special refusals; "+
      f"{sum(v['exact'] for v in extra.values())}/2 BOS policy")
assert native.returncode==0 and len(lines)==len(cases)
assert all(r["exact"] and r.get("roundtrip",True) for r in records)
assert all(r["refused"] for r in special)
assert all(v["exact"] for v in extra.values())
