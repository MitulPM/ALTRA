#!/usr/bin/env python3
"""Independent reproducible intake verification; never downloads or executes upstream code."""
import argparse
import collections
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SOURCE = "7b923e60af99239b876f33c192b736623ab573cf"


def run(binary, *args, ok=True):
    r = subprocess.run([str(binary), *map(str, args)], capture_output=True, timeout=180)
    if ok and r.returncode:
        raise AssertionError((args[0], r.returncode, r.stderr[-1000:]))
    if not ok:
        assert r.returncode and not r.stdout, (args[0], r.returncode)
    return r.stdout


def get_json(binary, *args):
    return json.loads(run(binary, *args))


def load_manifest():
    return json.loads((ROOT / "docs/architecture-intake.json").read_text())


def historical(row):
    p = ROOT / row["historical_receipt"]
    expected = {tuple(c["input_ids"]): c["expected_ids"] for c in row["cases"]}
    counts = collections.Counter()
    if row["receipt_kind"] == "qwen-pairs":
        records = [json.loads(x) for x in p.read_text().splitlines() if x]
        assert len(records) % 2 == 0
        for reference, candidate in zip(records[::2], records[1::2]):
            ids = tuple(reference["ids"])
            assert ids in expected and reference["reference"] == expected[ids]
            assert candidate["exit"] == 0
            assert list(map(int, candidate["candidate"].splitlines())) == expected[ids]
            assert row["official_model"]["sha256"] in candidate["stderr"]
            counts[ids] += 1
        assert counts == {k: 2 for k in expected}
    else:
        doc = json.loads(p.read_text())
        assert doc["profile"]["model_sha256"] == row["official_model"]["sha256"]
        assert doc["profile"]["revision"] == row["official_model"]["revision"]
        assert doc["summary"]["quality_gate_passed"] is True
        cases = {x["id"]: tuple(x["prompt"]) for x in doc["profile"]["cases"]}
        assert set(cases.values()) == set(expected)
        for pair in doc["pairs"]:
            if pair["phase"] != "measured":
                continue
            ids = cases[pair["case_id"]]
            assert pair["altra"]["tokens"] == pair["llama"]["tokens"] == expected[ids]
            counts[ids] += 1
        assert counts == {k: 5 for k in expected}
    return sum(counts.values())


def validate(binary, manifest, sources=None):
    assert manifest["schema"] == 1 and manifest["automatic_admission"] is False
    assert manifest["unknown_architecture_policy"] == "refuse"
    catalog = {x["id"]: x for x in get_json(binary, "catalog-official")["models"]}
    matrix = {x["id"]: x for x in get_json(binary, "support-matrix")["records"]}
    upstream = json.loads((ROOT / "docs/upstream-inventory.json").read_text())["sources"][0]["previous"]
    assert upstream["commit"] == SOURCE and upstream["repository"] == "ggml-org/llama.cpp"
    ids, receipts = set(), {}
    for row in manifest["records"]:
        identity, s, art = row["id"], row["source"], row["official_model"]
        assert identity not in ids
        ids.add(identity)
        assert row["unknown_variant_policy"] == "refuse-unqualified"
        assert row["mode"] in ("q8zen4", "compat", "moe-compat") and row["context"] == 128
        assert s["commit"] == SOURCE and s["repo"] == upstream["repository"]
        assert s["path"] == "src/models/" + row["architecture"] + ".cpp"
        assert HEX40.fullmatch(s["blob_sha1"]) and upstream["records"][s["path"]]["git_object_sha"] == s["blob_sha1"]
        if sources:
            source = (sources / Path(s["path"]).name).read_bytes()
            assert hashlib.sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest() == s["blob_sha1"]
        assert all(catalog[identity][key] == val for key, val in art.items())
        assert HEX40.fullmatch(art["revision"]) and HEX64.fullmatch(art["sha256"])
        assert art["bytes"] > 0 and art["license"]
        evidence = matrix[row["registry_id"]]
        assert evidence["model"] == identity and evidence["artifact_sha256"] == art["sha256"]
        assert evidence["architecture"] == row["architecture"] and evidence["backend"] == "cpu"
        assert evidence["status"] == "verified-real-source-build"
        assert row["graph_review"] and len(row["cases"]) >= 2
        receipts[identity] = historical(row)
    assert ids == {"qwen25-05b-q8", "qwen3-06b-q8", "lfm25-dense-q8", "lfm2-moe-q8"}
    return receipts


