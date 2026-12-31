#!/usr/bin/env python3
"""Actual Qwen native terminal graph, controlling PTY, no remote or fake stream."""
import argparse, fcntl, hashlib, json, os, pty, re, select, subprocess, tempfile, termios, time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('qwen',type=Path);a=p.parse_args()
b=str(a.binary.resolve());m=str(a.qwen.resolve());sha='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert digest(m)==sha
system='请用中文回答。';prompt='你好';steps=4
with tempfile.TemporaryDirectory(prefix='altra-playground-private-') as cwd:
    env=dict(os.environ,HOME=cwd,XDG_CONFIG_HOME=cwd,XDG_CACHE_HOME=cwd,XDG_DATA_HOME=cwd,XDG_STATE_HOME=cwd)
    def call(*args,data=None,code=0):
        r=subprocess.run([b,*args],input=data,capture_output=True,timeout=180,cwd=cwd,env=env)
        assert r.returncode==code,(r.returncode,r.stdout,r.stderr[-2000:]);return r
    expected=call('qwen-chat',m,'128',str(steps),'q8zen4','system',system,'user',prompt).stdout
    expected.decode('utf-8');assert expected and any(c>127 for c in expected),expected
    ids=call('qwen-chat-tokenize',m,'generate','system',system,'user',prompt).stdout.splitlines()
    assert 0<len(ids)<=64
    base=[b,'interactive','qwen-chat',m,sha,'16','q8zen4','--history']
    master,slave=pty.openpty();attrs=termios.tcgetattr(slave);attrs[3]&=~termios.ECHO;termios.tcsetattr(slave,termios.TCSANOW,attrs)
    def controlling_terminal():
        os.setsid();fcntl.ioctl(0,termios.TIOCSCTTY,0);os.tcsetpgrp(0,os.getpgrp())
    proc=subprocess.Popen(base,stdin=slave,stdout=subprocess.PIPE,stderr=subprocess.PIPE,preexec_fn=controlling_terminal,cwd=cwd,env=env);os.close(slave)
    out=bytearray();err=bytearray()
    def wait_for(pred,timeout=150):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if pred():return
            for stream in select.select([proc.stdout,proc.stderr],[],[],.2)[0]:
                data=os.read(stream.fileno(),65536)
                if data:(out if stream is proc.stdout else err).extend(data)
            if proc.poll() is not None:break
        assert pred(),(proc.poll(),bytes(out),bytes(err)[-2500:])
    try:
        wait_for(lambda:b'altra>\n' in err)
        os.write(master,(f':system {system}\n:status\n{prompt}\n').encode())
        # Real generation must emit complete UTF-8 before a complete receipt.
        wait_for(lambda:bool(out))
        first_ns=time.monotonic_ns();assert b'turn-complete' not in err
        bytes(out).decode('utf-8')
        os.write(master,b'\x03') # real foreground PTY SIGINT, not mock callback
        wait_for(lambda:b'ALTRA stopped;' in err and bytes(out).endswith(b'\n'))
        stopped_ns=time.monotonic_ns();cancelled=bytes(out)
        seen=re.search(rb'committed_count=(\d+)',err);assert seen and 0<int(seen.group(1))<16,bytes(err)
        assert b'no history commit' in err and b'turn-complete' not in err
        # The cancelled prompt was never committed; new bounded settings apply
        # to exact pre-turn context, then regenerate replaces its retry.
        os.write(master,b':tokens 17\n:tokens 4\n:preset fast\n:regenerate\n')
        wait_for(lambda:err.count(b'ALTRA turn-complete')==1)
        wait_for(lambda:bytes(out).endswith(expected+b'\n'))
        assert bytes(out)==cancelled+expected+b'\n',(bytes(out),cancelled,expected)
        os.write(master,b':quit\n')
        tailout,tailerr=proc.communicate(timeout=10);out.extend(tailout);err.extend(tailerr)
        assert proc.returncode==0,(proc.returncode,bytes(err)[-2000:])
        assert b'settings-refused reason=token-bound' in err and b'settings-refused reason=pinned-q8zen4-mode' in err
        contexts=[int(x) for x in re.findall(rb'ALTRA context input=(\d+)',err)]
        assert contexts==[len(ids),len(ids)],contexts
        timing=re.search(rb'first_token_ns=(\d+) elapsed_ns=(\d+) total_tokens=(\d+) capacity=128',err)
        assert timing and 0<int(timing[1])<=int(timing[2]) and len(ids)<int(timing[3])<=len(ids)+steps,bytes(err)
        assert sha.encode() in err and b'model=qwen-chat' in err and system.encode() not in err and prompt.encode() not in err
    finally:
        os.close(master)
        if proc.poll() is None:proc.kill();proc.wait()
    common=['interactive','qwen-chat',m,sha,'4','q8zen4']
    wrong=call('interactive','qwen-chat',m,'0'*64,'4','q8zen4',data=b'Hi\n',code=2);assert not wrong.stdout
    over=call(*common,data=('x '*100+'\n').encode(),code=2);assert not over.stdout and b'no truncation' in over.stderr
    invalid=call(*common,data=b'<|im_start|>\n',code=2);assert not invalid.stdout and b'template-or-role' in invalid.stderr
    assert not list(Path(cwd).iterdir()),list(Path(cwd).iterdir())
    assert digest(m)==sha
    print(json.dumps({'status':'passed','binary_sha256':digest(b),'model_sha256':sha,'qwen_actual_utf8_terminal':True,'real_first_increment_before_completion':True,'actual_pty_ctrl_c':True,'cancelled_committed_tokens':int(seen.group(1)),'stop_latency_ns':stopped_ns-first_ns,'in_process_regenerate_exact_cli_text':True,'cancelled_history_not_committed':True,'prompt_context_counts':contexts,'actual_first_token_ns':int(timing[1]),'actual_turn_elapsed_ns':int(timing[2]),'actual_total_tokens':int(timing[3]),'bounded_settings_refused':True,'three_identity_context_role_refusals':True,'no_persistent_history':True,'original_unchanged':True},ensure_ascii=False))
