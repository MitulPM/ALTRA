#!/usr/bin/env python3
"""Verify compiled capability registry and authenticated active model descriptors.

Run --model for a real local service; optionally --qwen and --moe independently
using the pinned official artifacts. No download, no prompt or credentials saved.
"""
import argparse
import hashlib
import platform
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

TINY_SHA = "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
QWEN_SHA = "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
MOE_SHA = "3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20"


def cli(binary, *args):
    return json.loads(subprocess.check_output([str(binary), *args], timeout=120))


def render(matrix):
    """Deterministic generated documentation (one row per evidence record)."""
    def safe(v):
        return str(v if v is not None else "—").replace("|", r"\|").replace("\n", " ")
    keys = ["id", "model", "artifact_sha256", "architecture", "quant", "tokenizer",
            "template", "target", "backend", "operation", "mode",
            "configured_context_limit", "status", "evidence", "limit"]
    lines = [
        "# ALTRA scoped support matrix",
        "", "<!-- Generated from the compiled `altra support-matrix` registry. Do not edit. -->",
        "", "Historical evidence only, not live hardware detection. Unknown combinations are unqualified.",
        "", "| " + " | ".join(keys) + " |",
        "| " + " | ".join(["---"] * len(keys)) + " |",
    ]
    lines.extend("| " + " | ".join(safe(row[k]) for k in keys) + " |" for row in matrix["records"])
    return "\n".join(lines) + "\n"