def mutation_checks(binary, manifest):
    # Deliberate metadata/provenance/vector tampering must fail the intake gate.
    mutations = [
        ("unknown_variant_policy", "accept"), ("graph_review", ""), ("mode", "random"),
        ("official_model.sha256", "0" * 64), ("official_model.revision", "main"),
        ("source.blob_sha1", "0" * 40), ("cases.0.expected_ids", [1, 2, 3]),
    ]
    for path, value in mutations:
        candidate = copy.deepcopy(manifest)
        node = candidate["records"][0]
        parts = path.split(".")
        for key in parts[:-1]:
            node = node[int(key)] if isinstance(node, list) else node[key]
        node[parts[-1]] = value
        try:
            validate(binary, candidate)
        except AssertionError:
            continue
        raise AssertionError("mutated intake accepted: " + path)
    return len(mutations)


def generate_args(row, path, ids, expected_len, sha=None):
    if row["mode"] == "moe-compat":
        return ["moe-run-ids-compat", path, expected_len, *ids]
    return ["generate", "--model", path, "--sha256", sha or row["official_model"]["sha256"],
            "--context", row["context"], "--threads", 1, "--mode", row["mode"],
            "--max-tokens", expected_len, "--ids", *ids]


def replay(binary, row, path):
    art = row["official_model"]
    fp = get_json(binary, "verify-model", path, art["sha256"])
    assert fp["expected_match"] and fp["sha256"] == art["sha256"] and fp["bytes"] == art["bytes"]
    info = get_json(binary, "model-info", path)
    assert info["family_candidate"] == row["family_candidate"] and info["tensor_count"] == row["tensor_count"]
    for c in row["cases"]:
        out = run(binary, *generate_args(row, path, c["input_ids"], len(c["expected_ids"])))
        assert list(map(int, out.splitlines())) == c["expected_ids"]
    first = row["cases"][0]
    with path.open("rb") as f:
        header = f.read(16 * 1024 * 1024)
    # Mutate the exact GGUF architecture string value, not a filename.
    key = b"general.architecture"
    arch = row["architecture"].encode()
    needle = struct.pack("<Q", len(key)) + key + struct.pack("<IQ", 8, len(arch)) + arch
    assert header.count(needle) == 1
    replacement = needle[:-len(arch)] + b"x" * len(arch)
    with tempfile.TemporaryDirectory() as d:
        unknown = Path(d) / "unknown.gguf"
        with unknown.open("wb") as f:
            f.write(header.replace(needle, replacement))
            f.truncate(art["bytes"])
        unknown_info = get_json(binary, "model-info", unknown)
        assert unknown_info["family_candidate"] == "unsupported" and not unknown_info["runtime_validated"]
        run(binary, "generate", "--model", unknown, "--max-tokens", 1, "--ids", 1, ok=False)
        # A correct-looking header and same size are not authentic weights.
        lookalike = Path(d) / "same-shape.gguf"
        with lookalike.open("wb") as f:
            f.write(header)
            f.truncate(art["bytes"])
        run(binary, *generate_args(row, lookalike, first["input_ids"], len(first["expected_ids"])), ok=False)
    return {"model": row["id"], "sha256": art["sha256"], "exact_raw_cases":len(row["cases"]),
            "unknown_architecture_refused": True, "same_shape_nonofficial_digest_refused": True}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--altra", type=Path, required=True)
    p.add_argument("--model", action="append", default=[], metavar="CATALOG_ID=FILE")
    p.add_argument("--source-dir", type=Path, help="Optional local exact source blobs, read only")
    a = p.parse_args()
    manifest = load_manifest()
    binary = a.altra.resolve()
    historical_counts = validate(binary, manifest, a.source_dir)
    mutations = mutation_checks(binary, manifest)
    rows = {x["id"]:x for x in manifest["records"]}
    results = []
    seen = set()
    for arg in a.model:
        ident, sep, file = arg.partition("=")
        assert sep and ident in rows and ident not in seen
        seen.add(ident)
        results.append(replay(binary, rows[ident], Path(file)))
    print(json.dumps({"schema":1,"scope":manifest["scope"],"historical_exact_pairs":historical_counts,
                      "source_blob_bytes_verified_now":a.source_dir is not None, "manifest_mutation_refusals":mutations,
                      "actual_replayed":results,"not_replayed_now":sorted(set(rows)-seen)},sort_keys=True))

if __name__ == "__main__":
    main()
