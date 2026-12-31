# Frozen v8 requirement trace

Original plan SHA-256: 838f00067bb671bebf46913b41b51570301f3f575622295e4963b16988284fb6. Original 18 specification files remain unchanged.

Each original acceptance ID maps to native source or its explicit gate. This is **software traceability, not 112 accepted requirements**. I = implemented path; G = code/harness exists but real target qualification or a quality gate remains open; C = explicitly conditional/unsupported optimization, not silently enabled; P = remaining software implementation gap. Full acceptance is not asserted.

Trace counts: I=69, G=37, C=6, P=0.

| Original requirement | Status | Source | Concrete scope / limitation |
|---|---|---|---|
| [S01-AC01](specs/01-competitive-benchmark-harness.md) | I | tests/qualify_model_matrix.py; tests/benchmark_profiles.json; src/identity_cli.blood | Pinned profiles, system hashes, tracks, exact flags; raw-token prompt identity. |
| [S01-AC02](specs/01-competitive-benchmark-harness.md) | I | tests/test_qualify_model_matrix.py; tests/test_qualify_llama_server.py; src/bench.blood | Adapter validation and explicit outcome categories. |
| [S01-AC03](specs/01-competitive-benchmark-harness.md) | G | tests/qualify_model_matrix.py; docs/QUALIFICATION-MATRIX.md | Actual cloud comparator quality failures retained; laptop and supported S-tier engines not available. |
| [S01-AC04](specs/01-competitive-benchmark-harness.md) | I | tests/qualify_sustained.py; tests/qualify_model_matrix.py; src/phase.blood | Alternating raw short/sustained harness; EOS and environmental context; sustained laptop run external. |
| [S01-AC05](specs/01-competitive-benchmark-harness.md) | I | tests/qualify_model_matrix.py; tests/qualify_llama_server.py | Strict/best flags and quality gate separate incomparable phase boundaries. |
| [S01-AC06](specs/01-competitive-benchmark-harness.md) | I | tests/qualify_model_matrix.py; tests/benchmark_profiles.json | Manifest-driven command and deterministic summary; exclusive raw report. |
| [S02-AC01](specs/02-hardware-discovery-calibration.md) | C | src/host.blood; src/gpu.blood; src/policy.blood | CPU-only proven; device descriptor reports unified flag without assuming topology; UMA direct path not qualified. |
| [S02-AC02](specs/02-hardware-discovery-calibration.md) | I | src/planner.blood; src/cpu.blood; src/host.blood; src/storage.blood | Measured shape/phase/worker calibration and paired samples; profiles local to invocation. |
| [S02-AC03](specs/02-hardware-discovery-calibration.md) | G | src/gpu.blood; src/graph_cli.blood; src/adaptive_graph.blood | Actual event profiling and simultaneous API; no physical GPU to exercise. |
| [S02-AC04](specs/02-hardware-discovery-calibration.md) | I | src/thermal.blood; src/session.blood; src/adaptive_graph.blood | Stale/unknown/pressure/unavailable paths refuse or select bounded CPU. |
| [S02-AC05](specs/02-hardware-discovery-calibration.md) | I | src/adaptive_graph.blood; src/planner.blood; src/telemetry.blood | Local measured tensor profiles, bounded identity and actual chosen candidate; no unsupported reuse. |
| [S02-AC06](specs/02-hardware-discovery-calibration.md) | G | src/phase.blood; src/thermal_cli.blood; src/telemetry.blood | Actual local phase and read-only telemetry; sustained laptop overhead remains external. |
| [S03-AC01](specs/03-gguf-model-loader.md) | I | src/gguf.blood; src/lfm.blood; src/moerun.blood | Selected GGUF compiled; shards rejected explicitly. |
| [S03-AC02](specs/03-gguf-model-loader.md) | I | src/gguf_tests.blood; src/lfmtokenizer_tests.blood | Malformed bounds, duplicate, shape/encoding and unsupported layout tests. |
| [S03-AC03](specs/03-gguf-model-loader.md) | I | src/session.blood; src/lfm.blood; src/moe.blood | Read-only packed map or selected exact bounded FD reads; no full dequant. |
| [S03-AC04](specs/03-gguf-model-loader.md) | I | src/identity_cli.blood; src/session.blood; src/context.blood; src/moerun.blood | System hash + retained FD snapshot, checkpoint model/numerical identity. |
| [S03-AC05](specs/03-gguf-model-loader.md) | I | src/session.blood; src/policy.blood; src/cancel.blood | Lease ownership, cleanup, source replacement detection; concurrent uncooperative mmap writers unsupported. |
| [S03-AC06](specs/03-gguf-model-loader.md) | G | src/identity_cli.blood; src/storage.blood; tests/reference_stories_oracle.py | Real parse/hash measurements and independent reference; target laptop measurements external. |
| [S04-AC01](specs/04-model-architecture-tokenizer.md) | I | src/lfm.blood; src/moerun.blood; src/moe.blood | Two actual dense paths, full pinned MoE graph and actual header/selected layer witness. |
| [S04-AC02](specs/04-model-architecture-tokenizer.md) | I | src/lfmtokenizer.blood; src/lfmtokenizer_tests.blood; src/chat_cli.blood | Full Unicode facts and 127 official comparator cases incl multi-turn; other formats explicitly refused. |
| [S04-AC03](specs/04-model-architecture-tokenizer.md) | G | src/lfm.blood; src/moe.blood; src/moerun.blood; tests/qualify_model_matrix.py | Actual dense and selected expert numerics, synthetic complete MoE oracle; full MoE file and comparator mismatch unresolved. |
| [S04-AC04](specs/04-model-architecture-tokenizer.md) | I | src/main.blood; src/moerun_cli.blood; src/cancel.blood | Actual dense full generation; full pinned MoE entry implemented but external checkpoint needed. |
| [S04-AC05](specs/04-model-architecture-tokenizer.md) | I | src/context.blood; src/kv.blood; src/cancel.blood; src/moerun.blood | Exact transaction, state identity, context refusal, cancellation. |
| [S04-AC06](specs/04-model-architecture-tokenizer.md) | G | src/lfm.blood; tests/qualify_model_matrix.py; src/phase.blood | Actual native parity narrow prompts; independent cross-engine strict parity fails on held-out prompt. |
| [S05-AC01](specs/05-unified-memory-manager.md) | I | src/policy.blood; src/session.blood; src/graph_cli.blood; src/kv.blood | Lifecycle byte ledger, mapped/workspace/physical page payload; device ownership separately budgeted. |
| [S05-AC02](specs/05-unified-memory-manager.md) | I | src/session.blood; src/batch_cli.blood; src/context.blood; src/moerun_cli.blood | Conservative reservation and prefill/context refusal. |
| [S05-AC03](specs/05-unified-memory-manager.md) | G | src/gpu.blood; src/expert_runtime.blood; src/transfer.blood | Generation/fence/owned transfers and cleanup code; device tests unqualified. |
| [S05-AC04](specs/05-unified-memory-manager.md) | G | src/gpu.blood; src/policy.blood; src/transfer.blood; src/context.blood | Partial failure, explicit CPU fallback or refused poisoned device; device-loss test external. |
| [S05-AC05](specs/05-unified-memory-manager.md) | I | src/expert_runtime.blood; src/batch_cli.blood; src/thermal_cli.blood | Pressure cancels nonessential work or refuses mandatory admission. |
| [S05-AC06](specs/05-unified-memory-manager.md) | G | src/telemetry.blood; src/phase.blood; src/identity_cli.blood | Host RSS/PSS and payload ledger; actual physical device high-water external. |
| [S06-AC01](specs/06-cpu-kernel-engine.md) | I | src/cpu.blood; src/lfm.blood; src/moerun.blood | Scalar Q4/Q8 and packed SIMD, parallel, pair, batch dispatch with explicit supported formats. |
| [S06-AC02](specs/06-cpu-kernel-engine.md) | I | src/cpu.blood; tests/reference_stories_oracle.py | Format/tail/extreme fixtures and independent reference. |
| [S06-AC03](specs/06-cpu-kernel-engine.md) | G | src/lfm.blood; src/moerun.blood; tests/qualify_model_matrix.py | Real dense native outputs, synthetic MoE graph; strict external divergence retained. |
| [S06-AC04](specs/06-cpu-kernel-engine.md) | I | src/cpu.blood; src/execution.blood; src/cancel.blood | Bounded worker tasks, shape/scratch cancellation, checked state boundaries. |
| [S06-AC05](specs/06-cpu-kernel-engine.md) | I | src/planner.blood; src/cpu.blood; src/batch_cli.blood; tests/qualify_sustained.py | Measured scalar/SIMD/parallel/pair/batch candidate paths plus ablations. |
| [S06-AC06](specs/06-cpu-kernel-engine.md) | I | src/main.blood; src/graph_cli.blood; docs/QUALIFICATION-MATRIX.md | Explicit fixed CPU baseline and comparator labels. |
| [S07-AC01](specs/07-gpu-kernel-engine.md) | G | src/gpu.blood; src/probe.blood; src/graph_cli.blood | OpenCL native checked ABI; no platform here, actual device qualification outstanding. |
| [S07-AC02](specs/07-gpu-kernel-engine.md) | G | src/gpu.blood; src/policy.blood | Bounded native GPU allocations, transfer/fence/cleanup, no unverified cached binaries. |
| [S07-AC03](specs/07-gpu-kernel-engine.md) | G | src/gpu.blood; src/probe.blood; src/lfm.blood | Device-format parity paths and actual model row witness command; physical GPU absent. |
| [S07-AC04](specs/07-gpu-kernel-engine.md) | G | src/gpu.blood; src/graph_cli.blood; src/lfm.blood | Streamed/resident modes and checked physical allocation cap; actual full residence/overlap not executed. |
| [S07-AC05](specs/07-gpu-kernel-engine.md) | G | src/gpu.blood; src/graph_cli.blood; src/context.blood | Explicit fallback, poisoned ownership and transactional results; physical device loss/cancel external. |
| [S07-AC06](specs/07-gpu-kernel-engine.md) | G | src/gpu.blood; src/adaptive_graph.blood; src/graph_cli.blood | Actual event profiling and calibration reports; GPU timing unknown on host. |
| [S08-AC01](specs/08-graph-execution-runtime.md) | I | src/lfm.blood; src/moerun.blood; src/execution.blood | Compiled model spans, validated ready/dependency sequence, real CPU outputs. |
| [S08-AC02](specs/08-graph-execution-runtime.md) | I | src/session.blood; src/policy.blood; src/execution.blood; src/kv.blood | Stable leases, reused native recurrent scratch, page capacity and admitted graph workspace. |
| [S08-AC03](specs/08-graph-execution-runtime.md) | G | src/gpu.blood; src/graph_cli.blood; src/moerun.blood | Device fence/sample API and runtime entry points; hardware qualification required. |
| [S08-AC04](specs/08-graph-execution-runtime.md) | I | src/context.blood; src/lfm.blood; src/moerun.blood; src/cancel.blood | Staged verified context/chunk/model state and safe cancellation. |
| [S08-AC05](specs/08-graph-execution-runtime.md) | C | src/lfm.blood; src/batch_cli.blood; docs/QUALIFICATION-MATRIX.md | Fused/ordinary selectable, graph capture/megakernel not enabled absent qualified evidence. |
| [S08-AC06](specs/08-graph-execution-runtime.md) | I | src/graph_cli.blood; src/schedule.blood; src/main.blood | Bounded node and layer trace, distinct host/device timing, no private prompt in diagnostics. |
| [S09-AC01](specs/09-hybrid-cpu-gpu-execution.md) | G | src/graph_cli.blood; src/moerun_cli.blood; src/gpu.blood | CPU, GPU, fixed hybrid, strict/fallback modes; actual device parity open. |
| [S09-AC02](specs/09-hybrid-cpu-gpu-execution.md) | I | src/moe.blood; src/moerun.blood; src/expert_runtime.blood; src/gpu.blood | Real selected sublayer and exact synthetic mixed-route/weighted merge, independent CPU/GPU pairing. |
| [S09-AC03](specs/09-hybrid-cpu-gpu-execution.md) | G | src/gpu.blood; src/graph_cli.blood; src/adaptive_graph.blood | Actual queue event timing and cooperative submission code; physical overlap unmeasured. |
| [S09-AC04](specs/09-hybrid-cpu-gpu-execution.md) | G | src/moerun.blood; src/gpu.blood; src/context.blood; src/transfer.blood | Exact rollback or failed request; hardware failure qualification still external. |
| [S09-AC05](specs/09-hybrid-cpu-gpu-execution.md) | I | src/graph_cli.blood; src/moerun_cli.blood; docs/QUALIFICATION-MATRIX.md | Fixed and serial alternatives, short/sustained benchmark commands. |
| [S10-AC01](specs/10-adaptive-execution-planner.md) | I | src/policy.blood; src/schedule.blood; src/adaptive_graph.blood; src/gpu.blood | Finite candidate tables, bounds, actual per-shape optional selection, explicit refusal. |
| [S10-AC02](specs/10-adaptive-execution-planner.md) | G | src/schedule.blood; src/gpu.blood; src/graph_cli.blood | Measured event/host costs and dependency critical path, no inferred GPU overlap. |
| [S10-AC03](specs/10-adaptive-execution-planner.md) | I | src/adaptive_graph.blood; src/planner.blood; src/expert_runtime.blood; src/moe_placement.blood | Bounded stable in-process cost profiles, tie/margin/refusal; actual GPU crossover not assumed. |
| [S10-AC04](specs/10-adaptive-execution-planner.md) | I | src/adaptive_graph.blood; src/thermal.blood; src/gpu.blood; src/context.blood | Safe boundary downshift and explicit failure/pressure; no unauthorized route or state mutation. |
| [S10-AC05](specs/10-adaptive-execution-planner.md) | G | docs/QUALIFICATION-MATRIX.md; tests/qualify_model_matrix.py; tests/qualify_sustained.py | Hardware-specific matched ablation results remain open. |
| [S11-AC01](specs/11-expert-cache-memory-placement.md) | I | src/moe.blood; src/moerun.blood; src/expert_runtime.blood; src/moe_placement.blood | Actual trusted selected range cache path, exact native routing and merge. |
| [S11-AC02](specs/11-expert-cache-memory-placement.md) | I | src/policy.blood; src/transfer.blood; src/expert_runtime.blood | Generation, lease, fence, actual payload accounting and duplicate suppression. |
| [S11-AC03](specs/11-expert-cache-memory-placement.md) | I | src/expert_runtime.blood; src/policy.blood; src/forecast.blood | Bounded pressure cancellation and safe refusal. |
| [S11-AC04](specs/11-expert-cache-memory-placement.md) | I | src/replay.blood; src/replay_cli.blood | Capacity-matched LRU/frequency/cost/hot and bounded offline oracle. |
| [S11-AC05](specs/11-expert-cache-memory-placement.md) | G | src/moerun_cli.blood; docs/QUALIFICATION-MATRIX.md | Full-model cache latency and laptop memory not qualified. |
| [S11-AC06](specs/11-expert-cache-memory-placement.md) | I | src/expert_runtime.blood; src/transfer.blood; src/moerun_cli.blood | Separate cache/off/grouped modes and failed/cancelled exact demand path. |
| [S12-AC01](specs/12-predictive-data-movement.md) | I | src/forecast.blood; src/expert_runtime.blood; src/moe.blood | Online phase-aware predictions act only on exact selected native expert work. |
| [S12-AC02](specs/12-predictive-data-movement.md) | I | src/expert_runtime.blood; src/transfer.blood; src/policy.blood | Verified range digests, snapshot bounds, queue and generation discipline. |
| [S12-AC03](specs/12-predictive-data-movement.md) | I | src/policy.blood; src/transfer.blood; src/expert_runtime.blood | Mandatory priority, cancellation/deadline and actual route upgrade. |
| [S12-AC04](specs/12-predictive-data-movement.md) | I | src/transfer.blood; src/expert_runtime.blood; src/gpu.blood | Short read/IO, failed budget, stale/driver error explicit refusal or exact fallback. |
| [S12-AC05](specs/12-predictive-data-movement.md) | G | src/gpu.blood; src/graph_cli.blood; docs/QUALIFICATION-MATRIX.md | Actual simultaneous copy/compute on real device unmeasured; host predictor pump is synchronous. |
| [S12-AC06](specs/12-predictive-data-movement.md) | C | src/expert_runtime.blood; src/forecast.blood; src/storage.blood | Demand-only/predictor switch, measured cost and deadline; asynchronous SSD read-ahead remains disabled without evidence. |
| [S13-AC01](specs/13-prefill-optimization.md) | I | src/lfm.blood; src/cpu.blood; src/moerun.blood; src/batch_cli.blood | Actual causal batch graph parity and grouped CPU path. |
| [S13-AC02](specs/13-prefill-optimization.md) | I | src/moe.blood; src/moerun.blood; src/cpu.blood | Exact native route grouping plus ordered scatter/reduction. |
| [S13-AC03](specs/13-prefill-optimization.md) | I | src/batch_cli.blood; src/context.blood; src/moerun.blood | Measured chunk crossover, workspace and pressure-safe smaller chunk/no truncation. |
| [S13-AC04](specs/13-prefill-optimization.md) | I | src/context.blood; src/context_cli.blood; src/kv.blood | Exact prefix/suffix and durable recurrent restore. |
| [S13-AC05](specs/13-prefill-optimization.md) | I | src/context.blood; src/lfm.blood; src/moerun.blood; src/cancel.blood | Staged complete chunks and refusal before output. |
| [S13-AC06](specs/13-prefill-optimization.md) | G | docs/QUALIFICATION-MATRIX.md; tests/qualify_model_matrix.py | Actual laptop held-out chunk choice and long contexts external. |
| [S14-AC01](specs/14-attention-context-management.md) | I | src/lfm.blood; src/moerun.blood; src/kv.blood | Architecture GQA/shortconv and exact page-reference parity. |
| [S14-AC02](specs/14-attention-context-management.md) | I | src/context.blood; src/session.blood; src/lfmtokenizer.blood | Model hash, numeric policy, exact token prefix, incompatible checkpoint rejection. |
| [S14-AC03](specs/14-attention-context-management.md) | I | src/kv.blood; src/lfm.blood; src/context.blood | Lazy exact pages, page-boundary test and staged rejected tail. |
| [S14-AC04](specs/14-attention-context-management.md) | I | src/context.blood; src/lfm.blood; src/policy.blood | Revision and private state ownership, checked migration/budget/refusal. |
| [S14-AC05](specs/14-attention-context-management.md) | I | src/context_cli.blood; src/context.blood | Local explicit durable checkpoint save/restart; inactive device-tier migration not enabled. |
| [S14-AC06](specs/14-attention-context-management.md) | C | src/kv.blood; src/kvtrial_cli.blood | Q4/Q8 codec and actual trial path; not enabled for unqualified production state. |
| [S14-AC07](specs/14-attention-context-management.md) | G | docs/QUALIFICATION-MATRIX.md | Actual matched laptop context tests remain external. |
| [S15-AC01](specs/15-speculative-decoding.md) | I | src/context.blood; src/speculate_cli.blood; src/model.blood | Real grouped target verification including rollback and first/late mismatch; fixtures cover EOS/limits. |
| [S15-AC02](specs/15-speculative-decoding.md) | C | src/speculate_cli.blood | Stochastic mode explicitly unsupported; optional draft network/native MTP not presumed. |
| [S15-AC03](specs/15-speculative-decoding.md) | I | src/context.blood; src/kv.blood; src/context_cli.blood | Exact staged target state; rejected batch rollback and checkpoint compatibility. |
| [S15-AC04](specs/15-speculative-decoding.md) | I | src/speculate.blood; src/speculate_cli.blood; src/thermal.blood | Actual cost per emitted token, acceptance gates and pressure/depth refusal; MoE speculation off. |
| [S15-AC05](specs/15-speculative-decoding.md) | G | docs/QUALIFICATION-MATRIX.md; src/speculate_cli.blood | Matched speed/quality laptop experiment still required. |
| [S15-AC06](specs/15-speculative-decoding.md) | I | src/speculate_cli.blood; src/main.blood | Off/fixed/adaptive and explicit greedy-only method. |
| [S16-AC01](specs/16-thermal-power-optimization.md) | I | src/host.blood; src/telemetry.blood; src/power.blood; src/thermal_cli.blood | Read-only telemetry, explicit named sensor and unknown handling. |
| [S16-AC02](specs/16-thermal-power-optimization.md) | I | src/power.blood; src/telemetry.blood | Domain validation, wraps and unknown energy. |
| [S16-AC03](specs/16-thermal-power-optimization.md) | I | src/thermal.blood; src/thermal_cli.blood; src/adaptive_graph.blood | Hysteretic boundary worker/policy guard, measured step latency. |
| [S16-AC04](specs/16-thermal-power-optimization.md) | I | src/thermal_cli.blood; src/lfm.blood; src/gpu.blood | Native policy preserved; committed-boundary switch. |
| [S16-AC05](specs/16-thermal-power-optimization.md) | G | src/cancel.blood; src/thermal.blood; src/gpu.blood | Code for pressure and cancellation; device idle/resume timing qualification open. |
| [S16-AC06](specs/16-thermal-power-optimization.md) | G | tests/qualify_sustained.py; src/thermal_cli.blood | Actual short pressure witness; real sustained laptop mode experiment pending. |
| [S16-AC07](specs/16-thermal-power-optimization.md) | C | src/thermal.blood; docs/QUALIFICATION-MATRIX.md | No energy/temperature performance claim without sensor proof; conservative application policy. |
| [S17-AC01](specs/17-runtime-reliability-distribution.md) | I | scripts/build-linux.sh; scripts/package-linux.sh; package.blood; NOTICE | Pinned compiler, reproducible package assembly and identity manifest. |
| [S17-AC02](specs/17-runtime-reliability-distribution.md) | I | src/session.blood; src/identity_cli.blood; src/moerun.blood; src/main.blood | Read-only model, strict admission and capabilities. |
| [S17-AC03](specs/17-runtime-reliability-distribution.md) | I | src/cancel.blood; tests/verify_cancel.py; src/context.blood | Actual SIGINT/TERM/deadline on explicit cancellable path; exact state/commit. |
| [S17-AC04](specs/17-runtime-reliability-distribution.md) | G | src/gpu.blood; src/graph_cli.blood; src/moerun_cli.blood | Explicit refusal/fallback; physical device failure qualification remains. |
| [S17-AC05](specs/17-runtime-reliability-distribution.md) | I | src/main.blood; src/cancel.blood; src/graph_cli.blood | CLI stdout/stderr/exit semantics, no automatic downloads or network calls. |
| [S17-AC06](specs/17-runtime-reliability-distribution.md) | I | scripts/package-linux.sh; tests/verify_package.py; docs/licenses/ | Checksummed reproducible local archive and extracted actual generation. |
| [S17-AC07](specs/17-runtime-reliability-distribution.md) | G | docs/QUALIFICATION-MATRIX.md | Actual laptop installation/driver and CPU/GPU operation required. |
| [S17-AC08](specs/17-runtime-reliability-distribution.md) | G | tests/verify_package.py; tests/verify_cancel.py; src/phase.blood; src/telemetry.blood | Actual local size/startup/memory/cancel evidence; laptop idle/device profile open. |
| [S18-AC01](specs/18-integrated-performance-qualification.md) | I | tests/benchmark_profiles.json; tests/qualify_model_matrix.py; src/identity_cli.blood | Pinned versioned manifests, raw prompt hashes and identities. |
| [S18-AC02](specs/18-integrated-performance-qualification.md) | I | tests/verify_package.py; tests/verify_cancel.py; tests/qualify_sustained.py | Actual extracted CPU inference and recovery tests. |
| [S18-AC03](specs/18-integrated-performance-qualification.md) | G | src/graph_cli.blood; src/moerun_cli.blood; src/gpu.blood | Integrated cooperative source, no actual laptop GPU. |
| [S18-AC04](specs/18-integrated-performance-qualification.md) | G | tests/qualify_model_matrix.py; tests/qualify_llama_server.py | Actual comparator failure recorded, tracks separate; comparable speed boundaries unavailable. |
| [S18-AC05](specs/18-integrated-performance-qualification.md) | G | tests/qualify_sustained.py; docs/QUALIFICATION-MATRIX.md | Short and ten-minute harness implemented; sustained laptop and diverse longest contexts external. |
| [S18-AC06](specs/18-integrated-performance-qualification.md) | G | docs/QUALIFICATION-MATRIX.md; src/batch_cli.blood; src/speculate_cli.blood; src/graph_cli.blood | Explicit ablation controls; keep unqualified policies experimental. |
| [S18-AC07](specs/18-integrated-performance-qualification.md) | I | docs/evidence/sprint-05.md; tests/qualify_model_matrix.py; scripts/package-linux.sh | Exact build identity and evidence; unavailable hardware explicitly labeled. |
| [S18-AC08](specs/18-integrated-performance-qualification.md) | G | docs/evidence/sprint-05.md; docs/QUALIFICATION-MATRIX.md | Current evidence does not support competitive wins; final actual recommendation requires matched hardware. |

