# Native bounded Jinja template rendering

ALTRA now interprets the actual pinned Qwen2.5 no-tools and SmolLM metadata templates in their ordinary model-native render paths. Their exact existing tokenizer and role/content control-literal validation remain in force. The interpreter is pure BLOOD code without filesystem, shell, environment, network, runtime imports or arbitrary callable effects. It implements literal text, quote-aware `{{ ... }}`, string literals and concatenation, fixed typed message role/content references, finite `for message in messages`, `if/elif/else`, short-circuit Boolean logic and equality, loop first/last and the generation-prompt Boolean. Template whitespace trim markers support ASCII whitespace; source newline normalization matches default Jinja. Comments are ignored. Structural blocks are validated even when skipped. The exact Qwen2 metadata's inactive tool loops/set syntax are structurally recognized, never executed; unsupported active statements/expressions refuse. No general Jinja/filter/namespace/macro/method/tool/media support is claimed. Qwen3/LFM retain the separate existing typed rendering contracts; Tiny has no admitted chat template.

`template-render <model.gguf> <model-SHA> <metadata|variant> <manifest|-> <manifest-SHA|-> <generate|complete> <role> <text>...`

For the model-native default select `metadata - -`. For a named explicit override, use an absolute regular local JSON file with exact SHA-256, e.g.:

```json
{"schema":1,"variants":{"compact":"{% for message in messages %}{{message.role + ': ' + message.content + '\\n'}}{% endfor %}","question":"{% if add_generation_prompt %}Question: {% endif %}{{messages[0].content}}"}}
```

Choose `compact` or `question` and supply the manifest path/digest. One through eight distinct lowercase alias names, manifest at most 32 KiB, each template at most 8 KiB, output at most 16 KiB, depth and fuel caps; no symlinks, includes/imports or alternate template paths. Unsupported active expression and unsupported statement anywhere in an override fail, with no partial stdout. Inputs cannot introduce re-evaluated expressions. Named overrides are explicitly **render only**: they do not change model generation/template tokenization admission, model state, default metadata or any file. Caller must choose an actual compatible format before using rendered bytes elsewhere. Model SHA and metadata/tokenizer profile are verified; no weights mapped by the command.

Independent qualification uses exact official PyPI Jinja2 and MarkupSafe wheels, a sandbox with default newline behavior, actual GGUF metadata and named harmless fixture templates. Pin the wheels in `docs/jinja-oracle-wheel-lock.json` and install in a disposable target offline with `tests/jinja-oracle-requirements.lock` (`pip install --no-index --no-deps --require-hashes --find-links "$WHEELHOUSE" --target "$TARGET" -r tests/jinja-oracle-requirements.lock`). Then run:

```sh
PYTHONPATH="$TARGET" python3 tests/verify_native_jinja_subset.py "$ALTRA_BIN" "$QWEN_GGUF" "$SMOL_GGUF" "$TINY_GGUF"
```

Actual ordinary bytes and decoded native token IDs must match the independent oracle; hostile override tests are submitted only to the native interpreter, never evaluated by the oracle. Named variants are compared byte-for-byte; invalid digest, duplicate names, unknown variant, symlink, controls and oversized output refuse. This is a genuine supported interpreter subset, not evidence of universal Jinja or arbitrary tool role rendering.
