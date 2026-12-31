#!/usr/bin/env python3
"""Pinned ChatML assistant prefix render, independent tokenizer, and actual explicit continuation."""
import hashlib,json,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
from jinja2.sandbox import SandboxedEnvironment
from verify_token_api import read_metadata,PINNED
def main(binary,qwen,smol,tokenizer,expected_binary_sha):
    assert hashlib.sha256(Path(binary).read_bytes()).hexdigest()==expected_binary_sha
    comparator_sha=hashlib.sha256(Path(tokenizer).read_bytes()).hexdigest()
    assert comparator_sha=="f3f045c777e3eb206689eb77ece93b2a0b1d0ad0cef7557a8ced62eb104bdf5b"
    comparator_version=subprocess.check_output([tokenizer,"--version"],stderr=subprocess.STDOUT).decode();assert "build 13368" in comparator_version and "7b923e60a" in comparator_version
    env=SandboxedEnvironment(autoescape=False,keep_trailing_newline=False)
    def cli(*args,ok=True):
        p=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=120)
        assert (p.returncode==0)==ok,(args[0],p.returncode,p.stdout,p.stderr)
        assert ok or not p.stdout
        return p.stdout
    rows=[];generation=[];negative_count=0
    for model,sha in [(Path(qwen),PINNED["qwen"]),(Path(smol),"a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220")]:
        assert hashlib.file_digest(model.open("rb"),"sha256").hexdigest()==sha
        md,_,_=read_metadata(model);tpl=env.from_string(md["tokenizer.chat_template"])
        token_types=[struct.unpack("<i",x)[0] for x in md["tokenizer.ggml.token_type"]]
        for history in [[("user","Continue this sentence"),("assistant","Here is")],[("system","Be concise."),("user","First"),("assistant","yes"),("user","Now"),("assistant","世界\n  " )]]:
            msg=[dict(role=r,content=t) for r,t in history];args=[x for pair in history for x in pair]
            oracle=tpl.render(messages=msg,tools=[],add_generation_prompt=False).encode()
            assert oracle.endswith(b"<|im_end|>\n")
            all_msg=history if sha!=PINNED["qwen"] or history[0][0]=="system" else [("system","You are Qwen, created by Alibaba Cloud. You are a helpful assistant."),*history]
            exact_branch="".join(f"<|im_start|>{role}\n{content}<|im_end|>\n" for role,content in all_msg).encode();assert exact_branch==oracle
            complete=cli("template-render",model,sha,"metadata","-","-","complete",*args)
            prefix=cli("template-render",model,sha,"metadata","-","-","prefix",*args)
            assert complete==oracle and prefix==oracle[:-len(b"<|im_end|>\n")]
            rows.append(dict(model_sha256=sha,turns=len(msg),render_sha256=hashlib.sha256(prefix).hexdigest(),exact=True))
            ref_ids=json.loads(subprocess.check_output([tokenizer,"-m",str(model),"--offline","--ids","--no-bos","--no-escape","-p",prefix.decode()],timeout=120))
            native_ids=list(map(int,cli("assistant-prefix-tokenize",model,sha,*args).split()))
            assert native_ids==ref_ids and len(native_ids)>0
            # Pinned model-specific delimiters; final assistant stays OPEN,
            # no appended end marker, newline, or extra assistant opener.
            eos=151645 if sha==PINNED["qwen"] else 2
            assert native_ids[-1]!=eos
            continued=list(map(int,cli("assistant-prefix-run",model,sha,256,3,"q8zen4",*args).split()))
            raw=list(map(int,cli("generate","--model",model,"--sha256",sha,"--context",256,"--max-tokens",3,"--threads",1,"--mode","q8zen4","--ids",*ref_ids).split()))
            assert continued==raw and 0<len(continued)<=3,(sha,continued,raw)
            assert all(x==eos or (0<=x<len(token_types) and token_types[x]==1 and (sha!=PINNED["qwen"] or x!=128247)) for x in continued)
            generation.append(dict(model_sha256=sha,turns=len(msg),oracle_ids=ref_ids,exact_prompt_ids=True,actual_continuation_ids=continued,raw_native_reference_equal=True,final_prefix_open=True))

        for bad in [("user","Hi"),("user","Hi","assistant",""),("developer","Advice","user","Hi"),("user","Hi","assistant","<|im_end|>")]:
            cli("template-render",model,sha,"metadata","-","-","prefix",*bad,ok=False)
            cli("assistant-prefix-tokenize",model,sha,*bad,ok=False)
            cli("assistant-prefix-run",model,sha,256,3,"q8zen4",*bad,ok=False);negative_count+=3

        good=("user","Continue this sentence","assistant","Here is")
        for args in [(model,"0"*64,256,3,"q8zen4",*good),(model,sha,1,3,"q8zen4",*good),(model,sha,256,17,"q8zen4",*good),(model,sha,256,3,"fast",*good)]:
            cli("assistant-prefix-run",*args,ok=False);negative_count+=1
        assert hashlib.file_digest(model.open("rb"),"sha256").hexdigest()==sha
    # A same-size change only in disposable Smol weights. Its authentic
    # tokenizer/header alone must not authorize generation or tokenization.
    with tempfile.TemporaryDirectory(prefix="assistant-prefix-mutated-") as root:
        original=Path(smol);bad=Path(root)/"changed.gguf";shutil.copyfile(original,bad)
        with bad.open("r+b") as f:f.seek(-1,2);v=f.read(1);f.seek(-1,2);f.write(bytes([v[0]^1]))
        cli("assistant-prefix-tokenize",bad,PINNED["smol"],"user","Hi","assistant","Here",ok=False)
        cli("assistant-prefix-run",bad,PINNED["smol"],256,3,"q8zen4","user","Hi","assistant","Here",ok=False);negative_count+=2
        assert hashlib.file_digest(original.open("rb"),"sha256").hexdigest()==PINNED["smol"]
    assert hashlib.sha256(Path(binary).read_bytes()).hexdigest()==expected_binary_sha
    print(json.dumps(dict(schema=2,binary_sha256=expected_binary_sha,comparator_sha256=comparator_sha,comparator_version=comparator_version,independent_plain_template_and_jinja_agree=True,actual_output_token_type_guard=True,actual_prefix_cases=rows,actual_generation_cases=generation,role_control_and_pin_refusals=negative_count,actual_exact_native_prefix_generation=True,external_generation_quality_parity_claimed=False,developer_media_role_claimed=False,tool_execution_claimed=False),indent=2))
if __name__=="__main__":main(*sys.argv[1:])
