# S03 — Validated GGUF model loader implementation sketch

**Reference:** [S03](../specs/03-gguf-model-loader.md) · [Plan v8](../PLAN.md). **Design only:** BLOOD v0.0.28-inspired sketch, never compiled. All reader/hash/filesystem/mmap adapters and GGUF package APIs below are hypothetical; inspect the shipped GGUF package first during implementation. No model opened.

## Data contracts and checked range calculation

```blood
pub struct ModelIdentity {
    pub artifact_hashes: Vec<Digest>
    pub architecture_id: str
    pub format_version: u64
    pub source_revision: str
    pub quant_label: str
    pub adapter_id: Option<Digest>
    pub tokenizer_id: Option<Digest>
    pub template_id: Option<Digest>
    pub numerical_mode: Option<NumericalMode>
}
pub struct TensorDesc {
    pub tensor_id: u64
    pub name: str
    pub dims: Vec<u64>
    pub storage_type: QuantFormat
    pub layout: TensorLayout
    pub logical_elements: u64
    pub byte_len: u64
    pub alignment: u64
    pub artifact_relative_offset: u64
    pub data_offset: u64
}
pub struct WeightRef {
    pub model: ModelIdentity
    pub tensor_id: u64
    pub allocation_id: AllocationId
    pub generation: u64
    pub offset: u64
    pub byte_len: u64
    pub layout: TensorLayout
}
pub struct LoadedModel {
    pub identity: ModelIdentity
    pub metadata: TypedMetadata
    pub tensors: Vec<TensorDesc>
    pub mapping: MappingOwner
}
priv fn checked_mul_u64(a: u64, b: u64) -> Result<u64, EngineError> {
    if a != 0 && b > std.u64.MAX / a { return .Err(.Overflow) }
    .Ok(a * b)
}
priv fn checked_add_u64(a: u64, b: u64) -> Result<u64, EngineError> {
    if b > std.u64.MAX - a { return .Err(.Overflow) }
    .Ok(a + b)
}
priv fn packed_tensor_bytes(dims: [u64], abi: QuantBlockAbi) -> Result<u64, EngineError> {
    if dims.len() == 0 || abi.block_elements == 0 { return .Err(.InvalidShape) }
    let row = dims[0]
    if row == 0 || row % abi.block_elements != 0 { return .Err(.InvalidBlock) }
    let bytes = checked_mul_u64(row / abi.block_elements, abi.block_bytes)?
    for i in 1..dims.len() {
        if dims[i] == 0 { return .Err(.InvalidShape) }
        bytes = checked_mul_u64(bytes, dims[i])?
    }
    .Ok(bytes)
}
priv fn validate_tensor_ranges(raw: [RawTensor], data_start: u64,
    file_bytes: u64, align: u64, support: StorageSupport)
    -> Result<Vec<TensorDesc>, EngineError> {
    let out: Vec<TensorDesc> = []
    let names = bounded_secure_name_set()
    for entry in raw {
        if name_set_contains(names, entry.name) { return .Err(.DuplicateTensor) }
        names.insert(entry.name.clone())
        let abi = support.require_exact_block_abi(entry.storage_type)?
        let extent = packed_tensor_bytes(entry.dims, abi)?
        let logical = checked_shape_product(entry.dims)?
        if align == 0 || entry.relative_offset % align != 0 {
            return .Err(.InvalidAlignment)
        }
        let begin = checked_add_u64(data_start, entry.relative_offset)?
        let end = checked_add_u64(begin, extent)?
        if end > file_bytes { return .Err(.TruncatedTensor) }
        out.push(make_tensor_desc(entry, begin, extent, logical, align))
    }
    reject_overlapping_sorted_ranges(out)?
    .Ok(move out)
}
```

Block ABI table is pinned to the selected GGUF storage format/version, not inferred from filename. File-level Q4_K_M can have mixed exact per-tensor storage types. Scalar formats have block size one; row/block checks follow the actual layout contract. Validate bounded rank and metadata before arithmetic. Untrusted keys require bounded secure indexing rather than unseeded hash maps.

## Open, pin and expose

