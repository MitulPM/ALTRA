# Whisper-tiny bounded encoder qualification

`whisper-encoder` executes both convolution layers and all four encoder
Transformer blocks using the exact official `openai/whisper-tiny` F32
checkpoint. It consumes the existing 960000-byte band-major [80,3000]
F32 little-endian feature artifact with an explicit SHA-256 and emits a
new [N,384] F32 little-endian auxiliary artifact. N is explicitly 1..32.

## Position scope and held work

The convolution outputs equal the first N positions of the full official
convolution frontend, including left zero padding, stride two and all
required right-neighbor frames. Positional rows 0..N-1 are read from the
publisher checkpoint. All four bidirectional attention blocks operate on
these N positions. Thus the attention domain is cropped before block 0.
This output differs from the first N rows of a full 1500-position encoder
because omitted positions would participate in bidirectional attention.
The official OpenAI and standard Transformers entry points assert a full
fixed input shape. This command explicitly qualifies the same encoder
operators over the stated prefix attention domain. It does not qualify
those unchanged entry points or full 30-second encoding.

The purpose is actual weight-backed bounded encoder arithmetic. Decoder,
language/task tokens, transcript text, ASR accuracy, streaming, GPU and
full 1500-position execution remain held. No default model routing changes
are made. Complete numerical output is preserved by the offline witness.

## Exact graph and source identity

The full 151061672-byte publisher safetensors file has SHA-256
`7ebd0e69e78190ffe1438491fa05cc1f5c1aa3a4c4db3bc1723adbb551ea2395` at
revision `169d4a4341b33bc18d8881c4b69c2e104e1cc0af`. Its 19112-byte header
has SHA-256 `e348ef5fbec44e1f2cb8db08a7b5545757a6153bf6d0d230cdae04931239f4f2`.
The exact config SHA is
`ffdccec4f3211f4c63310f2b7098f309fe70f3952cedc5e4d11e43f5b2379b98`.
Publisher API metadata was checked before downloading and then the complete
local file digest independently matched. `docs/whisper-encoder-official.json`
records the sources and license attribution.

The checkpoint has 167 F32 roles including 67 encoder roles. Exact header
identity and file SHA fix the entire inventory. The graph additionally
validates every active encoder role name, dtype and shape. Dimensions are
80 mel bins, width 384, four blocks, six attention heads, width 64 per head,
and FFN width 1536. Conv1 is [384,80,3] with stride1/padding1. Conv2 is
[384,384,3] with stride2/padding1. Query/value/output projections have bias.
Key projections have no bias. Both block norms precede their sublayer,
with epsilon 1e-5. Attention is noncausal with scale 1/sqrt(64). Exact-form
GELU uses ALTRA's existing erf approximation, qualified here against Python
math.erf. Final encoder normalization follows all blocks. Dropout is inactive.

## Input and publication boundaries

Paths must be absolute local paths with plain ancestors. Verified bounded
reads reject links, nonregular files, wrong sizes and SHA mismatches.
Every feature element, including unused later frames, must be finite with
absolute value at most 100. Complete model bytes are verified and retained
in an immutable buffer. Input/path snapshots are rechecked before output
publication. No-overwrite publication uses the existing private temporary
file, persisted digest and link transaction. A late sync error can leave
a complete output, as documented for existing auxiliary artifacts.
Observed RAM upper bound must exceed model bytes plus 320 MiB. Cancellation
is checked between projection input rows. No subprocess, remote media,
model Python code, runtime package dependency or weight bundling is added.

## Reproduce

Use the repository's pinned official BLOOD 0.0.28 Linux x86-64 archive SHA
`6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b` and Clang16+.
The offline witness requires NumPy, with no Torch or SciPy. Weights and
config retain their publisher Apache-2.0 terms. The independently authored
native implementation remains ALTRA Apache-2.0. OpenAI Whisper source
at commit `31243bad24cc746f07d4c8bfdd2d974872cb1803` is MIT and was
reviewed for encoder equations. No upstream implementation code is vendored.

```sh
set -eu
D=$(mktemp -d)
U=https://huggingface.co/openai/whisper-tiny/resolve/169d4a4341b33bc18d8881c4b69c2e104e1cc0af
curl -fsSL "$U/config.json" -o "$D/config.json"
curl -fsSL "$U/model.safetensors" -o "$D/model.safetensors"
curl -fsSL https://raw.githubusercontent.com/openai/whisper/31243bad24cc746f07d4c8bfdd2d974872cb1803/whisper/assets/mel_filters.npz -o "$D/mel_filters.npz"
echo "7450ae70723a5ef9d341e3cee628c7cb0177f36ce42c44b7ed2bf3325f0f6d4c  $D/mel_filters.npz" | sha256sum -c -
python3 -c 'import numpy as np,sys; np.load(sys.argv[1],allow_pickle=False)["mel_80"].astype("<f4").tofile(sys.argv[2])' "$D/mel_filters.npz" "$D/mel80.f32le"
blood check
blood build -o "$D/altra"
OPENBLAS_NUM_THREADS=1 python3 tests/qualify_whisper_encoder.py "$D/altra" "$D/model.safetensors" "$D/config.json" "$D/mel80.f32le" "$D/receipt.json"
```

The witness verifies all identities before execution. It independently
computes the full 3000-frame convolutions with NumPy sliding windows and
matrix multiplication, then crops the attention domain. It checks every
output element at absolute tolerance 0.001, rtol zero. Cases cover N=1,8,16,32,
silence, deterministic noise, convolution boundary/halo impulses and a
native Mel artifact from a generated 440 Hz PCM16 tone. The receipt begins
unqualified. Its `.vectors.npz` companion preserves all native/reference
vectors. Refusals cover malformed bounds, wrong identities, symlinks,
FIFO, wrong-sized/nonfinite/out-of-range features, counterfeit weights,
invalid destination suffix, overwrite and output-link attempts.

Integrated exact S80 native candidate independently repeated six full bounded encoder cases (90 total positions, 34,560 F32 outputs), all 67 active roles, 21 clean refusals, unchanged official model/config. Max error .0009050369 (32-position silence), within unchanged .001 threshold; every other case under 2.6e-5. Raw compressed native/reference vectors SHA1c741540efb25324e854aa5a8d2b8dfe4f067a72a2959bcb1381d3220dd882ee retained locally. [Actual receipt](../evidence/whisper-encoder-s80-local.json). Full1500-position attention, decoder and ASR remain held.

Full 1500-position feasibility was measured with official weights and independent full NumPy reference. Noise completed in 50.49s with max error 0.00016785; silence completed in 56.82s but error 0.00144863 exceeded the unchanged 0.001 limit. Peak RSS about 190MB. SIMD and alternative precision candidates did not pass all cases. The new offline test builds a disposable probe only; the shipped prefix encoder remains unchanged. [Held receipt](../evidence/whisper-full-s84-held.json). No full encoder, decoder or speech transcription qualification.

Fresh exact S84 feasibility regenerated both previously reported native raw-vector SHA identities and exact frozen NumPy reference. On direct independent pinned official CPU Torch operator reference, both noise and silence were within .001 (max .0001095533/.0007691383). The original frozen NumPy silence error remains .0014486313, so no threshold or oracle substitution and no full native encoder admission. [Direct comparison receipt](../evidence/whisper-native-s84-comparison-held.json).
