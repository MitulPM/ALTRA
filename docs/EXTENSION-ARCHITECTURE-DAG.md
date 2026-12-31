# Explicit typed architecture graph intake (v1)

A bounded native dataflow extension on Linux x86-64, not an alias for an existing autoregressive decoder, a trained alternate architecture, an embedding-quality claim or arbitrary code/plugin execution. The architecture module declares actual operator topology over the exact official TinyStories Q8 model and fully validated existing tensor roles. It composes the existing native runtime primitives without another model implementation or heavyweight dependency. The graph is a non-autoregressive diagnostic token-head computation; its logits argmax is not a generated token or a semantic prediction.

The owner pins the declaration's SHA and exact running ALTRA build SHA. Example:

```text
ALTRA_ARCH_GRAPH_V1:tiny-token-head
namespace=research
id=branch_mixed
build_sha256=<exact executable SHA>
model_sha256=2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6
input=raw-ids-1..8-v1
node=e:lookup:ids
node=m:mean:e
node=n:rms:m
node=rn:rms:e
node=p:mean:rn
node=blend:mix:n:p
node=o:linear:blend
output=o
```

`altra extension-architecture-run <manifest> <manifest-sha> <pinned-Tiny-model> <ram-cap> <timeout-ms> <IDs...>`.

Only 1–8 raw IDs and 4–8 named topologically ordered nodes, exact one embedding lookup, and one output linear node are admitted. `lookup` gathers Q8 `token_embd.weight` rows; `mean` pools the batch in F64 then narrows F32; `rms` invokes the exact `output_norm.weight` and existing RMS primitive on vector or each row; `mix` averages two distinct prior 288-vectors; `linear` invokes the exact Q8 `output.weight` native scalar projection. Shapes are checked at compile/intake and actual execution. All nodes must reach the single output; unresolved, cyclic/forward, dead, duplicate or incompatible inputs are refused. No free-form tensor names, paths, URLs, dynamic libraries or executable declarations.

The fixed same-executable worker receives a minimal environment and an explicit bounded deadline/capture, reserves 16 MiB workspace and existing 256 MiB headroom, verifies full artifact and exact native graph role/shape preflight, and returns complete typed finite F32 payloads plus digests for every actual node. Parent validates strict counts/types/digests/argmax and before/after manifest, executable and model identity, and refuses any child failure without partial stdout or fallback. The process boundary isolates worker faults, not hostile arbitrary code or privileges. Raw input IDs are ordinary process arguments, and explicit full node vectors/logits on stdout are sensitive diagnostics; the runtime creates no request files.

`tests/verify_architecture_dag.py` predeclares three distinct graph topologies (pool-then-norm, norm-then-pool, and a real two-branch mix), independently decodes actual Q8 embedding/output tensors and F32 norm weights and compares every native node plus all 32,000 final logits using frozen tolerances and exact argmax. It checks actual full direct/isolated worker equality, exact cap, malformed/untrusted declarations, real observed worker kill and timeout, and exact subsequent replay. This is a bounded reusable graph intake vocabulary; generalized trained-model/architecture, arbitrary executables, optional operator SDK and other platforms remain separate qualification.
