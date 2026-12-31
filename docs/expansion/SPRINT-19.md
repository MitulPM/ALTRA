# Acceptance sprint 19 — metadata, exact auxiliary types and immutable plan

Base develop 8bdfc2f. All four hosted checks on that base passed after checksum-pinned SDK build-tool repair: native Linux x64 52935481969; ARM64 52935482004; Qwen2/Qwen3 52935481981; dependency inventory 52935481970. New native source check, 401/401 BLOOD tests, 46/46 independent tests and build SHA-256 55176ff58ac566f00258d838e4fcfb3ccdd024e099d65af42008bb0970453fc1.

Three whole requirements closed:
- C01-R2 exact typed metadata (13 wire codes; 72 independent synthetic queries across 3 version/byte-order combinations, nested arrays, integer extrema/IEEE raw bits and pagination). 30 negative refusals and 21 actual official Tiny/Qwen metadata fields with exact ranges.
- C02-R1 native scalar F32/F16/BF16 row execution, integer I8/I16/I32/I64 and F64 exact auxiliary row inspection on both byte orders. F64/integer ordinary inference explicitly refused, no silent lossy fallback. Eight exact integer extrema, four raw F64 bit cases, three scalar float row oracles, eleven negative cases. Synthetic files do not establish new model architecture support.
- C13-R3 immutable CPU plan receipts with exact model/executable/hardware/config identity, machine-readable allocation and reasons, live required-memory recheck, ordinary native generation exact parity after copying a receipt, 12 refusal cases. GPU and unsupported MoE plan placement explicit refuses, not a general driver qualification.

C24-R1 native diagnostic extension deliberately still partial until MoE hosted verification: real Tiny scalar and q8a plus official Qwen live active descriptor, exact executable SHA, runtime and CPU class, CPU-only driver/device status and configured request bounds. Existing six-route OpenAPI actual 32 request checks retained. CLI regression now covers 160 native verbs, 161 syntax forms, 20 stable workflows and 16 malformed argument cases; Bash/Zsh completion parity remains.

Current 26 accepted, 112 partial, 42 open. Original v8 plan/profile matrix unmodified. No physical GPU or broad platform/performance claims.