def service(binary, path, mode, ident, digest, backend, raw_mode, vocab, completion, prefill):
    token = secrets.token_hex(32)
    private = "private-diagnostics-" + secrets.token_hex(16)
    env = {**os.environ, "ALTRA_HTTP_TOKEN": token, "ALTRA_TEST_PRIVATE_SENTINEL": private}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen([str(binary), mode, str(path), "0", "4"], env=env,
                             stdout=log, stderr=log)
        try:
            end = time.monotonic() + 120
            port = None
            while time.monotonic() < end:
                if p.poll() is not None:
                    raise RuntimeError("service startup refused")
                log.seek(0)
                m = re.search(rb"127\.0\.0\.1:(\d+); bearer required", log.read())
                if m:
                    port = int(m.group(1))
                    break
                time.sleep(.05)
            assert port
            def get(route, auth=True):
                req = urllib.request.Request(f"http://127.0.0.1:{port}{route}",
                                               headers={"Authorization": "Bearer " + token} if auth else {})
                with opener.open(req, timeout=30) as r:
                    data = r.read()
                    assert token.encode() not in data and str(path).encode() not in data
                    assert private.encode() not in data and str(binary).encode() not in data
                    return json.loads(data)
            try:
                get("/altra/v1/capabilities", False)
                raise AssertionError("unauthenticated capability leaked")
            except urllib.error.HTTPError as e:
                assert e.code == 401
                e.close()
            cap = get("/altra/v1/capabilities")
            models = get("/altra/v1/models")["models"]
            health = get("/health")
            assert health["status"] == "ready" and health["workers"] == 1
            assert len(models) == 1
            model = models[0]
            assert (model["id"], model["sha256"], model["backend"], model["context"],
                    model["vocabulary"]) == (ident, digest, backend, 128, vocab)
            expected = {
                "scope": "active-validated-model", "model": ident, "artifact_sha256": digest,
                "backend": backend, "raw_arithmetic": raw_mode,
                "openai_completion_arithmetic": "cpu-scalar" if completion else None,
                "context": 128, "vocabulary": vocab, "workers": 1, "persistent_kv": False,
                "prefill_skip_nonterminal_logits": prefill, "max_prompt_tokens": 64,
                "max_new_tokens": 16, "inference_boundary_deadline_ms": 30000,
                "loopback_only": True, "authenticated": True, "network_fallback": False,
            }
            assert cap["active_configuration"] == expected
            diag = cap["diagnostics"]
            with binary.open("rb") as f:
                assert diag["build"]["sha256"] == hashlib.file_digest(f, "sha256").hexdigest()
            assert diag["build"]["bytes"] == binary.stat().st_size
            assert diag["status"] == "observed"
            assert diag["version"] == subprocess.check_output([str(binary), "--version"], text=True).strip()
            assert diag["runtime"]["implementation"] == "native-blood"
            assert diag["runtime"]["toolchain"] == "BLOOD-0.0.28"
            assert diag["accelerator"] == {"driver":"none-cpu-only", "device_id":None, "execution_active":False}
            assert diag["serving"] == {"max_connections":4,"read_deadline_ms":5000,"write_deadline_ms":5000,
                                       "idle_deadline_ms":60000,"inference_boundary_deadline_ms":30000}
            assert diag["cpu"]["scope"] == "observed-cpu-class-not-unique-host-id"
            assert all(diag["redaction"].values()) and diag["redaction"]["personal_host_ids"]
            if platform.system() == "Linux":
                assert diag["build_identity_scope"] == "process-executable-descriptor"
                stanza = Path("/proc/cpuinfo").read_text().split("\n\n", 1)[0]
                first = {line.split(":",1)[0].strip(): line.split(":",1)[1].strip()
                         for line in stanza.splitlines() if ":" in line}
                for key, field in (("vendor_id","vendor_id"), ("family","cpu family"), ("model","model"),
                                   ("stepping","stepping"),("arm_implementer","CPU implementer"),
                                   ("arm_part","CPU part"),("arm_variant","CPU variant"),("arm_revision","CPU revision")):
                    if field in first:
                        assert diag["cpu"][key] == first[field]
            assert diag["summary"]
            assert cap.get("openai_completions_subset", False) is completion
            assert cap["network_fallback"] is False
            assert p.wait(timeout=15) == 0
            return {**expected, "diagnostics":diag}
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--altra", type=Path, required=True)
    p.add_argument("--model", type=Path)
    p.add_argument("--qwen", type=Path)
    p.add_argument("--moe", type=Path)
    p.add_argument("--docs", type=Path, default=Path("docs/SUPPORT-MATRIX.md"))
    p.add_argument("--write-docs", action="store_true")
    a = p.parse_args()
    binary = a.altra.resolve()
    matrix = cli(binary, "support-matrix")
    cap = cli(binary, "--capabilities")
    assert cap == cli(binary, "capabilities")
    assert cap["support_matrix"] == matrix and cap["active_configuration"] is None
    assert matrix["runtime_availability_checked"] is False
    assert len({x["id"] for x in matrix["records"]}) == len(matrix["records"])
    assert matrix["unknown_combinations"] == "unqualified-refuse"
    expected = render(matrix)
    if a.write_docs:
        a.docs.write_text(expected, encoding="utf-8")
    assert a.docs.read_text(encoding="utf-8") == expected, "generated support docs stale"
    doctor = cli(binary, "doctor", "--json", *(["--model", str(a.model)] if a.model else []))
    assert doctor["effective_configuration"]["operation"] == "doctor-only"
    assert doctor["effective_configuration"]["active_context"] is None
    assert doctor["model"]["loaded"] is False
    with binary.open("rb") as f:
        assert doctor["build"]["sha256"] == hashlib.file_digest(f,"sha256").hexdigest()
    assert doctor["build"]["bytes"] == binary.stat().st_size
    assert str(binary) not in json.dumps(doctor)
    if a.model:
        assert doctor["model"]["artifact"]["sha256"] == TINY_SHA
        assert str(a.model) not in json.dumps(doctor)
    out = {"registry_records": len(matrix["records"]), "docs_current": True,
           "doctor_inactive": True, "active_configurations": []}
    if a.model:
        out["active_configurations"].append(service(binary, a.model, "serve-local",
            "tinystories-llama-reference", TINY_SHA, "cpu-scalar", "f32-scalar", 32000, True, False))
        # Explicit q8a is x86 only. Do not claim it elsewhere.
        if platform.machine() == "x86_64":
            out["active_configurations"].append(service(binary, a.model, "serve-local-q8a",
                "tinystories-llama-reference", TINY_SHA, "cpu-q8-activation", "q8-activation", 32000, True, True))
    if a.qwen:
        out["active_configurations"].append(service(binary, a.qwen, "serve-local-qwen",
            "qwen25-pinned-q8", QWEN_SHA, "cpu-qwen-q8zen4", "q8zen4", 151936, False, False))
    if a.moe:
        out["active_configurations"].append(service(binary, a.moe, "serve-local-moe-compat",
            "lfm2-moe-pinned-q8", MOE_SHA, "cpu-moe-compat", "explicit-compat", 65536, False, True))
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
