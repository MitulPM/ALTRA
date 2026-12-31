# Explicit packed KV block32 experimental profile

`llama-kv-block-run`, `llama-kv-block-compare` and
`llama-kv-block-range` are restricted to the exact pinned Tiny CPU scalar
model. Separate K/V types include `kv-q8-block32` and
`kv-q4-block32`, plus existing F32/F16/BF16. Each 32-value block carries
an actual F32 scale and 32 or 16 packed quantized bytes. No F32 shadow
is retained; attention decodes only requested head segments, and exact
prefix copying preserves packed payload/scales. These are native KV
formats, not GGML weight encodings. The existing ordinary precision
parser does not silently admit them. Full 128-position native graph
and cache identity/continuation evidence is separate from lossy quality
comparisons against F32. The independent numeric oracle checks actual
bytes, scales and decoded values. Any changed argmax/free-running
generation is preserved as failure; no quality parity, GPU speed,
or physical RSS claim follows from payload reduction.
