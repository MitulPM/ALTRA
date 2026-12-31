#!/usr/bin/env python3
"""Exercise native help/argument rejection and the emitted real shell scripts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

p=argparse.ArgumentParser()
p.add_argument("binary",type=Path)
p.add_argument("model",type=Path)
a=p.parse_args()
binary=str(a.binary.resolve())
model=str(a.model.resolve())

def cli(*args,code=0):
    r=subprocess.run([binary,*args],capture_output=True,timeout=40)
    assert r.returncode==code,(args,r.returncode,r.stderr)
    return r

assert cli("-h").stdout==cli("--help").stdout==cli("help").stdout
assert cli("-V").stdout==cli("--version").stdout==cli("version").stdout
contract=json.loads(cli("cli-contract").stdout)
assert len(contract["commands"])==len({c["verb"] for c in contract["commands"]})
for row in contract["commands"]:
    verb=row["verb"]
    by_topic=cli("help",verb).stdout
    assert by_topic==cli(verb,"--help").stdout==cli("--help",verb).stdout
    assert all(("altra "+form).encode() in by_topic for form in row["forms"])
defaults=cli("generate","--help").stdout
assert b"scalar CPU, one thread" in defaults and b"context=prompt IDs+max-tokens" in defaults
assert b"Explicit flags override profile" in defaults and b"--ids must be last" in defaults
assert b"ALTRA_HTTP_TOKEN" in cli("serve-local","--help").stdout
assert b"idle TTL 100..600000" in cli("serve-local-catalog","--help").stdout

bad_cases=[
    (["unknown-test-command"],b"--help"),
    (["help","unknown-test-command"],b"--help"),
    (["completion","unsupported-shell"],b"bash|zsh"),
    (["doctor","--unknown"],b"--help"),
    (["doctor","--json","--model","--unknown"],b"--help"),
    (["catalog-generate","/must-not-read-catalog","alias","--unknown","yes","--ids","1"],b"Invalid catalog generation options"),
    (["model-info","--unknown"],b"--help"),
    (["verify-model","-x","0"*64],b"--help"),
    (["serve-local",model,"65536","1"],b"port"),
    (["serve-local",model,"0","0"],b"connection"),
    (["serve-local-catalog","/must-not-read","tiny","0","4","99","lazy"],b"TTL"),
    (["serve-local-catalog","/must-not-read","tiny","0","4","1000","bad"],b"lazy/startup"),
    (["generate","--model",model,"--bogus","yes","--ids","1"],b"Invalid generate option"),
    (["generate","--model","--bogus","--ids","1"],b"Invalid generate option"),
    (["generate","--model",model,"--model",model,"--ids","1"],b"duplicate"),
    (["generate","--model",model,"--ids","1","--threads","1"],b"--ids must be last"),
    (["generate","--config","/must-not-read-unknown-profile","--unknown","yes","--ids","1"],b"Invalid generate option"),
    (["generate","--model",model,"--max-tokens","0","--ids","1"],b"required model"),
]
for args, remedy in bad_cases:
    r=cli(*args,code=2)
    assert r.stdout==b"" and remedy in r.stderr,(args,r.stderr)
# Distinguish legitimate dash-leading prompt data from unknown options.
assert cli("tokenize-model",model,"--literal").stdout
# Actual default output equals explicit defaults, not merely help text.
ids=["1","9038","2501"]
base=cli("generate","--model",model,"--max-tokens","3","--ids",*ids).stdout
explicit=cli("generate","--model",model,"--max-tokens","3","--threads","1","--context","6","--mode","scalar","--ids",*ids).stdout
assert base==explicit==b"263\n931\n29892\n"
shells={}
with tempfile.TemporaryDirectory() as td:
    for shell in ("bash","zsh"):
        path=Path(td)/shell
        raw=cli("completion",shell).stdout
        assert raw==cli("--completion",shell).stdout
        path.write_bytes(raw)
        executable=shutil.which(shell)
        if executable is None:
            shells[shell]="not-installed"
            continue
        subprocess.run([executable,"-n",str(path)],check=True)
        if shell=="bash":
            command="""
source "$1"
complete -p altra >/dev/null
COMP_WORDS=(altra gene); COMP_CWORD=1; _altra_complete
[[ " ${COMPREPLY[*]} " == *" generate "* ]] || exit 1
COMP_WORDS=(altra generate --mo); COMP_CWORD=2; _altra_complete
[[ " ${COMPREPLY[*]} " == *" --mode "* ]] || exit 2
COMP_WORDS=(altra generate --mode q8); COMP_CWORD=3; _altra_complete
[[ " ${COMPREPLY[*]} " == *" q8zen4 "* ]] || exit 3
COMP_WORDS=(altra completion z); COMP_CWORD=2; _altra_complete
[[ " ${COMPREPLY[*]} " == *" zsh "* ]] || exit 4
COMP_WORDS=(altra doctor --j); COMP_CWORD=2; _altra_complete
[[ " ${COMPREPLY[*]} " == *" --json "* ]] || exit 5
"""
            subprocess.run([executable,"--noprofile","--norc","-c",command,"test",str(path)],check=True)
            shells[shell]="actual-generated-completion-function-calls-with-real-compgen"
        else:
            # zsh's compadd is only valid in an active completion widget.
            # Stub just that UI boundary to observe the actual callback args;
            # separately use native compinit and ascertain real registration.
            command="""
autoload -Uz compinit
compinit -D
source "$1"
[[ "${_comps[altra]}" == _altra_complete ]] || exit 1
compadd() { print -r -- "$*" }
_files() { : }
words=(altra gene); CURRENT=2
[[ " $(_altra_complete) " == *" generate "* ]] || exit 2
words=(altra generate --mode q8); CURRENT=4
[[ " $(_altra_complete) " == *" q8zen4 "* ]] || exit 3
words=(altra completion z); CURRENT=3
[[ " $(_altra_complete) " == *" zsh "* ]] || exit 4
"""
            subprocess.run([executable,"-f","-c",command,"test",str(path)],check=True)
            shells[shell]="actual-registration-and-callback-candidates; compadd UI boundary observed by stub"
assert shells["bash"].startswith("actual-")
print(json.dumps({"status":"passed","commands_with_equivalent_help_forms":len(contract["commands"]),
                  "native_invalid_cases":len(bad_cases),"default_output_equal":True,
                  "dash_leading_prompt_preserved":True,"shells":shells}))
