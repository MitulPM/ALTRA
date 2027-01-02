#!/usr/bin/env bash
# Independent same-build pinned qualification lanes; native runtime remains BLOOD.
set -euo pipefail
bin="$RUNNER_TEMP/altra"
model="$RUNNER_TEMP/qwen2.5-0.5b-instruct-q8_0.gguf"
sha=ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e
tiny="$RUNNER_TEMP/stories15M-q8_0.gguf"
qwen3="$RUNNER_TEMP/Qwen3-0.6B-Q8_0.gguf"
case "${1:-}" in
  qwen2)
    model="$RUNNER_TEMP/qwen2.5-0.5b-instruct-q8_0.gguf"
    sha=ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 \
      https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q8_0.gguf -o "$model"
    test "$(stat -c %s "$model")" = 675710816
    echo "$sha  $model" | sha256sum -c -
    bin="$RUNNER_TEMP/altra"
    "$bin" verify-model "$model" "$sha"
    python3 tests/verify_descriptor_admission.py --candidate "$bin" --model "$model" --qwen | tee "$RUNNER_TEMP/descriptor-qwen.json"
    for repeat in 1 2; do
      "$bin" llama-run-ids "$model" 128 3 q8zen4 9707 > "$RUNNER_TEMP/hello"
      printf '%s\n' 271 40 1079 | cmp - "$RUNNER_TEMP/hello"
      "$bin" llama-run-ids "$model" 128 3 q8zen4 785 6722 315 9625 374 > "$RUNNER_TEMP/case-two"
      printf '%s\n' 12095 13 1084 | cmp - "$RUNNER_TEMP/case-two"
      "$bin" llama-run-ids "$model" 128 3 q8zen4 16 488 220 16 284 > "$RUNNER_TEMP/case-three"
      printf '%s\n' 220 17 198 | cmp - "$RUNNER_TEMP/case-three"
    done
    "$bin" generate --model "$model" --sha256 "$sha" --context 128 --mode q8zen4 --max-tokens 3 --ids 9707 > "$RUNNER_TEMP/unified"
    printf '%s\n' 271 40 1079 | cmp - "$RUNNER_TEMP/unified"
    if "$bin" generate --model "$model" --sha256 "$(printf '0%.0s' {1..64})" --context 128 --mode q8zen4 --max-tokens 3 --ids 9707 > "$RUNNER_TEMP/wrong"; then exit 1; fi
    test ! -s "$RUNNER_TEMP/wrong"
    curl --fail --location --proto '=https' --tlsv1.2 --retry 2 \
      https://github.com/ggml-org/llama.cpp/releases/download/b13368/llama-b13368-bin-ubuntu-x64.tar.gz -o "$RUNNER_TEMP/llama.tar.gz"
    echo "20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83  $RUNNER_TEMP/llama.tar.gz" | sha256sum -c -
    mkdir "$RUNNER_TEMP/comparator"
    tar -xzf "$RUNNER_TEMP/llama.tar.gz" -C "$RUNNER_TEMP/comparator"
    server=$(find "$RUNNER_TEMP/comparator" -type f -name llama-server -print -quit)
    tokenize=$(find "$RUNNER_TEMP/comparator" -type f -name llama-tokenize -print -quit)
    test -x "$server" && test -x "$tokenize"
    python3 tests/verify_qwen_tokenizer.py --altra "$bin" --llama-tokenize "$tokenize" --model "$model" --output "$RUNNER_TEMP/qwen-tokenizer.json"
    python3 tests/verify_qwen_chat.py --altra "$bin" --llama-server "$server" --model "$model" --output "$RUNNER_TEMP/qwen-chat.json"
    python3 tests/verify_capabilities.py --altra "$bin" --qwen "$model"
    python3 tests/verify_openapi_contract.py --altra "$bin" --qwen "$model"
    python3 tests/verify_qwen_chat_http.py --altra "$bin" --qwen "$model"
    python3 tests/verify_qwen_wire_api.py --altra "$bin" --qwen "$model"
    python3 tests/verify_qwen_chat_sse.py --altra "$bin" --qwen "$model"
    python3 tests/verify_qwen_wire_sse.py --altra "$bin" --qwen "$model"
    python3 tests/verify_qwen_context_api.py "$bin" "$model"
    python3 tests/verify_finite_qwen_tools.py "$bin" "$model"
    python3 tests/verify_qwen_batch_tools.py "$bin" "$model"
    python3 tests/verify_qwen_playground.py "$bin" "$model"
    python3 tests/verify_qwen_resident.py --altra "$bin" --model "$model" --wrong-model "$RUNNER_TEMP/llama.tar.gz"
    python3 tests/verify_generate_input.py --altra "$bin" --qwen "$model"
    python3 tests/verify_prompt_inspection.py --altra "$bin" --qwen "$model" --generate-real
    tiny="$RUNNER_TEMP/stories15M-q8_0.gguf"
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 \
      'https://huggingface.co/ggml-org/tiny-llamas/resolve/main/stories15M-q8_0.gguf' -o "$tiny"
    echo "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6  $tiny" | sha256sum -c -
    python3 tests/verify_http_transport.py "$bin" "$tiny" "$model"
    python3 tests/verify_catalog_discovery.py "$bin" "$tiny" "$model"
    python3 tests/verify_context_budget.py "$bin" --tiny "$tiny" --qwen "$model"
    python3 tests/verify_context_range.py "$bin" "$tiny" "$model"
    python3 tests/verify_context_coverage.py "$bin" "$tiny" "$model"
    python3 tests/verify_qwen_context_storage.py "$bin" "$model"
    python3 tests/verify_qwen_context_long.py "$bin" "$model"
    python3 tests/verify_memory_tuning.py "$bin" "$model"
    python3 tests/verify_memory_calibration_cache.py "$bin" "$model"
    python3 tests/verify_pressure_run.py "$bin" "$model"
    python3 tests/verify_load_modes.py "$bin" "$tiny" "$model"
    python3 tests/verify_multi_queue.py "$bin" "$tiny" "$model"
    python3 tests/verify_multi_queue_deadline.py "$bin" "$tiny" "$model"
    python3 tests/verify_durable_queue.py "$bin" "$tiny" "$model"
    python3 tests/verify_durable_queue_failures.py "$bin" "$tiny" "$model"
    python3 tests/verify_sealed_qwen.py --binary "$bin" --qwen "$model"
    python3 tests/verify_queue_memory.py "$bin" "$tiny" "$model"
    python3.12 -m venv "$RUNNER_TEMP/sdk-build"
    "$RUNNER_TEMP/sdk-build/bin/python" -m pip install --index-url https://pypi.org/simple --no-deps --only-binary=:all: --require-hashes -r sdk/python/build-requirements.lock -r tests/jsonschema-requirements.lock
    "$RUNNER_TEMP/sdk-build/bin/python" -m pip install --index-url https://pypi.org/simple --no-deps --only-binary=:all: --require-hashes -r tests/jinja-oracle-requirements.lock
    smol="$RUNNER_TEMP/smollm-135m-instruct-add-basics-q8_0.gguf"
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 'https://huggingface.co/HuggingFaceTB/smollm-135M-instruct-v0.2-Q8_0-GGUF/resolve/53066c72a815622e28d006aefbe32df6dd4b1835/smollm-135m-instruct-add-basics-q8_0.gguf' -o "$smol"
    echo "a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220  $smol" | sha256sum -c -
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_native_jinja_subset.py "$bin" "$model" "$smol" "$tiny"
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_jinja_fuzz.py "$bin" "$smol"
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_assistant_prefix.py "$bin" "$model" "$smol" "$tokenize"
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_template_replay.py "$bin" "$server" "$model" --jinja-oracle
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_qwen_http_tools.py "$bin" "$model"
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_qwen_tool_errors.py "$bin" "$model"
    python3 tests/verify_operator_contract.py --altra "$bin" --tiny "$tiny" --qwen "$model" --output "$RUNNER_TEMP/operator-qwen.json"
    python3 tests/verify_prompt_mode.py "$bin" qwen="$model"
    python3 tests/verify_precision_contract.py --binary "$bin" --tiny "$tiny" --qwen "$model"
    python3 tests/verify_special_policy.py "$bin" "$tokenize" tiny="$tiny" qwen="$model"
    python3 tests/verify_unicode_profiles.py "$bin" "$tokenize" tiny="$tiny" qwen="$model"
    python3 tests/verify_cpu_resource_refusal.py "$bin" "$tiny" --qwen "$model"
    python3 tests/verify_typed_kv.py "$bin" "$tiny" "$model"
    python3 tests/verify_monitor_auto.py "$bin" "$tiny" "$model"
    python3 tests/verify_feature_schema.py --binary "$bin" --tiny "$tiny" --qwen "$model"
    python3 tests/verify_support_probe.py "$bin" --tiny "$tiny" --qwen "$model"
    python3 tests/verify_native_benchmark.py "$bin" --qwen "$model"
    python3 tests/verify_benchmark_telemetry.py "$bin" --qwen "$model"
    python3 tests/verify_ordinary_policy.py --binary "$bin" --tiny "$tiny" --qwen "$model"
    python3 tests/verify_catalog_lifecycle.py "$bin" "$tiny" "$model"
    python3 tests/verify_catalog_drain.py "$bin" "$tiny" "$model"
    python3 tests/verify_catalog_admin.py "$bin" "$tiny" "$model"
    python3 tests/verify_catalog_router.py "$bin" "$tiny" "$model"
    python3 tests/verify_scoped_router.py "$bin" "$tiny" "$model"
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_native_queue.py "$bin" "$tiny" "$model"
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_queue_dispatch_admission.py --altra "$bin" --tiny "$tiny" --qwen "$model" --output "$RUNNER_TEMP/queue-admission.json"
    python3 tests/verify_qwen_prefill_optimization.py --binary "$bin" --binary-sha "$(sha256sum "$bin" | cut -d ' ' -f1)" --model "$model" --output "$RUNNER_TEMP/qwen-prefill-arithmetic.json" --task-id arithmetic
    python3 tests/verify_private_session.py "$bin" "$tiny" "$model"
    python3 tests/verify_conversation_transfer.py --binary "$bin" --model "$model" --sha "$sha"
    python3 tests/verify_user_cli.py "$bin" "$tiny" --qwen "$model"
    python3 tests/verify_gguf_defensive_admission.py --binary "$bin" --tiny "$tiny" --qwen "$model"
    "$RUNNER_TEMP/sdk-build/bin/python" -m pip wheel --no-index --no-deps --no-build-isolation sdk/python -w "$RUNNER_TEMP/token-wheel"
    "$RUNNER_TEMP/sdk-build/bin/python" -m pip install --no-index --no-deps --target "$RUNNER_TEMP/token-client" "$RUNNER_TEMP/token-wheel/"*.whl
    PYTHONPATH="$RUNNER_TEMP/token-client" "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_http_tokens.py --altra "$bin" --qwen "$model"
    python3 tests/verify_dry_run.py --altra "$bin" --qwen "$model"
    python3 tests/verify_resource_estimate.py --binary "$bin" --qwen "$model"
    mkdir "$RUNNER_TEMP/hf-metadata"
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/7ae557604adf67be50417f59c2c2f167def9a775/config.json' -o "$RUNNER_TEMP/hf-metadata/config.json"
    echo "18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45  $RUNNER_TEMP/hf-metadata/config.json" | sha256sum -c -
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/7ae557604adf67be50417f59c2c2f167def9a775/tokenizer.json' -o "$RUNNER_TEMP/hf-metadata/tokenizer.json"
    echo "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539  $RUNNER_TEMP/hf-metadata/tokenizer.json" | sha256sum -c -
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/7ae557604adf67be50417f59c2c2f167def9a775/tokenizer_config.json' -o "$RUNNER_TEMP/hf-metadata/tokenizer_config.json"
    echo "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583  $RUNNER_TEMP/hf-metadata/tokenizer_config.json" | sha256sum -c -
    python3 tests/verify_hf_import.py --altra "$bin" --qwen "$model" --hf-metadata-dir "$RUNNER_TEMP/hf-metadata"
    python3 tests/verify_hf_qwen_metadata.py --altra "$bin" --qwen "$model" --hf-metadata "$RUNNER_TEMP/hf-metadata" --output "$RUNNER_TEMP/hf-qwen-metadata.json"
    python3 tests/verify_cpu_calibration_matrix.py "$bin" "$tiny" "$model"
    ;;
  qwen3-setup)
    model="$RUNNER_TEMP/qwen2.5-0.5b-instruct-q8_0.gguf"
    sha=ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 \
      https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q8_0.gguf -o "$model"
    test "$(stat -c %s "$model")" = 675710816
    echo "$sha  $model" | sha256sum -c -
    bin="$RUNNER_TEMP/altra"
    "$bin" verify-model "$model" "$sha"
    curl --fail --location --proto '=https' --tlsv1.2 --retry 2 \
      https://github.com/ggml-org/llama.cpp/releases/download/b13368/llama-b13368-bin-ubuntu-x64.tar.gz -o "$RUNNER_TEMP/llama.tar.gz"
    echo "20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83  $RUNNER_TEMP/llama.tar.gz" | sha256sum -c -
    mkdir "$RUNNER_TEMP/comparator"
    tar -xzf "$RUNNER_TEMP/llama.tar.gz" -C "$RUNNER_TEMP/comparator"
    server=$(find "$RUNNER_TEMP/comparator" -type f -name llama-server -print -quit)
    tokenize=$(find "$RUNNER_TEMP/comparator" -type f -name llama-tokenize -print -quit)
    test -x "$server" && test -x "$tokenize"
    tiny="$RUNNER_TEMP/stories15M-q8_0.gguf"
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 \
      'https://huggingface.co/ggml-org/tiny-llamas/resolve/main/stories15M-q8_0.gguf' -o "$tiny"
    echo "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6  $tiny" | sha256sum -c -
    python3.12 -m venv "$RUNNER_TEMP/sdk-build"
    "$RUNNER_TEMP/sdk-build/bin/python" -m pip install --index-url https://pypi.org/simple --no-deps --only-binary=:all: --require-hashes -r sdk/python/build-requirements.lock -r tests/jsonschema-requirements.lock
    "$RUNNER_TEMP/sdk-build/bin/python" -m pip install --index-url https://pypi.org/simple --no-deps --only-binary=:all: --require-hashes -r tests/jinja-oracle-requirements.lock
    qwen3="$RUNNER_TEMP/Qwen3-0.6B-Q8_0.gguf"
    qwen3sha=9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031
    curl --fail --location --proto '=https' --tlsv1.2 --retry 3 \
      https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/23749fefcc72300e3a2ad315e1317431b06b590a/Qwen3-0.6B-Q8_0.gguf -o "$qwen3"
    test "$(stat -c %s "$qwen3")" = 639446688
    echo "$qwen3sha  $qwen3" | sha256sum -c -
    "$bin" verify-model "$qwen3" "$qwen3sha"
    # Separate explicit matched numerical policy; preserve the historical
    # automatic-backend comparator gate immediately afterward.
    python3 tests/verify_qwen3_avx2_candidate.py --binary "$bin" --binary-sha "$(sha256sum "$bin" | cut -d ' ' -f1)" --model "$qwen3" --hosted-negative docs/evidence/sprint-50-hosted-qwen3-reasoning-negative.json --controlled-full docs/evidence/sprint-57-qwen3-backend-full.json --output "$RUNNER_TEMP/qwen3-avx2-matched.json"
    cat "$RUNNER_TEMP/qwen3-avx2-matched.json"
    python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["qualified_matched_avx2"]' "$RUNNER_TEMP/qwen3-avx2-matched.json"
    ;;
  qwen3-auto)
    server=$(find "$RUNNER_TEMP/comparator" -type f -name llama-server -print -quit)
    test -x "$server"
    python3 tests/verify_qwen3_reasoning.py "$bin" "$server" "$qwen3"
    ;;
  qwen3-post)
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_qwen3_reasoning_http.py "$bin" "$qwen3"
    "$RUNNER_TEMP/sdk-build/bin/python" tests/verify_qwen3_multiturn.py --altra "$bin" --model "$qwen3" --output "$RUNNER_TEMP/qwen3-multiturn.json"
    bash scripts/build-c-abi-v2-linux.sh "$RUNNER_TEMP/qwen3-abi-v2"
    (cd "$RUNNER_TEMP/qwen3-abi-v2" && sha256sum -c SHA256SUMS)
    python3 tests/verify_qwen3_chat_abi.py "$RUNNER_TEMP/qwen3-abi-v2/lib/libaltra_v2.so" "$bin" "$qwen3" "$tiny"
    for repeat in 1 2; do
      "$bin" llama-run-ids "$qwen3" 128 3 q8zen4 9707 > "$RUNNER_TEMP/qwen3-hello"
      printf '%s\n' 1479 198 40 | cmp - "$RUNNER_TEMP/qwen3-hello"
      "$bin" llama-run-ids "$qwen3" 128 3 q8zen4 785 6722 315 9625 374 > "$RUNNER_TEMP/qwen3-case-two"
      printf '%s\n' 12095 13 576 | cmp - "$RUNNER_TEMP/qwen3-case-two"
      "$bin" llama-run-ids "$qwen3" 128 3 q8zen4 16 488 220 16 284 > "$RUNNER_TEMP/qwen3-case-three"
      printf '%s\n' 220 17 11 | cmp - "$RUNNER_TEMP/qwen3-case-three"
    done
    python3 tests/verify_architecture_intake.py --altra "$bin" --model qwen25-05b-q8="$model" --model qwen3-06b-q8="$qwen3"
    python3 tests/verify_architecture_registry.py --altra "$bin" --qwen "$model" --qwen3 "$qwen3"
    python3 tests/verify_dry_run.py --altra "$bin" --qwen3 "$qwen3"
    python3 tests/verify_precision_contract.py --binary "$bin" --tiny "$tiny" --qwen3 "$qwen3"
    ;;
  *) exit 2 ;;
esac
