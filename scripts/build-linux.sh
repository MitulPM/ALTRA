#!/usr/bin/env bash
# Local, offline native build from the checked-out source. No installation or
# publishing; explicit output directory must not already exist.
set -euo pipefail
if [[ $# != 1 ]]; then printf 'usage: %s <new-output-dir>\n' "$0" >&2; exit 2; fi
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || { printf 'Linux x86_64 required\n' >&2; exit 2; }
command -v blood >/dev/null
blood --version | grep -Eq '(^|[^0-9])0\.0\.28([^0-9]|$)' || { printf 'BLOOD 0.0.28 required\n' >&2; exit 2; }
mkdir -- "$1"
out="$(realpath -- "$1")"
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export BLOOD_OFFLINE=1
cd -- "$root"
blood check
blood test --engine native
blood build -o "$out/altra"
sha256sum "$out/altra" > "$out/binary.sha256"
bash scripts/package-linux.sh "$out/altra" "$out/package"
