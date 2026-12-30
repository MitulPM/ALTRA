# S17 — Runtime reliability and distribution: BLOOD implementation sketch

Source: [S17](../specs/17-runtime-reliability-distribution.md), [PLAN v8](../PLAN.md). **PLANNING ONLY.** BLOOD 0.0.28-style code draft, not compiled. Project modules `model`, `executor`, `memory`, `cli`, `host`, `output`, `profiler` and GPU bridges below are abstract, not existing APIs. Native OS or GPU calls need checked adapters; no implementation, model execution or install was performed.

## Proposed module: runtime.blood

Contract reconciliation for integration: S01 owns BenchmarkManifest and TraceRecord; S02 owns HardwareProfile; S03/04 own ModelIdentity, TensorDesc/WeightRef and finalized numerical/state identity; S05 owns BudgetSnapshot/MemoryLease; S06 owns KernelKey/registry; S08 owns ExecutionPlan and StepTransaction; S09/10 select templates and policy, S11–15 request placement/state/verification work without overriding math. S17 owns lifecycle, CLI and delivery. Keep one definition per owner when turning sketches into modules; module-local error variants map explicitly to a runtime error or remain typed failures. The EngineError list below is the outward-facing classification, not the union of every proposed lower-level variant. Where another sketch uses Result, map its .Ok/.Err to typed failure explicitly instead of assuming identical signatures. Any field names shown by consuming sketches are draft adapter projections, not additional shared definitions.

S17 is composition/lifecycle, not a second graph executor; S08 exclusively commits/rolls back StepTransaction. The runtime delivers committed tokens in order, rejects duplicate receipt delivery and never exposes speculative/rejected output. Source model read-only.

```blood
@derive(Copy)
pub enum RuntimePhase {
    Created
    Inspecting
    Admitted
    Loading
    Ready
    Prefill
    Decoding
    Completed
    Cancelled
    Failed
}

@derive(Copy)
pub enum BackendPreference {
    Auto
    Cpu
    QualifiedGpu
    Hybrid
}

@derive(Copy)
pub enum EngineError {
    InvalidConfig
    InvalidModel
    UnsupportedModel
    UnsupportedBackend
    ResourceExceeded
    IoFailure
    DeviceFailure
    Cancelled
    StaleState
    InvalidKernel
    InternalInvariant
}

pub struct RuntimeConfig {
    pub model_path: str
    pub backend: BackendPreference
    pub max_context: u64
    pub max_output: u64
    pub ram_limit_bytes: Option<u64>
    pub vram_limit_bytes: Option<u64>
    pub seed: u64
    pub sampling: SamplingConfig
    pub numerical_mode: NumericalMode
    pub disable_speculation: bool
    pub disable_prefetch: bool
    pub diagnostics: DiagnosticLevel
}

pub struct RuntimeStatus {
    pub phase: RuntimePhase
    pub model: Option<ModelIdentity>
    pub committed_position: u64
    pub emitted_output: u64
    pub failure: Option<EngineError>
}

@derive(Copy)
pub struct CommittedToken {
    pub request_id: u64
    pub step_id: u64
    pub output_index: u64
    pub target_position: u64
    pub token: u32
    pub state_generation: u64
}

pub struct OutputCursor {
    pub request_id: u64
    pub next_output_index: u64
    pub last_state_generation: u64
}

pub fn validate_config(cfg: RuntimeConfig) fails { EngineError } {
    if cfg.model_path.is_empty() || cfg.max_context == 0 ||
       cfg.max_output == 0 || cfg.max_output > cfg.max_context {
        fail .InvalidConfig
    }
    if !sampling.is_supported(cfg.sampling, cfg.numerical_mode) {
        fail .InvalidConfig
    }
    if !path.is_local_file_path(cfg.model_path) {
        fail .InvalidConfig
    }
}

pub fn prepare_runtime(cfg: RuntimeConfig) -> Runtime
    needs { host.LocalReadonlyFiles, host.DeviceDiscovery }
    fails { EngineError } {
    validate_config(cfg)?
    let profile = hardware.discover()?
    let metadata = model.inspect_readonly(cfg.model_path)?
    let identity = model.resolve_identity(metadata, cfg.numerical_mode)?
    let fit = memory.admit_model(identity, metadata, profile, cfg)?
    let runtime = runtime.open_with_admission(cfg, profile, identity, fit)?
    // Constructor must unwind partial ownership via errdefer or checked teardown.
    runtime
}

pub fn deliver_committed(
    mut cursor: OutputCursor, receipt: CommittedToken, mut sink: OutputSink
) fails { EngineError } {
    if receipt.request_id != cursor.request_id ||
       receipt.output_index != cursor.next_output_index ||
       receipt.state_generation < cursor.last_state_generation {
        fail .InternalInvariant
    }
    // S08 authenticates the receipt against its committed ledger. A multi-token
    // commit may have one shared generation; output index still increases.
    executor.require_committed_receipt(receipt)?
    // A streaming I/O failure aborts; never retry potentially partial stdout bytes.
    sink.write_token_incremental(receipt.token)?
    cursor.next_output_index += 1
    cursor.last_state_generation = receipt.state_generation
}

priv fn step_with_recovery(mut rt: Runtime) -> StepReceipt
    fails { EngineError } {
    let first = try executor.step(mut rt)
    if first is .Ok(receipt) {
        return receipt
    }
    if first is .Err(.DeviceFailure) {
        // Step failed without publication; S08 owns abort and fence retirement.
        executor.abort_uncommitted_and_drain(mut rt)?
        if runtime.cpu_supported_and_checkpoint_admitted(rt) {
            runtime.recover_from_committed_checkpoint(mut rt, .Cpu)?
            profiler.note_explicit_fallback(.DeviceFailure)
            return executor.step(mut rt)?
        }
        fail .DeviceFailure
    }
    executor.abort_uncommitted_and_drain(mut rt)?
    fail runtime.failure_reason(first)
}

pub fn run_generation(
    mut rt: Runtime, prompt: [u8], mut sink: OutputSink, cancel: CancelSignal
) -> RuntimeResult
    fails { EngineError } {
    let tokens = tokenizer.encode_checked(rt.model, prompt)?
    memory.admit_context(rt.budget, tokens.len(), rt.config.max_output)?
    executor.prefill_and_commit_prompt(mut rt, tokens, cancel)?
    let cursor = output.new_cursor(rt.request_id)
    let phase = RuntimePhase.Decoding
    while !executor.finished(rt) {
        if cancel.requested() {
            executor.abort_uncommitted_and_drain(mut rt)?
            return runtime.cancelled(rt, cursor)
        }
        let receipt = step_with_recovery(mut rt)?
        // One StepReceipt may contain multiple verified/committed tokens.
        for committed in receipt.committed_tokens {
            deliver_committed(mut cursor, committed, mut sink)?
        }
        if receipt.stop_reason.is_some() {
            break
        }
    }
    sink.finish()?
    runtime.completed(rt, cursor, phase)
}
```

