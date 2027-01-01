# Explicit ordinary hybrid text and buffered output

The exact pinned LFM2.5-2.6B Q8_0 and Qwen2.5-0.5B Q8_0 candidates accept
one direct `--prompt "UTF-8 text"` (1–16384 bytes) **or** trailing raw
`--ids`. Other current backend/device/model/caps/context/arithmetic
restrictions are unchanged. Example (retain the remaining mandatory flags
from HYBRID-GENERATE.md):

```sh
altra generate --model /absolute/path/Qwen2.5-0.5B-Instruct-Q8_0.gguf \
 --sha256 ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e \
 --backend opencl --device gpu --hybrid-percent 25 --hybrid-placement resident \
 --ram-limit 2147483648 --vram-limit 268435456 --host-staging-limit 134217728 \
 --context 32 --max-tokens 4 --deadline 120000 --overlap true \
 --fallback refuse --mode scalar --prompt "Explain rain in one sentence."
```

Direct prompt defaults to text; raw IDs default to newline IDs. Explicit
`--output text|ids|json|jsonl` precedes trailing raw IDs. These are the
existing ordinary wire formats. File/stdin/chat/template/profile or
interactive hybrid input is **not** admitted. No implicit CPU fallback.

No-device and joint-memory checks happen before accessing model content or
building a tokenizer. If input text or text output needs a tokenizer,
256 MiB of conservative tokenizer workspace is charged to the declared
joint host cap before model admission (not a measured peak, not additive
device memory). Tokenizer metadata and payload are obtained from the same
retained exact-SHA mapped model; no path reopening or additional tokenizer
rebuild. The native CPU tokenizer's original BOS policy applies: LFM
explicit BOS, Qwen model policy. Invalid tokenization or prompt + requested
output exceeding explicit context refuses without stdout. No truncation.

Generated IDs are buffered. Text decoding skips special tokens and requires
valid UTF-8; invalid output refuses instead of silently returning IDs.
The complete payload is rendered before the final retained model SHA and
cancellation check; only then is it written. Receipt reports source type,
format, prompt count and reserved bytes, never prompt values.

The independent no-device inotify witness now covers both families'
text/ID/format controls and a Qwen cap that admits raw IDs but refuses
tokenizer workspace; ordinary CPU regression includes text, ID and JSON
output. These are **not** physical GPU qualification or speed proof.
Physical witness still requires actual identified laptop GPU, matched
scalar CPU vs hybrid outputs/full first-step state and all original
qualification requirements. Report tokenization overhead and cold/warm
latency separately rather than implying acceleration from these controls.
