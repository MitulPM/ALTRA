# Explicit system BLAS output-head projection

The native Linux x86-64 opt-in command

`altra tiny-blas-output <pinned-Tiny> <model-SHA> <system-BLAS-SHA> <RAM-cap-bytes> <steps:1..8> ids|audit <IDs...>`

uses the already installed Netlib reference CBLAS binary at the exact
canonical system path `/usr/lib/x86_64-linux-gnu/blas/libblas.so.3.12.1`
with reviewed SHA-256
`2b3fdbf8e9daa85ce62e449b9738cad4c8b50ba220342f51501c9ade19670895`
(505,696 bytes observed). No new library download, install, arbitrary path
or version substitution. Any other library binary, loader override or
missing system dependency refuses. The exact file is opened nofollow,
stream-hashed and checked, then loaded using its retained Linux FD; its
file identity and model mapping are rechecked until the final result.
The selected CBLAS API is the LP64 [Netlib CBLAS](https://www.netlib.org/blas/)
row-major no-transpose SGEMV. No physical/other-OS compatibility implied.

Only the actual pinned Tiny Q8 output weight matrix is privately
dequantized into 32,000 × 288 F32 values (36,864,000 bytes); the explicit
extra workspace reservation also includes the exact binary size
(37,369,696 bytes total additional). All native scalar transformer
layers, KV, RoPE, attention and final norm execute unchanged. Ordinary
explicit `ids` uses the actual CBLAS output projection instead of
also computing the native scalar head. The normal ALTRA commands
and their default arithmetic/dependency policy are unchanged.

`audit` measures the same real BLAS path plus native scalar output
projection on each actual final activation. Its finite predeclared
full-vocabulary max absolute logit error must be ≤0.002 and each argmax
must match. Independent test-only NumPy decoding and direct ctypes
CBLAS calls independently check all raw BLAS logits for every emitted
activation, and actual bounded native greedy IDs against ordinary
scalar generation. A failed quality audit is retained as failure
exit 2; ordinary explicit BLAS is an alternative arithmetic route, not
a general scalar-parity promise or automatic fallback. The command
claims no speedup, energy savings, general BLAS backend, Accelerate,
arbitrary library compatibility or GPU execution.

Local actual witness:
`python tests/verify_blas_output.py --binary <exact-build> --model <pinned-Tiny> --output <receipt>`.
Three frozen prompts, exact eight-token budget, explicit cap/one-byte-under
refusal, exact raw CBLAS outputs, numeric quality gate, exact ordinary
opt-in outputs and invalid library/model/control refusals. Proprietary
model paths and credentials are not emitted; test-only activations are
for the supplied public Tiny prompt. No BLAS runtime dependency for
ordinary ALTRA and no library redistribution.
