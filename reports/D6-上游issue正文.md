> **历史归档（2026-11-17）**：上游 issue 纯正文留档；状态见
> [`D6-上游issue草稿.md`](D6-上游issue草稿.md)。

### Summary

Every image-to-image call on the OpenRouter provider fails with HTTP 400. `openrouterAdapter`
builds `input_references` entries without the required `type` discriminator, so OpenRouter's
request validation rejects the body. Text-to-image (no `image`) is unaffected.

Reproduced on `0.1.16` (installed) and confirmed still present in `0.1.24` (npm `latest`) and on
`master` (`packages/pi-image-gen/src/providers/openrouter.ts`).

### Repro

- `pi` 0.86.1, macOS, `pi-image-gen.defaultModel = openrouter/openai/gpt-5.4-image-2`
- Tool call: `image_generate({ prompt: "…", image: ["ref.png"] })` where `ref.png` is a regular
  file inside cwd (768×512 PNG)
- Result: `image_generate failed: OpenRouter HTTP 400 (bad-request)`
- The same call without `image` succeeds

### Root cause

`src/providers/openrouter.ts`:

```ts
if (inputs && inputs.length > 0) {
  body.input_references = inputs.map((input) => ({
    image_url: { url: toDataUri(input) },   // ← missing `type`
  }));
}
```

OpenRouter's documented shape (https://openrouter.ai/docs/guides/overview/multimodal/image-generation)
requires a `type` discriminator:

```json
{
  "model": "openai/gpt-image-2",
  "prompt": "make this scene look like a watercolor painting",
  "input_references": [
    { "type": "image_url", "image_url": { "url": "https://example.com/photo.jpg" } }
  ]
}
```

Raw server response for the current payload:

```json
{"success":false,"error":{"name":"ZodError","message":"[
  {\"code\":\"invalid_value\",\"values\":[\"image_url\"],
   \"path\":[\"input_references\",0,\"type\"],
   \"message\":\"Invalid input: expected \\\"image_url\\\"\"}]"}}
```

### A/B proof

Same model, same `data:image/png;base64,…` URL, only the `type` field differs:

| variant | `input_references[0]` | result |
| --- | --- | --- |
| A (current) | `{"image_url":{"url":"data:…"}}` | **HTTP 400** (ZodError above) |
| B (docs) | `{"type":"image_url","image_url":{"url":"data:…"}}` | **HTTP 200**, image returned |

### Fix

```diff
     body.input_references = inputs.map((input) => ({
+      type: 'image_url',
       image_url: { url: toDataUri(input) },
     }));
```

Note: the unit test added in #70 encodes the current (rejected) shape, so it needs updating too.

### Not the model's fault

`GET https://openrouter.ai/api/v1/images/models` reports
`supported_parameters.input_references = {"type":"range","min":0,"max":16}` and
`architecture.input_modalities` includes `image` for `openai/gpt-5.4-image-2`.

### Environment

pi 0.86.1 · pi-image-gen 0.1.16 (and 0.1.24 dist) · macOS · OpenRouter provider.
Workaround in the meantime: patch `dist/providers/openrouter.js` to add `type: 'image_url'`.
