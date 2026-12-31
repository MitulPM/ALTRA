#!/usr/bin/env bash
# Development-only separate ABI library: v1 remains source/header/export stable.
set -euo pipefail
[[ $# == 1 ]] || { echo "usage: $0 <new-output-dir>" >&2; exit 2; }
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || { echo 'Linux x86-64 qualification only' >&2; exit 2; }
[[ "$(blood --version)" == 'blood 0.0.28 (#de7e0ab5, store vintage #b6a0044a)' ]] || { echo 'Pinned BLOOD compiler required' >&2; exit 2; }
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -- "$1"
out=$(realpath -- "$1")
mkdir -- "$out/include" "$out/lib" "$out/licenses"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
cp -R -- "$root/src" "$stage/"
rm -- "$stage/src/c_abi.blood"
cp -- "$root/sdk/native-v2/c_abi_v2.blood" "$stage/src/"
# This development build substitutes the separately versioned export set
# at staging time. No source or manifest in the v1 checkout is edited.
python3 - "$root/package.blood" "$stage/package.blood" "$stage/src/c_abi_v2.blood" <<'PY'
import re, sys
from pathlib import Path
source, output, module = map(Path, sys.argv[1:])
old = source.read_text()
names = re.findall(r'@export\("([a-z0-9_]+)"\)', module.read_text())
expected = {
  "abi_version", "model_open", "model_close", "context_open", "context_close",
  "context_position", "context_reset", "token_count", "tokenize", "detokenize",
  "generate", "capabilities", "sampler_open", "sampler_close", "sampler_reset",
  "sampler_config", "sequence_open", "sequence_close", "sequence_reset",
  "sequence_cancel", "sequence_position", "sequence_config", "sequence_generate", "sequence_generate_callback", "sequence_generate_batch", "encoder_open", "encoder_close", "encoder_config", "encoder_embed", "chat_template_open", "chat_template_close", "chat_template_config", "chat_template_count", "chat_template_render", "chat_template_metadata_bytes", "provider_open", "provider_close", "provider_config", "provider_describe", "provider_project"}
assert set(names)=={"altra_"+n+"_v2" for n in expected} and len(names)==len(expected)
new, count = re.subn(r', "altra_abi_version_v1".*?"altra_gguf_preflight_v1"', 
                     ', '+', '.join('"'+x+'"' for x in names), old)
assert count==1, "v1 package contract changed: explicit review required"
output.write_text(new)
PY
export BLOOD_OFFLINE=1
cd -- "$stage"
blood build --emit cdylib --rt-prefix altra_v2 --emit-header "$out/include/altra_abi_v2.h" -o "$out/lib/libaltra_v2.so"
cmp -- "$root/include/altra_abi_v2.h" "$out/include/altra_abi_v2.h" || { echo "v2 header drift" >&2; exit 1; }
cp -- "$root/LICENSE" "$root/NOTICE" "$root/docs/C-ABI-V2.md" "$out/"
install -m 0644 -- "$root/docs/licenses/llama.cpp-MIT.txt" "$root/docs/licenses/BLOOD-MIT.txt" "$root/docs/licenses/BLOOD-THIRD-PARTY-NOTICES.md" "$root/docs/licenses/BLOOD-UNICODE-LICENSE.txt" "$root/docs/licenses/Arm-Optimized-Routines-LICENSE.txt" "$out/licenses/"
(cd "$out"; sha256sum lib/libaltra_v2.so include/altra_abi_v2.h LICENSE NOTICE C-ABI-V2.md licenses/* > SHA256SUMS)
