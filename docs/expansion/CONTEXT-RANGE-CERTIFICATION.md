# Context range and KV accuracy

`altra llama-context-range <model> <sha> <original|linear:2|linear:4> <K> <V> <lattice|execute> [IDs...]`

Lattice checks every model/engine geometry capacity, actual metadata and
native lazy-KV reservation without mapping weights or allocating payload.
Execute fills every requested position with explicit IDs and records actual
page payload bytes. Selected boundary positions compare real copied-prefix
continuation and uninterrupted complete K/V and next-logit bit hashes.
Wrong model, K/V dtype and RoPE identity and one excess-capacity token are
refused without mutation. The independent geometry witness covers all nine
Tiny K/V combinations, full original Tiny 128 and derived linear 256/512,
and Qwen F32 geometry to 8192 plus actual 33 positions when the exact model
is available. Qwen mixed F16/BF16 is explicitly refused due to previous
quality divergence. No physical RSS, semantic long-context quality or
full Qwen8192 actual execution is claimed.
