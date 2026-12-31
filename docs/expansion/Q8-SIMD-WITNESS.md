# Signed Q8 activation block SIMD — exact local optimization

Baseline explicit resident comparator mode, CPU only. Source change replaces
per-byte signed integer products with two native BLOOD `i8x16.sdot` operations
per 32-byte block, each producing four exact i32 group sums. Encoded activations
are stored as signed i8 rather than i32 (4x less activation packing storage).
The scalar block sum uses exact i32 group reductions; the lane mode preserves
every original four-product accumulation and F64 intermediate/F32 cast and final
eight-lane FP reduction order. No float approximation, quantization rule, weight
format, cache policy, model or output setting changed. Maximum signed product
sum for 32 terms is below 2^31; no saturating intermediate. The prior scalar
integer implementation remains a regression oracle. BLOOD 0.0.28 portable signed
dot intrinsic implements architecture-appropriate widening/dot lowering;
no manual ISA dispatch or unsupported instruction assumption.

Native check/build and 10/10 focused native tests passed, including pinned
512-element official lane witness and new bit-exact independent scalar-vs-SIMD
matrix checks on 1, 2, 3, 9, 16, 33 blocks, 7 rows, signed extrema, signed scales,
finite subnormal scales and zeros, for both scalar and lane FP arithmetic.
29 independent Python tests passed including optimization gate failure tests.

Real resident three-way paired CPU benchmark: prior ALTRA explicit Q8 activation
server, candidate with signed SIMD, pinned official llama.cpp b13368. Exact
same immutable TinyStories model, one host logical CPU, alternating relative
ALTRA order and rotated third engine, one warmup + five measured per case.
Identical client request-to-parsed-response boundaries, untimed model
startup/hash, no inference KV reuse, observed stable inputs and clean exit for
all three. All 3 warmups and 15/15 measured comparisons matched exact raw token
outputs across all three engines. Host loading and OS page cache uncontrolled.

| Prompt | Prior ALTRA median ms | Candidate median ms | llama.cpp median ms | Paired median latency reduction |
|---|---:|---:|---:|---:|
| BOS | 158.615 | 29.177 | 21.049 | 81.394% |
| Once upon | 302.941 | 42.059 | 23.167 | 85.638% |
| Held-out raw | 230.990 | 49.704 | 30.894 | 78.958% |

Every pair showed faster candidate latency (per-case measured paired improvement
ranges 79.16–88.67%, 77.61–87.82%, 63.97–81.69%). This satisfies the
narrow local 5% optimization gate, not the complete frozen v8 performance gate.
The comparator remains faster on these short task medians. No laptop, sustained,
device, GPU, architecture-general or competitor-best claim.

The full raw pair receipt `tiny-q8-simd-triple.json` preserves all timing samples,
output IDs, exact input/binary SHA provenance, software flags, health, cleanup
and complete request boundaries. Baseline binary SHA 70d186bcdf79027b4cc4d23cd53d3de580716600e97af24157afbb7b22b1ef95;
candidate SHA ccf52778692bedb4286f0aff7e1499218995b59e6d809ce285b0023d03cc9598.
Paths redacted from retained receipt. No actual weights or keys included.

Reproduce with the separately built baseline and candidate:

```sh
python3 tests/qualify_q8_activation_optimization.py \
  --baseline /absolute/baseline --candidate /absolute/candidate \
  --server /pinned/llama-server --model /exact/stories15m-q8_0.gguf \
  --repeats 5 --output /new/triple-report.json
```

Actual full official dense LFM2.5-2.6B-Q8_0 lane compatibility regression also
passed: both baseline and candidate generate BOS [124894,72,585] and raw Hello
[585,22,358], byte-for-byte CLI output equality, matching prior pinned
reference observations. No timing comparison or new full dense gate inferred.
