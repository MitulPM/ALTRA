#!/usr/bin/env bash
# Offline scaffold qualification; never edits engine registry or reports a supported extension.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
export BLOOD_OFFLINE=1
for k in family codec backend client; do
  python3 "$root/scripts/extension-scaffold.py" create "$k" "example-$k" "$work/$k"
  python3 "$root/scripts/extension-scaffold.py" validate "$work/$k"
  (
    cd "$work/$k"
    if [[ "$k" == client ]]; then
      python3 client.py
    else
      blood check --all-errors
      blood test --engine native
      blood build -o "$work/$k-bin"
      "$work/$k-bin"
    fi
  )
done
echo "Four generated unqualified templates verified offline (three native BLOOD, one independent client)"
