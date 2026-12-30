# S18 — Integrated performance qualification: BLOOD implementation sketch

Source: [S18](../specs/18-integrated-performance-qualification.md), [S01](../specs/01-competitive-benchmark-harness.md), [PLAN v8](../PLAN.md). **PLANNING ONLY.** Draft BLOOD 0.0.28 syntax; no code compiled, benchmark run, model loaded or GPU accessed. The `qualification`, `bench`, `quality`, `report`, `host` and `artifact` APIs below are hypothetical project adapters. S01 owns runner and immutable BenchmarkManifest; S18 composes it, never hardcodes results.

## Proposed module: qualification.blood

Map S01's RunStatus into the qualification-specific RunOutcome; e.g. Oom→InsufficientMemory, ConfigMismatch→InvalidManifest, EnvironmentDeparture/AdapterFailure→explicit invalid or unavailable outcome with original reason retained. RunObservation projects S01 RunResult/TraceRecord, not a replacement for the raw record. Validity depends on original manifest and quality gate, not just process exit success.

```blood
@derive(Copy)
pub enum EvidenceClass {
    SyntheticFixture
    CpuNativeCloud
    CpuNativeLaptop
    ActualGpuLaptop
    InstalledLaptop
}

@derive(Copy)
pub enum RunOutcome {
    Completed
    Unsupported
    InsufficientMemory
    InvalidOutput
    Timeout
    Crashed
    Unavailable
    Cancelled
    InvalidManifest
}

@derive(Copy)
pub enum ComparisonKind {
    Matched
    BestSupported
    Ablation
}

@derive(Copy)
pub enum Verdict {
    Improved
    Indeterminate
    Regressed
    Incomparable
    Blocked
}

pub struct QualificationCase {
    pub case_id: str
    pub model: ModelIdentity
    pub manifest: BenchmarkManifest
    pub evidence: EvidenceClass
    pub comparison: ComparisonKind
    pub repeat_count: u64
    pub sustained_min_ns: u64
}

pub struct Validity {
    pub manifest_match: bool
    pub completed_valid_generation: bool
    pub quality_pass: bool
    pub comparable_energy: bool
    pub reason: Option<str>
}

pub struct RunObservation {
    pub run_id: str
    pub pair_id: str
    pub engine_build_id: str
    pub actual_device_id: str
    pub outcome: RunOutcome
    pub validity: Validity
    pub output_tokens: Option<u64>
    pub duration_ns: Option<u64>
    pub prefill_tokens: Option<u64>
    pub ttft_ns: Option<u64>
    pub valid_decode_ns: Option<u64>
    pub p95_gap_ns: Option<u64>
    pub peak_host_bytes: Option<u64>
    pub peak_device_bytes: Option<u64>
    pub energy_uj: Option<u64>
    pub evidence: EvidenceClass
    pub trace_id: str
}

pub struct QualificationRecord {
    pub case_id: str
    pub records: Vec<RunObservation>
    pub verdict: Verdict
    pub limitations: Vec<str>
}

pub fn eligible_matched(case: QualificationCase, a: RunObservation, b: RunObservation) -> bool {
    a.outcome is .Completed &&
    b.outcome is .Completed &&
    a.validity.completed_valid_generation &&
    b.validity.completed_valid_generation &&
    a.validity.quality_pass && b.validity.quality_pass &&
    a.validity.manifest_match && b.validity.manifest_match &&
    a.pair_id == b.pair_id &&
    a.actual_device_id == b.actual_device_id &&
    qualification.same_model_quant_context_sampling_cache(case, a, b)
}

pub fn committed_tokens_per_second(obs: RunObservation) -> Option<f64> {
    if obs.outcome is .Completed && obs.validity.completed_valid_generation {
        if obs.output_tokens is .Some(tokens) {
            if obs.valid_decode_ns is .Some(ns) {
                if ns > 0 {
                    return .Some(tokens.to_f64() * 1000000000.0 / ns.to_f64())
                }
            }
        }
    }
    .None
}

pub fn build_matrix(profile: HardwareProfile, models: Vec<ModelIdentity>)
    -> Vec<QualificationCase> {
    let cases = Vec.new<QualificationCase>()
    for identity in models {
        // Only choose supported model/quant + legal contexts; retain failed admissions separately.
        let selected = qualification.choose_predeclared_cases(profile, identity)
        for item in selected {
            cases.push(move item)
        }
    }
    cases
}

pub fn qualify(case: QualificationCase, engines: Vec<EngineCandidate>)
    -> QualificationRecord
    fails { EngineError } {
    qualification.assert_manifest_pinned(case.manifest)?
    let observations = Vec.new<RunObservation>()
    let rounds = std.num.max(case.repeat_count, 5)
    for round in 0..rounds {
        // Rotate/alternate order per paired manifest; never drop an unfavorable outcome.
        let ordered = qualification.paired_order(engines, round)
        for candidate in ordered {
            let checked = bench.check_compatibility(candidate, case.manifest)
            let obs = if checked is .Err(reason) {
                qualification.failed_observation(case, candidate, round, reason)
            } else {
                bench.run_isolated(case.manifest, candidate, round)
            }
            let verified = qualification.attach_quality_and_validate(obs, case)
            report.persist_raw_append_only(verified)?
            observations.push(move verified)
        }
    }
    let verdict = qualification.compare_paired_records(case, observations)
    QualificationRecord {
        case_id: case.case_id
        records: move observations
        verdict: verdict
        limitations: qualification.explain_coverage(case, verdict)
    }
}

pub fn sustained_pair(case: QualificationCase, pair: EnginePair)
    -> Vec<RunObservation>
    fails { EngineError } {
    qualification.ensure_actual_device_and_same_policy(case, pair)?
    let minimum_ns = std.num.max(case.sustained_min_ns, 600000000000)
    // Adapter enforces same test window, cooling policy, committed task budget
    // and cancellation; compare until stable or record that stable was not achieved.
    bench.run_paired_sustained(case.manifest, pair, minimum_ns)?
}

pub fn finalize(records: Vec<QualificationRecord>) -> QualificationSummary {
    // Report per matchup/workload, not a global rank.
    let valid = qualification.valid_pairs(records)
    let invalid = qualification.noncomparable_or_failed(records)
    let metrics = report.summarize_all_samples(valid)
    let limits = report.list_unqualified_hardware_and_models(invalid)
    report.format_summary(metrics, invalid, limits)
}
```

