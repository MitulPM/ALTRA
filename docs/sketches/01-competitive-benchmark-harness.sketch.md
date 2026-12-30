# S01 — Competitive benchmark harness implementation sketch

**Reference:** [S01](../specs/01-competitive-benchmark-harness.md) · [Plan v8](../PLAN.md). **Design only:** BLOOD v0.0.28-inspired snippets, not compiled or runnable. All project types and process/filesystem/hash/clock/telemetry/reference adapters are hypothetical. Uses explicit Result/Option and typed failure contracts; adapter bindings and compilation deliberately unresolved.

## Core contract and preparation

```blood
pub enum RunStatus {
    Completed
    Unsupported
    InvalidOutput
    ConfigMismatch
    Timeout
    Cancelled
    Oom
    Crashed
    EnvironmentDeparture
    AdapterFailure
}
pub enum ComparisonMode {
    Strict
    BestSupported
}
pub enum CaseMode {
    ColdProcess
    WarmModelColdPrompt
    WarmPrefix
    DecodeFromPrefill
}
pub struct BenchmarkManifest {
    pub schema_version: u64
    pub run_id: str
    pub engine: EnginePin
    pub model: ModelIdentity
    pub hardware_profile_id: str
    pub driver: str
    pub backend: str
    pub case: BenchmarkCase
    pub comparison: ComparisonMode
    pub effective_settings: NormalizedSettings
    pub exact_argv: Vec<str>
    pub artifact_hashes: Vec<Digest>
    pub environment: ExperimentEnvironment
}
pub struct TraceRecord {
    pub run_id: str
    pub step_id: u64
    pub committed_position: u64
    pub phase: Phase
    pub begin_ns: u64
    pub end_ns: Option<u64>
    pub operator: Option<str>
    pub device: Option<DeviceId>
    pub lane: Option<str>
    pub bytes: Option<u64>
    pub status: EventStatus
}
pub struct Measured<T> {
    pub value: Option<T>
    pub units: str
    pub coverage: str
    pub provenance: str
}
pub struct RunResult {
    pub manifest_hash: Digest
    pub status: RunStatus
    pub prompt_tokens: Option<u64>
    pub committed_tokens: Option<u64>
    pub eos: Option<bool>
    pub load_ns: Measured<u64>
    pub prefill_ns: Measured<u64>
    pub ttft_ns: Measured<u64>
    pub decode_tps: Measured<f64>
    pub task_ns: Measured<u64>
    pub inter_token_ns: Vec<u64>
    pub memory: Vec<Measured<u64>>
    pub energy: Vec<Measured<f64>>
    pub quality: Option<QualityVerdict>
    pub raw_digests: Vec<Digest>
}
priv fn strict_key(m: BenchmarkManifest) -> StrictKey {
    canonical_comparison_key(m.model, m.hardware_profile_id, m.case,
        m.effective_settings.quality_affecting,
        m.effective_settings.cache_and_working_memory_budget,
        m.environment.power_and_cooling_protocol)
}
pub fn prepare(request: PinnedRequest, hw: HardwareProfile)
    -> Result<BenchmarkManifest, EngineError> {
    // Hash the pinned input bytes; no unaudited BLOOD crypto trust.
    let actual = hash_adapter.stream_sha256_all(request.artifacts)
    if actual != .Ok(request.expected_hashes) { return .Err(.ArtifactChanged) }
    if !request.license_reviewed { return .Err(.UnverifiedArtifact) }
    let caps = competitor_adapter.probe(request.engine, hw)
    if !supports_exact_artifact_and_case(caps, request) { return .Err(.Unsupported) }
    let plan = competitor_adapter.resolve(request.case, request.settings)
    if !effective_settings_known(plan) { return .Err(.ConfigMismatch) }
    build_manifest_from_verified_receipts(request, hw, plan, actual)
}
```

The manifest contains immutable executable hash, engine/adapter/compiler revision, exact commands, model/shard hashes, tokenizer/template and numerical mode, dataset/prompt and expected input-token hashes, sampling/seed, output budget, context, cache state, power/cooling policy. Strict comparison normalizes like-for-like behavior; engine-specific optimization options may differ. Best-supported configurations are reported separately.

## Execute and summarize

