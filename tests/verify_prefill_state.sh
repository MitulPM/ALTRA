#!/usr/bin/env bash
# Independent actual model KV/logit equality witness, no production CLI additions.
set -euo pipefail
if [[ $# -ne 1 || "$1" != /* || ! -f "$1" ]]; then
  echo "usage: $0 /absolute/official-stories15M-q8_0.gguf" >&2
  exit 2
fi
model="$1"
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd -- "$here/.." && pwd)"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/altra-prefill-proof.XXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
cp -a "$root/src" "$tmp/src"
cp "$here/prefill_state_witness.blood" "$tmp/src/"
sed 's/entry: "altra.main"/entry: "altra.prefill_state_witness.main"/' "$root/package.blood" > "$tmp/package.blood"
grep -q 'entry: "altra.prefill_state_witness.main"' "$tmp/package.blood"
(cd -- "$tmp"; BLOOD_OFFLINE=1 blood build -o "$tmp/witness"; "$tmp/witness" "$model")
