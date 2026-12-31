"""Ordinary process-exit/restart test using pinned real models, no fake KV reuse."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

TINY = "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN = "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"


def sha(path):
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def run():
    binary, tiny, qwen = [Path(x).resolve() for x in sys.argv[1:4]]
    def invoke(*args, ok=True, exe=binary):
        p = subprocess.run([str(exe), *map(str, args)], capture_output=True, timeout=100, text=True)
        assert (p.returncode == 0) == ok, (args[0], p.returncode, p.stderr, p.stdout)
        return p.stdout
    rows = []
    with tempfile.TemporaryDirectory(prefix="altra-owner-session-") as d:
        root = Path(d)
        root.chmod(0o700)
        def private(name, text):
            path = root/name
            path.write_text(text)
            path.chmod(0o600)
            return path
        for name, model, digest, first_id, add_id, mode in [
            ("tiny", tiny, TINY, 1, 306, "scalar"),
            ("qwen", qwen, QWEN, 9707, 16, "q8zen4"),
        ]:
            a = private(f"{name}-first.ids",str(first_id)+"\n")
            b = private(f"{name}-extra.ids",str(add_id)+"\n")
            initial = root/f"{name}-first.altra-session"
            first = json.loads(invoke("private-session-start",initial,model,digest,a,3))
            first_sha = sha(initial)
            assert first["revision_sha256"] == first_sha
            assert first["recovered_history_tokens"] == 0
            assert first["prefill_computed_tokens"] == 1
            assert initial.stat().st_mode&0o777 == 0o600
            history = [first_id, *first["output_ids"]]
            assert initial.read_text().splitlines()[-1] == ",".join(map(str,history))
            independent = root/f"{name}-fresh.altra-session"
            fresh_input = private(f"{name}-combined.ids",",".join(map(str,[*history,add_id]))+"\n")
            fresh = json.loads(invoke("private-session-start",independent,model,digest,fresh_input,3))
            resumed = root/f"{name}-next.altra-session"
            second = json.loads(invoke("private-session-continue",initial,first_sha,resumed,model,digest,b,3))
            assert second["previous_revision_sha256"] == first_sha
            assert second["revision_sha256"] == sha(resumed)
            assert second["recovered_history_tokens"] == len(history)
            assert second["prefill_computed_tokens"] == len(history)+1
            assert second["kv_reused_tokens"] == 0
            assert second["output_ids"] == fresh["output_ids"]
            assert sha(initial) == first_sha
            denied = root/f"{name}-denied.altra-session"
            denied_count = 0
            def refuse(previous=initial, expected=first_sha, selected=model, selected_sha=digest, target=denied, inputfile=b, steps=3, exe=binary):
                nonlocal denied_count
                before = sha(target) if target.is_file() else None
                invoke("private-session-continue",previous,expected,target,selected,selected_sha,inputfile,steps,ok=False,exe=exe)
                assert (sha(target) if target.is_file() else None) == before
                denied_count += 1
            refuse(expected="0"*64)
            refuse(target=resumed)
            refuse(steps=17)
            refuse(selected_sha=QWEN if digest==TINY else TINY)
            public = private(f"{name}-public.ids","42")
            public.chmod(0o644)
            refuse(inputfile=public)
            tampered = private(f"{name}-corrupt.altra-session",initial.read_text().replace(first_sha,"a"*64)+"\n")
            refuse(previous=tampered)
            symlink = root/f"{name}-symlink.altra-session"
            symlink.symlink_to(initial)
            refuse(previous=symlink)
            # Previous bytes are valid, but owner directory identity is wrong.
            other=root/f"{name}-other"
            other.mkdir(mode=0o700)
            foreign=other/"previous.altra-session"
            foreign.write_bytes(initial.read_bytes())
            foreign.chmod(0o600)
            foreign_input=other/"extra.ids"
            foreign_input.write_text("42")
            foreign_input.chmod(0o600)
            refuse(previous=foreign, target=other/"new.altra-session", inputfile=foreign_input)
            if name=="tiny":
                changed=root/"changed-model.gguf"
                changed.write_bytes(model.read_bytes())
                with changed.open("r+b") as f:
                    f.seek(-1,2)
                    old=f.read(1)
                    f.seek(-1,2)
                    f.write(bytes([old[0]^1]))
                refuse(selected=changed)
                binary_copy=root/"changed-bin"
                binary_copy.write_bytes(binary.read_bytes()+b"x")
                binary_copy.chmod(0o700)
                refuse(exe=binary_copy)
            rows.append(dict(model=name,sha256=digest,initial_output=first["output_ids"],
                recovered_history_tokens=second["recovered_history_tokens"],
                prefill_computed_tokens=second["prefill_computed_tokens"],
                resumed_output=second["output_ids"],fresh_full_recompute_equal=True,
                private_mode=True,previous_revision_unchanged=True,cross_directory_refused=True,
                refusals=denied_count))
    evidence=dict(schema=1,binary_sha256=sha(binary),ordinary_process_restart=True,
        persisted_raw_token_history_explicit_only=True,kv_reuse_claimed=False,
        independent_requests=True,models=rows)
    print(json.dumps(evidence,indent=2))


if __name__=="__main__":
    run()