## Matching, proof class and correctness gate

```blood
pub fn qualify_installed_run(
    artifact_id: BuildIdentity, case: QualificationCase, engine: EngineCandidate
) -> RunObservation
    fails { EngineError } {
    let installed = artifact.verify_native_install(artifact_id)?
    let profile = hardware.discover()?
    qualification.assert_actual_laptop(profile)?
    qualification.assert_pinned_model(case.model, case.manifest)?
    let checked = quality.verify_reference(case, installed)?
    if !checked.pass {
        return qualification.invalid_output_observation(case, engine, checked)
    }
    bench.run_installed_and_capture(case.manifest, installed)?
}

pub fn eligible_for_gpu_claim(obs: RunObservation, profile: HardwareProfile) -> bool {
    (obs.evidence is .ActualGpuLaptop || obs.evidence is .InstalledLaptop) &&
    profile.qualified_gpu.is_some() &&
    obs.validity.completed_valid_generation &&
    qualification.trace_proves_gpu_kernel_execution(obs.trace_id)
}
```

Quality adapter must verify native routing, logits/tolerances and task semantics for the pinned model. Changed quantization, approximate rules or mismatched prompts become separately labelled comparisons, not strict wins. For stochastic sampling, compare verified distribution/task outputs with suitable independent evidence, not greedy equality as proof. Incompatible statuses carry reason and no fabricated throughput.

## Ablation matrix (predeclare before evaluation)

```blood
pub fn ablation_pairs(cfg: EngineConfig) -> Vec<EnginePair> {
    [
        qualification.pair(cfg, .CpuOnly, .FixedHybrid),
        qualification.pair(cfg, .GpuOnlyIfFit, .FixedHybrid),
        qualification.pair(cfg, .FixedHybrid, .Adaptive),
        qualification.pair(cfg, .CacheOff, .CostWeightedCache),
        qualification.pair(cfg, .LruCache, .CostWeightedCache),
        qualification.pair(cfg, .PrefetchOff, .PrefetchOn),
        qualification.pair(cfg, .NativePrefill, .TunedPrefill),
        qualification.pair(cfg, .PrefixReuseOff, .PrefixReuseOn),
        qualification.pair(cfg, .NoSpeculation, .FixedDepthSpeculation),
        qualification.pair(cfg, .FixedDepthSpeculation, .AdaptiveSpeculation),
        qualification.pair(cfg, .FixedThermalPolicy, .AdaptiveThermalPolicy)
    ]
}
```

Use held-out prompts, same artifact/model/quant, alternation and raw per-run samples. Evaluate each proposed feature against strongest applicable baseline, not scalar. Approximate ~5% practical margin is a predeclared engineering decision; variance/quality/energy trade-offs must also be considered. Do not add isolated gains arithmetically.

## Planned test scaffolds (not run)

```blood
test "S18-AC01 manifest identity includes build and model" {
    assert fixtures.changed_quant_invalidates_match()
    assert fixtures.changed_driver_or_prompt_rejects_pair()
}
test "S18-AC04 failure status never becomes numeric throughput" {
    assert committed_tokens_per_second(fixtures.oom_run()) is .None
    assert !eligible_matched(fixtures.case(), fixtures.oom_run(), fixtures.valid_run())
}
test "S18-AC05 paired order and sustain minimum" {
    assert fixtures.pair_order_alternates_five_or_more()
    assert fixtures.sustained_minimum_at_least_600_seconds()
}
test "S18-AC06 retain actual regressions and quality failures" {
    assert fixtures.regression_not_hidden()
    assert fixtures.quality_failure_never_wins()
}
test "S18-AC07 cloud CPU proof cannot claim GPU" {
    assert !eligible_for_gpu_claim(fixtures.cloud_run(), fixtures.cloud_profile())
}
test "S18-AC08 result report includes ties and blocked cases" {
    assert fixtures.report_lists_unavailable_and_indeterminate()
}
```

- S18-AC02 planned installed CPU-only genuine generation, reference correctness and recovery.
- S18-AC03 planned actual laptop qualified GPU and cooperative workflow; observe native metrics and transactional commit. Both need real evidence, not unit stubs.
- S18-AC07 also includes exact artifact/checksum, raw traces, limits and instructions.

**Remaining engineering decisions:** chosen laptop and backend, pinned checkpoint and comparator versions, measured throughput, real power domain telemetry, tolerance and quality budgets, and best policies. Never generate a report without observed records; this draft has none.
