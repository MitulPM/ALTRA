# Native exact dense LFM role audit

`lfm-role-audit <official LFM2.5 Q8_0> <trusted SHA>` compiles the actual
publisher-pinned graph (266 tensors) and reports all logical role shapes,
block geometry, first/last actual packed row and decoded F32 digests.
It distinguishes tied embedding/output, output/layer/head normalization,
attention, feed-forward and recurrent convolution/input/output projection.
Two independently coded native CPU decoder paths agree, and Q8 scale/payload
deinterleave/repack preserves each original packed byte. The independent
witness streams exact tensor subranges from the unchanged model and decodes
them using actual pinned upstream GGML. Sparse structurally valid negative
header controls are not full model proofs. No GPU, actual MoE/projector,
throughput, quality or general layout parity claims.