## Frozen source hashes

| Specification | SHA-256 |
|---|---|
| [01-competitive-benchmark-harness.md](specs/01-competitive-benchmark-harness.md) | 7f4bb5a89279a08bccacf9040c2d82e7878d65cbe75aea89bdfc779bf7b0194c |
| [02-hardware-discovery-calibration.md](specs/02-hardware-discovery-calibration.md) | d1b768607066a61c42353609401d139bd567b0126e030343ce863dcf758db9fe |
| [03-gguf-model-loader.md](specs/03-gguf-model-loader.md) | 1d54333a96760f734201d4ee8929f83ee83697641c857037ffaea1071e06cd01 |
| [04-model-architecture-tokenizer.md](specs/04-model-architecture-tokenizer.md) | 443a37e13e522e4ed078f4bc797c7c67cc23173222e0f1735050f27231cae10d |
| [05-unified-memory-manager.md](specs/05-unified-memory-manager.md) | b39cc82cc8531605be54a2058b927ddf053547c8f870a37b451b3a4470e1c691 |
| [06-cpu-kernel-engine.md](specs/06-cpu-kernel-engine.md) | b6f1be6b49ed49ed30fde652bb24eedcae6e9efca1bba89479dc43e3e1790a02 |
| [07-gpu-kernel-engine.md](specs/07-gpu-kernel-engine.md) | 6b940f45d2fb70139c6b9fb375cdcf4877d8f49bbd70c4f7b1ef7d8db9d80143 |
| [08-graph-execution-runtime.md](specs/08-graph-execution-runtime.md) | deee97177dfaa1e615dfb65e08d1f112e2baac356f73143d624c30db0f9e5d8d |
| [09-hybrid-cpu-gpu-execution.md](specs/09-hybrid-cpu-gpu-execution.md) | 525ff67d284471719d135bdc344a277eee4d963be17e2c6fd65a52a1007e8238 |
| [10-adaptive-execution-planner.md](specs/10-adaptive-execution-planner.md) | 98a6e419f7e4dbdb54f29c40685f913142ae686c393e33b3460442a819d27f54 |
| [11-expert-cache-memory-placement.md](specs/11-expert-cache-memory-placement.md) | d9b2b28509427f868f15c872392dc16999e5d1af3c3df480713b5912dba15515 |
| [12-predictive-data-movement.md](specs/12-predictive-data-movement.md) | f64f3e72d51e47b1b5edfdd961d9836fb17a7b84749862a23b1764b8b36586ad |
| [13-prefill-optimization.md](specs/13-prefill-optimization.md) | ec12131ea0665cc7ec6113766766306b3160723f4bcf1956f11743defb5503ce |
| [14-attention-context-management.md](specs/14-attention-context-management.md) | b1e378d85cb11c45cc804b905bc6bf018b07a833a61b9fe3d9591981def30ca5 |
| [15-speculative-decoding.md](specs/15-speculative-decoding.md) | a0b394247a4ea9b58ff542db3b1b77b4eb42506dbabe5ec038c1ece16d14b339 |
| [16-thermal-power-optimization.md](specs/16-thermal-power-optimization.md) | 127305742a3ea4267390a5cea829d937e9be8f4810b8ad6d7253eaa555cda95b |
| [17-runtime-reliability-distribution.md](specs/17-runtime-reliability-distribution.md) | e3b50aeb9dd2a60d910b331e79138d0f4d421efe375336e1a4a3d8d5d1ac6ba4 |
| [18-integrated-performance-qualification.md](specs/18-integrated-performance-qualification.md) | 3186ed35da12dea4384f65af968931954c7353fc61bf33bd919fa98b64f49867 |