```blood
pub fn open_model(path: str, request: ModelAdmission,
    budget: BudgetSnapshot) -> Result<LoadedModel, EngineError> {
    let file = fs_adapter.open_read_only_regular_file(path)?
    // Scoped ownership: any early error closes the file unless moved into mapping.
    let pinned = fs_adapter.require_stable_artifact_or_verified_snapshot(move file)?
    let header = reader_adapter.read_header(pinned)?
    require_supported_magic_version_byte_order(header, request.support)?
    let parsed = reader_adapter.read_bounded_metadata_and_records(
        pinned, header, request.parse_limits)?
    reject_duplicate_keys_and_unsupported_required_metadata(parsed)?
    let data_start = checked_aligned_data_start(parsed.end_offset, parsed.alignment)?
    let table = validate_tensor_ranges(parsed.tensors, data_start,
        pinned.byte_len, parsed.alignment, request.storage_support)?
    let hash = hash_adapter.stream_sha256_verified_fd(pinned)?
    if !hash_matches_expected_model(hash, request) { return .Err(.ArtifactChanged) }
    fs_adapter.recheck_pinned_identity_and_size(pinned)?
    let id = identity_from_container(header, parsed.metadata, request, hash)
    let owner = memory.admit_read_only_mapping(move pinned, id, budget)?
    .Ok(LoadedModel {
        identity: id
        metadata: parsed.metadata
        tensors: move table
        mapping: move owner
    })
}
pub fn weight_ref(model: LoadedModel, id: u64) -> Result<WeightRef, EngineError> {
    let desc = find_tensor_desc(model.tensors, id)?
    require_finalized_execution_identity(model.identity)?
    .Ok(WeightRef {
        model: model.identity
        tensor_id: id
        allocation_id: model.mapping.allocation_id
        generation: model.mapping.generation
        offset: desc.data_offset
        byte_len: desc.byte_len
        layout: desc.layout
    })
}
pub fn acquire_weight(model: LoadedModel, ref: WeightRef) -> Result<MemoryLease, EngineError> {
    if ref.model != model.identity { return .Err(.ModelMismatch) }
    validate_ref_against_descriptor_and_mapping(model, ref)?
    memory.acquire_read_only(ref.allocation_id, ref.generation, ref.offset, ref.byte_len)
}
pub fn close_model(move model: LoadedModel) -> Result<(), EngineError> {
    // Memory manager rejects new refs and keeps storage until all leases/fences retire.
    memory.retire_mapping(move model.mapping)
}
```

S03 validates container and base artifact identity. S04 validates architecture and finalizes execution identity (adapter/tokenizer/template/numerical mode) before WeightRefs can be bound for real execution; a private loader-only descriptor/view can support validation fixtures. The model owner is read-only, scoped and never replaced while in-use. A mutable/truncatable external file cannot be safely mmap-admitted just because stat is unchanged: require immutable artifact/storage ownership or an independently verified snapshot. The supported artifact is initially single-file; if shards are required, first validate exact ordered shard manifest and globally unique tensor names. Model hash changes invalidate cache and state. All temporary owners unwind on failure, using explicit close/retire for structured results rather than relying on process traps.

## Intended tests (not executed)

```blood
test "S03-AC01 selected artifact descriptor parity" {
    assert fixture_descriptor_index_matches_reference()
    assert unimplemented_version_or_shards_rejected()
    assert mixed_quant_labels_do_not_override_tensor_abi()
}
test "S03-AC02 reject malformed and overflowing files" {
    for fixture in malformed_header_metadata_shape_alignment_block_fixtures() {
        assert fixture_loader_parse(fixture).is_err()
    }
    assert checked_add_u64(std.u64.MAX, 1).is_err()
    assert checked_mul_u64(std.u64.MAX, 2).is_err()
    assert duplicate_or_overlap_fixture_rejected()
}
test "S03-AC03 bounded packed weight mapping" {
    assert mapped_fixture_bytes_match_artifact()
    assert out_of_range_lease_denied()
    assert no_full_model_dequantized_allocation()
}
test "S03-AC04 provenance and stale generation" {
    assert changed_checkpoint_or_execution_identity_changes_key()
    assert stale_weight_ref_is_rejected()
}
test "S03-AC05 partial failure and live owner retirement" {
    assert failed_parse_hash_or_map_releases_partial_resources()
    assert mutation_or_external_truncation_risk_refuses_mapping()
    assert live_lease_defers_model_unmap()
}
test "S03-AC06 actual format and memory verification pending" {
    assert future_qualification_requires_real_artifact_descriptor_diff()
    assert measurements_label_cpu_cloud_vs_actual_laptop()
}
```

**Sequence:** reuse-compatible format support review → bounded parser/type fixtures → actual selected checkpoint/reference descriptors → S05 read-only owner → S04 finalized identity and real kernel usage. No format or package compatibility claimed by this sketch.
