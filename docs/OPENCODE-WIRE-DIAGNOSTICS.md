# OpenCode S64 structural wire diagnosis

The actual S64 container receipt observed one tool-declared request
refused by the guard, then a tool-free native Chat HTTP 400
`invalid_messages`. Request keys alone cannot determine the cause.

Pinned v2.7.0 official source review:
- [provider](https://github.com/anomalyco/opencode/blob/v2.7.0/packages/ai/src/providers/openai-compatible.ts)
  SHA-256 2a15cd4661b6a7fa51276b37f99ebd164770e32acc9df671c844e8c9b67a75ab
- [protocol serializer](https://github.com/anomalyco/opencode/blob/v2.7.0/packages/ai/src/protocols/openai-chat.ts)
  SHA-256 46d1aab572b160b7dfa3c0573c77954c238f89e8cb6822adb8596b3fdbd1e72d
- [official basic request fixtures](https://github.com/anomalyco/opencode/blob/v2.7.0/packages/ai/test/provider/openai-compatible-chat.test.ts)
  SHA-256 a02da9d9524ad7a39740d74ce22839fced4bc1c4567283e7661af49f2b8b3c0e

The normal plain system/user path emits strings; media/cache-specific
paths can emit content-part arrays. Mid-turn system updates have separate
lowering rules. Therefore arrays are not established as the cause of
this exact failure. The native parser and permission boundary are
unchanged pending measured diagnosis.

Hosted receipt now records only allowlisted role labels, content kinds,
ordered counts, UTF-8 lengths, known extra keys and unknown-field counts
with bounded rows/parts. It never records raw message content, arbitrary
key names, unknown role values or credentials. For tool-free pure
admitted text only, an independent native metadata render/tokenize
command measures exact rendered prompt length or reports refusal; no
weights/inference or request rewriting is undertaken by the diagnostic.
Use the actual next Docker witness to determine whether the exact
failure is a text-part shape, role order, byte bound or token/context
limit before changing any ordinary native policy.