The receipt generation may repeat inside a multi-token commit; the output index must advance by exactly one. Stream output cannot be rolled back once stdout accepts bytes. On a partial I/O failure report it and stop, rather than retrying and duplicating text.

## CLI and artifact composition (conceptual)

```blood
pub fn main() -> u8
    needs { std.sys.Host, host.LocalReadonlyFiles, host.DeviceDiscovery }
    fails { EngineError } {
    let cmd = cli.parse(std.os.args())?
    match cmd {
        .Help => {
            cli.write_help()?
            0
        }
        .Inspect(cfg) => cli.print_capabilities(cfg)?
        .Bench(cfg) => bench.run_manifest(cfg)?
        .Generate(cfg) => {
            let rt = prepare_runtime(cfg)?
            // Actual BLOOD ownership/effect and defer rules to verify at G1.
            defer { runtime.shutdown(mut rt) }
            let sink = output.stdout_sink()
            let result = run_generation(mut rt, cli.read_prompt()?,
                                        mut sink, cli.cancel_signal())?
            cli.status_to_stderr(result)?
            cli.exit_code(result)
        }
    }
}
```

Candidate release manifest shape: engine version/compiler/source revision, expected ISA, validated backend, dependency hashes/notices, native binary bytes/hash, required driver libraries, installation instructions. No automatic downloads or root. Plan commands after approval: read pinned toolchain skill, `blood check`, `blood test`, `blood lint`, `blood build`, package verified artifact, run actual clean installed CPU and qualified device workloads. None executed for this draft.

## Intended tests (not run)

```blood
test "S17-AC02 validate and reject invalid model before execution" {
    assert fixtures.invalid_config_rejected()
    assert fixtures.malformed_model_never_published()
    assert fixtures.model_readonly()
}
test "S17-AC03 committed output once and cancellation drains fences" {
    assert fixtures.multi_token_commit_single_generation_emits_once()
    assert fixtures.stale_duplicate_receipt_rejected()
    assert fixtures.cancellation_before_and_after_commit_keeps_state()
}
test "S17-AC04 device loss recovers only on admitted checkpoint" {
    assert fixtures.device_loss_safe_cpu_retry()
    assert fixtures.incompatible_checkpoint_fails_explicitly()
}
test "S17-AC05 CLI privacy and partial stdout error" {
    assert fixtures.invalid_option_fails_before_load()
    assert fixtures.no_prompt_in_trace()
    assert fixtures.stdout_failure_does_not_retry_output()
}
```

- S17-AC01: planned pin compiler, ABI and reproducible native build evidence; fresh hello proof does not close engine criterion.
- S17-AC06: intended checksum/notice verification and isolated clean installed CPU generation.
- S17-AC07: actual laptop run, explicit CPU/device behavior, no GPU simulation substitute.
- S17-AC08: planned measured artifact footprint, versions, idle, startup, cancellation, repeated resource usage.

**Open bindings:** real BLOOD FFI lifetime/effects, target model and tokenizer, exact Error enum, CLI command syntax, output semantics, supported backend binaries. All SDK and OS adapter names remain hypothetical.
