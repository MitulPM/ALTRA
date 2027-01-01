"""Actual ordinary CLI negative-path witness on a Linux no-GPU host.
No official model download, no software ICD masquerading as hardware.
"""
import argparse, ctypes, json, os, pathlib, subprocess, tempfile

PIN = "1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
QWEN = "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("binary", type=pathlib.Path)
    ap.add_argument("--receipt", type=pathlib.Path, required=True)
    args = ap.parse_args()
    binary = args.binary.resolve(strict=True)
    libc = ctypes.CDLL(None, use_errno=True)
    libc.inotify_init1.argtypes = [ctypes.c_int]
    libc.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    assert fd >= 0, "Linux inotify required"
    records = []
    try:
        with tempfile.TemporaryDirectory(prefix="altra-hybrid-refusal-") as td:
            model = pathlib.Path(td) / "disposable-counterfeit.gguf"
            # Sentinel is sparse exact size but deliberately not trusted weights.
            with model.open("wb") as f:
                f.truncate(2874779648)
            assert libc.inotify_add_watch(fd, os.fsencode(model), 0x20 | 0x1) >= 0 # OPEN | ACCESS
            base = [str(binary), "generate", "--model", str(model), "--sha256", PIN,
                    "--backend", "opencl", "--device", "gpu", "--hybrid-percent", "50",
                    "--hybrid-placement", "stream", "--ram-limit", str(6 * 1024**3),
                    "--vram-limit", str(128 * 1024**2), "--host-staging-limit", str(128 * 1024**2),
                    "--context", "4", "--max-tokens", "2", "--deadline", "120000",
                    "--overlap", "true", "--fallback", "refuse", "--mode", "scalar",
                    "--ids", "124894"]
            def change(flag, value):
                out = base.copy(); out[out.index(flag)+1] = value
                return out
            cases = [
                ("strict-no-gpu-stream", base, "no-driver-reported-GPU-before-model-open"),
                ("strict-no-gpu-resident", change("--hybrid-placement", "resident"), "no-driver-reported-GPU-before-model-open"),
                ("invalid-pin", change("--sha256", "0"*64), "explicit-hybrid-configuration"),
                ("no-automatic-cpu-fallback", change("--fallback", "cpu"), "explicit-hybrid-configuration"),
                ("not-hybrid-zero", change("--hybrid-percent", "0"), "explicit-hybrid-configuration"),
                ("not-hybrid-100", change("--hybrid-percent", "100"), "explicit-hybrid-configuration"),
                ("combined-host-cap", change("--ram-limit", str(64*1024**2)), "joint-ram-cap-before-model-open"),
                ("stream-staging-too-small", change("--host-staging-limit", str(32*1024**2)), "explicit-hybrid-configuration"),
                ("bad-token-id", change("--ids", "128000"), "explicit-hybrid-configuration"),
                ("oversized-context", change("--context", "129"), "explicit-hybrid-configuration"),
                ("duplicate-backend", base[:2]+["--backend","opencl"]+base[2:], "explicit-hybrid-configuration"),
            ]
            qwen = pathlib.Path(td) / "disposable-qwen-counterfeit.gguf"
            with qwen.open("wb") as f:
                f.truncate(675710816)
            assert libc.inotify_add_watch(fd, os.fsencode(qwen), 0x20 | 0x1) >= 0
            qbase = change("--model", str(qwen))
            qbase[qbase.index("--sha256")+1] = QWEN
            qbase[qbase.index("--ids")+1] = "151643"
            def qchange(flag, value):
                out = qbase.copy(); out[out.index(flag)+1] = value
                return out
            cases.extend([
                ("qwen-no-gpu-stream", qbase, "no-driver-reported-GPU-before-model-open"),
                ("qwen-no-gpu-resident", qchange("--hybrid-placement", "resident"), "no-driver-reported-GPU-before-model-open"),
                ("qwen-invalid-vocab", qchange("--ids", "151936"), "explicit-hybrid-configuration"),
                ("qwen-joint-host-cap", qchange("--ram-limit", str(64*1024**2)), "joint-ram-cap-before-model-open"),
                ("qwen-refuse-cpu-fallback", qchange("--fallback", "cpu"), "explicit-hybrid-configuration"),
                ("qwen-refuse-activation-requantization", qchange("--mode", "q8a"), "explicit-hybrid-configuration"),
                ("qwen-refuse-unpinned-sha", qchange("--sha256", "0"*64), "explicit-hybrid-configuration"),
            ])
            def text_command(command, prompt, output=None):
                out = command[:command.index("--ids")]
                out += ["--prompt", prompt]
                if output is not None:
                    out += ["--output", output]
                return out
            # Both exact model sizes remain counterfeit sparse sentinels.
            for name, command in (("lfm", base), ("qwen", qbase)):
                cases.extend([
                    (f"{name}-text-default-no-gpu", text_command(command, "Hello"), "no-driver-reported-GPU-before-model-open"),
                    (f"{name}-text-ids-no-gpu", text_command(command, "नमस्ते", "ids"), "no-driver-reported-GPU-before-model-open"),
                    (f"{name}-text-json-no-gpu", text_command(command, "Hello", "json"), "no-driver-reported-GPU-before-model-open"),
                    (f"{name}-raw-text-no-gpu", command[:command.index("--ids")]+["--output","text"]+command[command.index("--ids"):], "no-driver-reported-GPU-before-model-open"),
                    (f"{name}-reject-empty-text", text_command(command, ""), "explicit-hybrid-configuration"),
                    (f"{name}-reject-overlong-text", text_command(command, "x"*16385), "explicit-hybrid-configuration"),
                    (f"{name}-reject-mixed-input", text_command(command, "hello")+["--ids","1"], "explicit-hybrid-configuration"),
                    (f"{name}-reject-double-prompt", text_command(command, "first")+["--prompt","second"], "explicit-hybrid-configuration"),
                    (f"{name}-reject-format", text_command(command, "hello", "yaml"), "explicit-hybrid-configuration"),
                    (f"{name}-reject-double-format", text_command(command, "hello", "ids")+["--output","text"], "explicit-hybrid-configuration"),
                    (f"{name}-reject-prompt-file", command[:command.index("--ids")]+["--prompt-file",str(model)], "explicit-hybrid-configuration"),
                    (f"{name}-literal-option-text", text_command(command, "--backend", "jsonl"), "no-driver-reported-GPU-before-model-open"),
                ])
            # This explicit cap admits the same raw Qwen configuration but
            # is deliberately below its conservative tokenizer reservation.
            token_cap = 1400*1024**2
            raw_limited = qchange("--ram-limit", str(token_cap))
            cases.extend([
                ("qwen-raw-cap-admitted", raw_limited, "no-driver-reported-GPU-before-model-open"),
                ("qwen-tokenizer-cap-refused", text_command(raw_limited, "hello"), "joint-ram-cap-before-model-open"),
                ("qwen-output-tokenizer-cap-refused", raw_limited[:raw_limited.index("--ids")]+["--output","text"]+raw_limited[raw_limited.index("--ids"):], "joint-ram-cap-before-model-open"),
            ])
            for name, command, reason in cases:
                process = subprocess.run(command, capture_output=True, timeout=15)
                try:
                    accessed = os.read(fd, 65536)
                except BlockingIOError:
                    accessed = b""
                stderr = process.stderr.decode("utf-8", "replace")
                records.append(dict(case=name, code=process.returncode, stderr=stderr[:2048],
                                    exact_reason=reason in stderr, no_stdout=not process.stdout,
                                    inotify_open_access_events=len(accessed), physical_execution=False))
                args.receipt.write_text(json.dumps(dict(schema=1, cases=records, qualified=False), indent=2)+"\n")
                assert process.returncode == 2 and reason in stderr and not process.stdout and not accessed, records[-1]
    finally:
        os.close(fd)
    receipt = dict(schema=1, qualified=True, scope="negative workflow only; no GPU/UMA/speed qualification", cases=records)
    args.receipt.write_text(json.dumps(receipt, indent=2)+"\n")
    print(f"{len(records)} ordinary hybrid refusals, zero model open/access events")

if __name__ == "__main__":
    main()
