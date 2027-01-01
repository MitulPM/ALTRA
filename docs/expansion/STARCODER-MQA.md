# Bounded BigCode MQA raw-ID profile

`starcoder-mqa-raw` executes the exact official `bigcode/tiny_starcoder_py`
F32 artifact at revision `8547527bef0bc927268c1653cce6948c5c242dd1`.
Publisher API LFS metadata was independently fetched before the full file,
then the complete local file was hashed. The pinned metadata is in
`docs/starcoder-mqa-official.json`.

The graph admits exactly 244 roles, 20 layers, width 768, 12 query heads,
one shared key/value head of width 64, and fused QKV rows `[896,768]`.
Biased pre-layer normalization uses epsilon 1e-5. Attention is causal and
scaled by 1/sqrt(64). Learned positions start at zero. Feed-forward width
is 3072 with tanh GELU. Final layer normalization feeds the shared token
embedding as the tied output head. All matrix orientations and biases
are checked against the exact safetensors header and complete file SHA.
The publisher config is admitted by exact SHA, including its dropout and
architecture fields. Dropout is inactive for inference.

The independent native BLOOD code uses ALTRA's existing F32 CPU matvec,
Safetensors parser, streaming descriptor SHA, no-follow file opens and
host memory admission. The full source is read into an immutable buffer,
hashed again, and retained while executing. Descriptor/path snapshots and
plain ancestor paths are checked before stdout publication. Allocation
requires the observed RAM upper bound to exceed file bytes plus 320 MiB.
A caller can cancel between projection rows. File mutation is refused
when detected. Inputs remain external and are never modified.

Only this exact publisher profile is admitted. Inputs are raw IDs in
[0,49152), with 1..8 prompt tokens and 1..4 predictions. Score mode takes
exactly one prediction. EOS is ID 0. Decode recomputes the full prefix,
so the largest executed prefix is 11 tokens. The model's learned position
table has 8192 rows but this command offers only the stated bounds.
No tokenizer, text interface, KV cache, sampling or GPU claim is included.
Each prediction returns final hidden states and all vocabulary logits as
F32 little-endian hex, plus the greedy ID. No registry/default routing
changes are made.

## Licensing

Weights remain external under the publisher's BigCode OpenRAIL-M terms.
The model card declares `license: bigcode-openrail-m`. The model download
is for local qualification. No weights, tokenizer assets, model Python
code or third-party implementation are included in this patch. The new
native implementation and NumPy witness are independently authored using
public metadata and the mathematical graph. The ALTRA Apache-2.0 license
continues to govern this code. Users must review and comply with the
publisher weight terms separately.

## Reproduce

Use official BLOOD 0.0.28, Linux x86-64 archive SHA-256
`6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b`,
as already pinned in repository workflows. A working Clang 16+ is needed.
NumPy is used only by the offline witness. Native runtime adds no dependency.
Confirm at least 1.5 GiB free storage and enough RAM before downloading.
Obtain the weights and config from the immutable publisher revision.

```sh
set -eu
D=$(mktemp -d)
U=https://huggingface.co/bigcode/tiny_starcoder_py/resolve/8547527bef0bc927268c1653cce6948c5c242dd1
curl -fsSL "$U/config.json" -o "$D/config.json"
curl -fsSL "$U/model.safetensors" -o "$D/model.safetensors"
echo "5961dd4e9a1f649c509cee1a4936cda489b165dc38b33127d39623a8f13490a5  $D/config.json" | sha256sum -c -
echo "15fa942f055b618d5ca6283f5c27278a475ff12e53dc704b9658ffd5160d4021  $D/model.safetensors" | sha256sum -c -
blood check
blood build -o "$D/altra"
OPENBLAS_NUM_THREADS=1 python3 tests/qualify_starcoder_mqa.py "$D/altra" "$D/model.safetensors" "$D/config.json" "$D/receipt.json"
"$D/altra" starcoder-mqa-raw "$D/model.safetensors" 15fa942f055b618d5ca6283f5c27278a475ff12e53dc704b9658ffd5160d4021 "$D/config.json" generate 3 1 100 42
```

The witness uses NumPy matrix multiplication, standard LayerNorm,
vectorized causal shared-K/V attention, tanh GELU and tied output scoring.
It independently inventories every role and checks every F32 weight is
finite. It exercises one-, three- and eight-token scoring and three-/four-
step greedy decoding, including raw-ID boundary values. Every hidden and
logit value is compared at absolute tolerance 0.003, rtol zero, and the
fixed raw target 100 is scored with full-vocabulary log-softmax. All greedy
IDs must match. The receipt starts unqualified and is updated only after
actual results. Synthetic or partial tensors cannot satisfy full SHA.

Integrated exact S79 final native binary independently repeated official full-model qualification, all 244 roles, ten exact greedy predictions, 491,520 full logit and47,616 hidden-state values, maximum error3.6239624e-5 and4.196167e-5 respectively (frozen .003), 18 refusals, source unchanged; [actual receipt](../evidence/starcoder-mqa-s79-local.json). No tokenizer/KV-cache/GPU claim.