## Post-v8 qualification progress (sprints 06–09)

The frozen 18 specifications and original manifest do not change. The I/G/C
counts describe the original source-scope trace. New narrow evidence may
satisfy part of a G/C row, but does not silently close its broader acceptance:

- S01-AC03 / S04-AC06 / S06-AC03 / S18-AC04: exact raw frozen TinyStories
  15/15 and dense LFM 10/10 measured comparator pairs on the **explicit**
  arithmetic variants passed. Original modes and failures retained, timing
  boundaries remain unmatched. Full routed MoE and broad competitors still open.
- S12-AC05/06: actual host read + foreground overlap, bounded one-stage worker
  and exact rows on both small/official dense models. Warm OS cache, no
  physical SSD or GPU overlap proof, default stays synchronous.
- S14-AC06: actual Q4 KV trial changed the greedy token; Q8 matched one
  case only. Exact default stays F32. No precision promotion.
- S15-AC02: actual serial stochastic draft/target accept and reject path
  with exhaustive finite-law fixtures. Grouped stochastic acceleration,
  target distribution-quality qualification and MTP remain conditional.
- S17/S18 CPU: real pinned TinyStories native tests, installed archive and
  cancellation/restart on Linux x64; actual ARM64 source/CPU/HTTP/cancel
  CI passed. Mac/Windows IR generation is compile-only. Physical GPU,
  laptop sustained/thermal/energy, full-context/task and speed comparison
  remain open.
