#!/usr/bin/env bash
# Local, offline native build from the checked-out source. No installation or
# publishing; explicit output directory must not already exist.
set -euo pipefail
if [[ $# -lt 1 || $# -gt 2 ]]; then printf 'usage: %s <new-output-dir> [generic|optimized]\n' "$0" >&2; exit 2; fi
[[ "$(uname -s)" == Linux ]] || { printf 'Linux required\n' >&2; exit 2; }
case "$(uname -m)" in x86_64|aarch64) ;; *) printf 'Linux x86_64 or ARM64 required\n' >&2; exit 2 ;; esac
# Archive builds make the CPU contract explicit. Preserve the toolchain's
# current optimized default unless generic is requested; never claim older
# CPU qualification from an actual build on a newer processor.
profile="${2:-optimized}"
case "$profile" in
  generic) export BLOOD_CPU=generic ;;
  optimized) unset BLOOD_CPU ;;
  *) printf 'Expected generic or optimized CPU profile\n' >&2; exit 2 ;;
esac
export ALTRA_BUILD_CPU_PROFILE="$profile"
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
