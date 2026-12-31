#!/usr/bin/env python3
"""Actual native CLI argv/file/stdin/raw token modes and independent terminal prompts."""
import argparse
import errno
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import tempfile
import termios
import time

def execute(binary, args, data=None, good=True):
    p=subprocess.run([str(binary), *map(str,args)],input=data,capture_output=True,timeout=120)
    if good:
        assert p.returncode == 0, (args[:2],p.returncode,p.stderr[-500:])
    else:
        assert p.returncode != 0 and not p.stdout, (args[:2],p.returncode,p.stdout)
    return p

def records(raw):
    rows=[json.loads(x) for x in raw.splitlines()]
    assert rows and rows[-1]["event"]=="done" and rows[-1]["generated_tokens"]==len(rows)-1
    assert [r["index"] for r in rows[:-1]]==list(range(len(rows)-1))
    assert all(r["schema"]==1 and r["event"]=="token" for r in rows[:-1])
    return [r["id"] for r in rows[:-1]]

def tty_prompt(binary, base, prompt, expected):
    master,slave=pty.openpty()
    attrs=termios.tcgetattr(slave)
    attrs[3] &= ~termios.ECHO
    termios.tcsetattr(slave,termios.TCSANOW,attrs)
    p=subprocess.Popen([str(binary),*map(str,base),"--output","jsonl","--interactive"],
                       stdin=slave,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    os.close(slave)
    try:
        startup=b""
        deadline=time.monotonic()+20
        while b"altra>" not in startup:
            ready,_,_=select.select([p.stderr],[],[],max(0,deadline-time.monotonic()))
            assert ready
            data=os.read(p.stderr.fileno(),4096)
            assert data
            startup+=data
        assert b"independent prompts" in startup
        os.write(master,prompt+b"\n")
        # Wait for first prompt result before sending the next command.
        out=b""
        deadline=time.monotonic()+120
        while b'"event":"done"' not in out:
            ready,_,_=select.select([p.stdout],[],[],max(0,deadline-time.monotonic()))
            assert ready
            part=os.read(p.stdout.fileno(),4096)
            assert part
            out+=part
        assert records(out)==expected
        os.write(master,b":quit\n")
        rest,logs=p.communicate(timeout=20)
        assert p.returncode==0 and not rest and b"altra>" in logs
    finally:
        os.close(master)
        if p.poll() is None:p.kill();p.wait()

def verify(binary,model,mode):
    base=["generate","--model",model,"--context","128","--max-tokens","2","--mode",mode]
    prompt=b"Hello"
    ids=execute(binary,["tokenize-model",model,prompt.decode()]).stdout
    raw_ids=ids.decode().split()
    legacy=execute(binary,[*base,"--ids",*raw_ids]).stdout
    expected=list(map(int,legacy.split()))
    assert expected
    with tempfile.TemporaryDirectory() as d:
        d=Path(d); text=d/"prompt.txt"; text.write_bytes(prompt)
        raw=d/"ids.txt"; raw.write_bytes(ids)
        for args,data in [(["--prompt",prompt.decode()],None),(["--prompt-file",text],None),(["--stdin"],prompt),
                          (["--ids-file",raw],None),(["--ids-stdin"],ids),(["--ids",*raw_ids],None)]:
            j=execute(binary,[*base,"--output","json",*args],data)
            result=json.loads(j.stdout)
            assert result["token_ids"]==expected and result["schema"]==1 and result["finish_reason"] in ("eos","length")
            j=execute(binary,[*base,"--output","jsonl",*args],data)
            assert records(j.stdout)==expected
        decoded=execute(binary,["detokenize",model,*map(str,expected)]).stdout
        decoded.decode("utf-8")
        actual=execute(binary,[*base,"--prompt",prompt.decode()]).stdout
        assert actual==decoded+b"\n"
        actual=execute(binary,[*base,"--output","text","--ids",*raw_ids]).stdout
        assert actual==decoded+b"\n"
        for args,data in [(["--stdin"],b""),(["--stdin"],b"\xff"),(["--stdin"],b"x"*65537),
                          (["--ids-stdin"],b"1 x"),(["--output","yaml","--ids","1"],None),
                          (["--prompt","Hello","--stdin"],b"other"),(["--ids","262144"],None)]:
            execute(binary,[*base,*args],data,good=False)
        text.write_bytes(b"x"*65537)
        execute(binary,[*base,"--prompt-file",text],good=False)
        text.write_bytes(b"\xff")
        execute(binary,[*base,"--prompt-file",text],good=False)
        execute(binary,[*base,"--prompt-file",d],good=False)
        link=d/"link";link.symlink_to(text)
        execute(binary,[*base,"--prompt-file",link],good=False)
        # Script mode interactive accepts independent redirected lines.
        script=execute(binary,[*base,"--output","jsonl","--interactive"],prompt+b"\n"+prompt+b"\n:quit\n")
        lines=script.stdout.splitlines(keepends=True)
        assert len(lines)==2*(len(expected)+1)
        assert records(b"".join(lines[:len(expected)+1]))==expected
        assert records(b"".join(lines[len(expected)+1:]))==expected
        assert b"altra>" in script.stderr and b"altra>" not in script.stdout
        tty_prompt(binary,base,prompt,expected)
    return {"mode":mode,"expected_tokens":expected,"six_input_modes_two_structured_formats":12,
            "text_output_paths":2,"negative_paths":11,"interactive_pipe_turns":2,"interactive_pty_turns":1}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--altra",type=Path,required=True)
    p.add_argument("--tiny",type=Path)
    p.add_argument("--qwen",type=Path)
    a=p.parse_args()
    assert a.tiny or a.qwen
    results=[]
    if a.tiny:results.append(verify(a.altra.resolve(),a.tiny.resolve(),"scalar"))
    if a.qwen:results.append(verify(a.altra.resolve(),a.qwen.resolve(),"q8zen4"))
    print(json.dumps({"status":"passed","models":results}))