- Full official MoE: actual [hosted CPU smoke](https://github.com/MitulPM/ALTRA/actions/runs/52914157047)
  verified all 8,868,428,480 official bytes and generated real tokens from
  the complete pinned model. BOS [1] matched b13368 [37009,535,835]; the
  frozen short-raw [1,10] diverged ([768,5571,2018] vs [32692,792,6780]) in
  warmup and measured pairs. The workflow fails intentionally on mismatch;
  actual full-weight source run established, quality gate still open.
  [Retained raw report](evidence/sprint-09-moe-comparator-raw.json). No
  model weights uploaded, no GPU or performance claim.

See the [expanded sprint 01](expansion/SPRINT-01.md),
[02](expansion/SPRINT-02.md), [03](expansion/SPRINT-03.md) and
[04](expansion/SPRINT-04.md) evidence; expanded requirements are separately
tracked in [ACCEPTANCE.md](expansion/ACCEPTANCE.md).


- Follow-up explicit MoE comparator arithmetic: [actual pinned full model
  smoke](https://github.com/MitulPM/ALTRA/actions/runs/52915780191) returns
  both frozen cases exactly (including both warmups) against the official
  llama.cpp b13368 CPU reference. This resolves the earlier smoke mismatch
  without altering frozen cases or default arithmetic. The [raw
  receipt](evidence/sprint-11-moe-comparator-raw.json) is retained. The
  five measured pairs per case, matched timing, physical GPU and broader
  matrix requirements remain separate.

- The [full official LFM2-MoE frozen quality gate](https://github.com/MitulPM/ALTRA/actions/runs/52916488339) passed 10/10 measured token comparisons, two frozen prompts with five measured pairs each and matching warmups. The raw [receipt](evidence/sprint-13-moe-five-pair.json) records unmatched timing boundaries; performance gate remains false. [Windows x64](https://github.com/MitulPM/ALTRA/actions/runs/52916488336) native TinyStories generation and capacity refusal/recovery passed. [macOS ARM64](https://github.com/MitulPM/ALTRA/actions/runs/52916488296) real generation matched all eight expected tokens; later session regression failed. No uniform platform acceptance, physical GPU or comparative speed claim.