```blood
pub fn run_trial(m: BenchmarkManifest, timeout_ns: u64, cancel: Cancellation)
    -> Result<RunResult, EngineError> {
    archive.save_manifest_immutable(m)?
    if !preflight_exact_identity(m) { return .Ok(failure(m, .ConfigMismatch)) }
    let setup = prepare_case_without_global_cache_flush(m)?
    let telemetry = telemetry_adapter.start_bounded_sampling(m)?
    let receipt = process_adapter.execute(m.exact_argv, timeout_ns, cancel)
    process_adapter.terminate_and_reap_if_needed(m.run_id)?
    let samples = telemetry_adapter.stop_and_drain(move telemetry)?
    let raw = archive.save_raw(receipt, samples, setup)?
    if !receipt.is_ok() { return .Ok(classify_process_failure(m, receipt, raw)) }
    let p = competitor_adapter.parse(receipt)?
    if !matches_effective_config(p, m) { return .Ok(failure_with_raw(m, .ConfigMismatch, raw)) }
    if unexpected_environment_departure(samples, m) {
        return .Ok(failure_with_raw(m, .EnvironmentDeparture, raw))
    }
    let r = extract_available_metrics(p, samples)
    if p.has_verified_token_events {
        let emitted = committed_tokens_only(p.events)
        assert_positions_and_times_monotonic(emitted)?
        r.committed_tokens = .Some(emitted.len())
        r.eos = check_eos(emitted, m.case)
        if emitted.len() > 0 {
            r.ttft_ns = interval_if_verified(p.request_start_ns, emitted[0].time_ns)
        }
        if emitted.len() > 1 {
            let last = emitted[emitted.len() - 1].time_ns
            let first = emitted[0].time_ns
            if last > first {
                r.decode_tps = measured_rate(emitted.len() - 1, last - first)
                r.inter_token_ns = consecutive_token_deltas(emitted)
            }
        }
    } else {
        attach_only_supported_engine_aggregates(mut r, p)
    }
    r.quality = quality_adapter.evaluate(m.case, p.output)
    if !passes_declared_rubric(r.quality) {
        return .Ok(invalidate_performance_claim(move r, .InvalidOutput, raw))
    }
    .Ok(finalize(move r, m, .Completed, raw))
}
priv fn run_short_matrix(config: TrialConfig) -> Result<Vec<RunResult>, EngineError> {
    let out: Vec<RunResult> = []
    for case in frozen_eval_cases(config.suite) {
        warmup_if_required(case, config.engines)?
        for pair in 0..config.repeats {
            // repeats >= 5; alternate engine order by pair index.
            for engine in alternating_order(config.engines, pair) {
                let m = prepare(case.with_engine(engine), config.hw)?
                out.push(run_after_declared_start_conditions(m, config)?)
            }
        }
    }
    .Ok(move out)
}
priv fn summarize(records: [RunResult], manifests: [BenchmarkManifest]) -> Result<Summary, EngineError> {
    validate_result_manifest_links(records, manifests)?
    let groups = stable_group_by_comparison_key_and_mode(records, manifests)
    let report = empty_summary()
    for group in groups {
        let paired = validated_paired_successes(group)?
        append_failure_counts_and_missing_fields(mut report, group)
        append_median_spread_and_paired_effect(mut report, paired)
        mark_eos_or_quality_deviations(mut report, group)
    }
    .Ok(stable_sorted_summary(move report))
}
```

Run sustained paired trials for at least ten minutes and longer as needed to settle (subject to authorized bounded timeout). Never fabricate absent metrics; process exit/error classification is independent of success-only performance. Use actual committed output counts, not padded/draft counts. Decode denominator is first-to-last committed-token time and output count minus one; one token cannot establish decode rate. Cold process is not guaranteed cold disk cache. Save actual commands/raw receipts and explicit failure states; report all run outcomes alongside success-only comparisons.

## Intended tests (not executed)

```blood
test "S01-AC01 manifest pins exact inputs and comparison mode" {
    let m = fixture_manifest()
    assert manifest_covers_inputs_and_engine(m)
    assert strict_key(change_context_or_quant(m)) != strict_key(m)
    assert label_best_supported_separately(m)
}
test "S01-AC02 parsers reject failures and preserve unknown" {
    for receipt in every_success_and_failure_fixture() {
        assert parsed_or_classified(receipt) == expected_result(receipt)
    }
    assert aggregate_only_fixture().ttft_ns.value == .None
    assert count_committed_excludes_padding_and_draft()
}
test "S01-AC03 real competitor qualification pending" {
    assert future_real_hardware_qualification_requires_pinned_baselines()
    assert cloud_cpu_cannot_establish_gpu_result()
}
test "S01-AC04 paired schedule and sustained evidence" {
    assert alternating_order_fixture_has_at_least_five_pairs()
    assert every_raw_result_retained_with_cache_eos_and_thermal_state()
    assert sustained_protocol_requires_at_least_10_minutes()
}
test "S01-AC05 quality and precision guard" {
    assert no_strict_win_for_different_precision_or_failed_quality()
}
test "S01-AC06 reproducible replay and summary" {
    assert replay_resolves_same_args_and_input_hashes()
    assert deterministic_summary_of_permuted_records()
}
```

**Sequence:** manifest/parser fixtures → pin model and competitors → real device baseline → S04 quality reference → incremental engine instrumentation and ablations → S18. S01-AC03 remains an actual future measurement gate, not satisfied by these planned tests.
