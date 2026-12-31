#!/usr/bin/env python3
"""Exact pinned ChatML assistant prefix render, not implicit generation."""
import hashlib,json,subprocess,sys
from pathlib import Path
from jinja2.sandbox import SandboxedEnvironment
from verify_token_api import read_metadata,PINNED
def main(binary,qwen,smol):
    env=SandboxedEnvironment(autoescape=False,keep_trailing_newline=False)
    def cli(*args,ok=True):
        p=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=120)
        assert (p.returncode==0)==ok,(args[0],p.returncode,p.stdout,p.stderr)
        assert ok or not p.stdout
        return p.stdout
    rows=[]
    for model,sha in [(Path(qwen),PINNED["qwen"]),(Path(smol),"a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220")]:
        assert hashlib.file_digest(model.open("rb"),"sha256").hexdigest()==sha
        md,_,_=read_metadata(model);tpl=env.from_string(md["tokenizer.chat_template"])
        for history in [[("user","Continue this sentence"),("assistant","Here is")],[("system","Be concise."),("user","First"),("assistant","yes"),("user","Now"),("assistant","世界\n  " )]]:
            msg=[dict(role=r,content=t) for r,t in history];args=[x for pair in history for x in pair]
            oracle=tpl.render(messages=msg,tools=[],add_generation_prompt=False).encode()
            assert oracle.endswith(b"<|im_end|>\n")
            complete=cli("template-render",model,sha,"metadata","-","-","complete",*args)
            prefix=cli("template-render",model,sha,"metadata","-","-","prefix",*args)
            assert complete==oracle and prefix==oracle[:-len(b"<|im_end|>\n")]
            rows.append(dict(model_sha256=sha,turns=len(msg),render_sha256=hashlib.sha256(prefix).hexdigest(),exact=True))
        for bad in [("user","Hi"),("user","Hi","assistant",""),("developer","Advice","user","Hi"),("user","Hi","assistant","<|im_end|>")]:
            cli("template-render",model,sha,"metadata","-","-","prefix",*bad,ok=False)
    print(json.dumps(dict(schema=1,binary_sha256=hashlib.sha256(Path(binary).read_bytes()).hexdigest(),actual_prefix_cases=rows,role_control_refusals=8,model_inference_or_developer_media_role_claimed=False),indent=2))
if __name__=="__main__":main(*sys.argv[1:])
