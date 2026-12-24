from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
PACKAGE = ROOT / "agent" / "extensions" / "image-gen"


@unittest.skipUnless(NODE, "node not installed")
class ImageGenVendorBillingTest(unittest.TestCase):
    def run_node(self, script: str, *args: str) -> dict:
        result = subprocess.run(
            [str(NODE), "--input-type=module", "-", *args],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        return json.loads(result.stdout)

    def test_parser_whitelists_provider_billing(self) -> None:
        script = r"""
import { parseImagesResponse } from './agent/extensions/image-gen/dist/providers/openai.js';
const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const body = {
  data: [{b64_json: png, media_type: 'image/png'}],
  usage: {
    prompt_tokens: 20, completion_tokens: 196, total_tokens: 216,
    cost: 0.00604, is_byok: false,
    completion_tokens_details: {image_tokens: 196},
    secret_future_field: 'must-not-leak'
  },
  another_secret: 'must-not-leak'
};
const res = new Response(JSON.stringify(body), {status: 200, headers: {'content-type':'application/json'}});
const provider = {id:'openrouter', name:'OpenRouter', builtIn:true};
const out = await parseImagesResponse(res, 'https://openrouter.ai/api/v1/images', provider);
console.log(JSON.stringify({n:out.length, billing:out.billing}));
"""
        result = self.run_node(script)
        self.assertEqual(result["n"], 1)
        self.assertEqual(result["billing"]["cost"], 0.00604)
        self.assertEqual(result["billing"]["currency"], "USD")
        self.assertEqual(result["billing"]["usage"]["imageTokens"], 196)
        self.assertNotIn("secret", json.dumps(result).lower())

    def test_generate_success_and_local_error_both_preserve_billing(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        output = Path(tmp.name) / "images"
        blocked = Path(tmp.name) / "not-a-directory"
        blocked.write_text("x", encoding="utf-8")
        script = r"""
import { generateImage } from './agent/extensions/image-gen/dist/generate.js';
import { billingForError } from './agent/extensions/image-gen/dist/errors.js';
const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const payload = {data:[{b64_json:png,media_type:'image/png'}], usage:{prompt_tokens:20,completion_tokens:196,total_tokens:216,cost:0.00604,is_byok:false,completion_tokens_details:{image_tokens:196}}};
const fetchImpl = async () => new Response(JSON.stringify(payload), {status:200,headers:{'content-type':'application/json'}});
const settings = {defaultModel:'openrouter/minimax/minimax-h3-image-highspeed',providers:{openrouter:{apiKey:'test-only'}}};
const ok = await generateImage({prompt:'safe',size:'1024x1024',outputDir:process.argv[2],filename:'x'}, {cwd:process.cwd(),settings,fetchImpl});
let failed;
try { await generateImage({prompt:'safe',size:'1024x1024',outputDir:process.argv[3],filename:'x'}, {cwd:process.cwd(),settings,fetchImpl}); }
catch (error) { failed = billingForError(error); }
console.log(JSON.stringify({ok:ok.billing, failed, path:ok.images[0].path}));
"""
        result = self.run_node(script, str(output), str(blocked))
        self.assertEqual(result["ok"]["cost"], 0.00604)
        self.assertEqual(result["failed"]["cost"], 0.00604)
        self.assertTrue(Path(result["path"]).is_file())

    def test_billed_but_unusable_provider_result_preserves_billing(self) -> None:
        script = r"""
import { parseImagesResponse } from './agent/extensions/image-gen/dist/providers/openai.js';
import { billingForError } from './agent/extensions/image-gen/dist/errors.js';
const body = {data:[null, {unexpected:true}], usage:{cost:0.0049,is_byok:false}};
const res = new Response(JSON.stringify(body), {status:200,headers:{'content-type':'application/json'}});
const provider = {id:'openrouter',name:'OpenRouter',builtIn:true};
let billing;
try { await parseImagesResponse(res, 'https://openrouter.ai/api/v1/images', provider); }
catch (error) { billing = billingForError(error); }
console.log(JSON.stringify({billing}));
"""
        result = self.run_node(script)
        self.assertEqual(result["billing"]["cost"], 0.0049)
        self.assertEqual(result["billing"]["source"], "provider_reported")

    def test_unexpected_local_error_is_sanitized_and_preserves_billing(self) -> None:
        script = r"""
import { generateImage } from './agent/extensions/image-gen/dist/generate.js';
import { billingForError, errorMessageForUser, toLogSummary } from './agent/extensions/image-gen/dist/errors.js';
const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const payload = {data:[{b64_json:png}],usage:{cost:0.0049,is_byok:false}};
const fetchImpl = async () => new Response(JSON.stringify(payload), {status:200,headers:{'content-type':'application/json'}});
const settings = {defaultModel:'openrouter/minimax/minimax-h3-image-highspeed',providers:{openrouter:{apiKey:'test-only'}}};
let error;
try { await generateImage({prompt:'safe',size:'1024x1024'}, {cwd:process.cwd(),settings,fetchImpl,now:()=>null}); }
catch (caught) { error = caught; }
console.log(JSON.stringify({billing:billingForError(error),message:errorMessageForUser(error),log:toLogSummary(error)}));
"""
        result = self.run_node(script)
        self.assertEqual(result["billing"]["cost"], 0.0049)
        rendered = json.dumps(result).lower()
        self.assertNotIn("secret path", rendered)
        self.assertNotIn("signed token", rendered)

    def test_production_route_with_reference_and_frozen_model(self) -> None:
        script = r"""
import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { loadImageGenSettings } from './agent/extensions/image-gen/dist/config.js';
import { generateImage } from './agent/extensions/image-gen/dist/generate.js';
const cwd = process.argv[2];
const previous = 'openrouter/openai/gpt-5.4-image-2';
const next = 'openrouter/minimax/minimax-h3-image-highspeed';
const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
mkdirSync(join(cwd,'.pi'));
writeFileSync(join(cwd,'.pi/settings.json'), JSON.stringify({
  'pi-image-gen': { defaultModel: next, providers: {openrouter: {apiKey:'test-only'}} }
}));
writeFileSync(join(cwd,'reference.png'), Buffer.from(png,'base64'));
const routes = [];
delete process.env.PI_FACTORY_IMAGE_MODEL;
for (const expected of [next, previous]) {
    if (expected === previous) process.env.PI_FACTORY_IMAGE_MODEL = previous;
    const settings = loadImageGenSettings(cwd, true);
    assert.equal(settings.defaultModel, expected);
    const fetchImpl = async (url, init) => {
        const body = JSON.parse(init.body);
        assert.equal(new URL(url).pathname, '/api/v1/images');
        assert.equal(body.model, expected.slice('openrouter/'.length));
        assert.equal(body.input_references[0].type, 'image_url');
        assert.equal(body.size, '1600x784');
        routes.push(body.model);
        return new Response(JSON.stringify({data:[{b64_json:png}]}), {status:200,headers:{'content-type':'application/json'}});
    };
    const result = await generateImage({prompt:'test',size:'1600x784',image:['reference.png']},
                                       {cwd, settings, fetchImpl});
    assert.equal(result.model, expected);
}
console.log(JSON.stringify({routes}));
"""
        with tempfile.TemporaryDirectory() as cwd:
            result = self.run_node(script, cwd)
        self.assertEqual(result["routes"], ["minimax/minimax-h3-image-highspeed", "openai/gpt-5.4-image-2"])

    def test_reference_discriminator_patch_remains(self) -> None:
        source = (PACKAGE / "dist" / "providers" / "openrouter.js").read_text(encoding="utf-8")
        self.assertIn("type: 'image_url'", source)
        self.assertIn("parseImagesResponse", source)

    def test_image_generate_batch_concurrency_isolation_and_billing_whitelist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shim = Path(tmp) / "pi-ai-shim.mjs"
            shim.write_text(
                "export const StringEnum = (values, opts = {}) => ({ type: 'string', enum: [...values], ...opts });\n",
                encoding="utf-8",
            )
            script = r"""
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';

const require = createRequire(import.meta.url);
const { createJiti } = require('./agent/runtime/node_modules/jiti/lib/jiti.cjs');
const jiti = createJiti(import.meta.url, {
  alias: {
    'typebox': resolve('./agent/runtime/node_modules/typebox/build/index.mjs'),
    '@earendil-works/pi-ai': process.argv[2],
  },
});
const mod = await jiti.import('./agent/extensions/image-gen/dist/index.js');
const { ImageGenError } = await jiti.import('./agent/extensions/image-gen/dist/errors.js');

// 1) Extension registers both image_generate and image_generate_batch
const tools = new Map();
const handlers = new Map();
mod.default({
  registerTool(def) { tools.set(def.name, def); },
  on(event, fn) { handlers.set(event, fn); },
  registerCommand() {},
});
await handlers.get('session_start')({}, { cwd: process.cwd() });
assert.ok(tools.has('image_generate'));
assert.ok(tools.has('image_generate_batch'));

// 2) Concurrent worker pool respects concurrency=2, isolates failures, preserves billingForError
let inFlight = 0;
let maxInFlight = 0;
const billing = (cost) => ({
  schemaVersion: 1, currency: 'USD', cost, source: 'provider_reported', isByok: false,
});
const items = [
  { prompt: 'a' },
  { prompt: 'b' },
  { prompt: 'c' },
  { prompt: 'd' },
];
const partial = await mod.runImageBatch(items, 2, async (item, index) => {
  inFlight++;
  if (inFlight > maxInFlight) maxInFlight = inFlight;
  await new Promise((r) => setTimeout(r, 20));
  inFlight--;
  if (index === 1) {
    throw new ImageGenError('disk write failed', 'local write error', billing(0.0049));
  }
  if (index === 2) {
    throw new Error('secret-token-should-never-leak https://signed.example/?token=SECRET');
  }
  return {
    model: 'openrouter/minimax/minimax-h3-image-highspeed',
    provider: 'OpenRouter',
    images: [{ path: `/safe/img-${index}.png`, mimeType: 'image/png' }],
    billing: billing(0.00604),
  };
}, 'openrouter/minimax/minimax-h3-image-highspeed');

assert.equal(maxInFlight, 2);
assert.equal(partial.isError, undefined);
assert.equal(partial.details.total, 4);
assert.equal(partial.details.succeeded, 2);
assert.equal(partial.details.failed, 2);
assert.equal(partial.details.billings.length, 3);
assert.deepEqual(partial.details.billings.map((b) => b.cost), [0.00604, 0.0049, 0.00604]);
const serialized = JSON.stringify(partial);
assert.ok(!serialized.includes('SECRET'));
assert.ok(!serialized.includes('secret-token'));

// 3) All-failed batch sets isError=true while still preserving billings[]
const allFail = await mod.runImageBatch([{ prompt: 'x' }, { prompt: 'y' }], 4, async () => {
  throw new ImageGenError('post-bill fail', 'post-bill fail', billing(0.005));
}, 'openrouter/minimax/minimax-h3-image-highspeed');
assert.equal(allFail.isError, true);
assert.equal(allFail.details.succeeded, 0);
assert.equal(allFail.details.failed, 2);
assert.equal(allFail.details.billings.length, 2);

console.log(JSON.stringify({ ok: true, maxInFlight, billings: partial.details.billings.length }));
"""
            result = self.run_node(script, str(shim))
            self.assertTrue(result["ok"])
            self.assertEqual(result["maxInFlight"], 2)
            self.assertEqual(result["billings"], 3)

    def test_openrouter_pixel_size_required_and_budget_guarded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shim = Path(tmp) / "pi-ai-shim.mjs"
            shim.write_text(
                "export const StringEnum = (values, opts = {}) => ({ type: 'string', enum: [...values], ...opts });\n",
                encoding="utf-8",
            )
            script = r"""
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';

const require = createRequire(import.meta.url);
const { createJiti } = require('./agent/runtime/node_modules/jiti/lib/jiti.cjs');
const jiti = createJiti(import.meta.url, {
  alias: {
    'typebox': resolve('./agent/runtime/node_modules/typebox/build/index.mjs'),
    '@earendil-works/pi-ai': process.argv[2],
  },
});
const mod = await jiti.import('./agent/extensions/image-gen/dist/index.js');
const { generateImage } = await jiti.import('./agent/extensions/image-gen/dist/generate.js');
const MODEL = 'openrouter/minimax/minimax-h3-image-highspeed';
process.env.PI_FACTORY_IMAGE_MODEL = MODEL;

const tools = new Map(), handlers = new Map(), commands = new Map();
mod.default({
  registerTool(def) { tools.set(def.name, def); },
  on(event, fn) { handlers.set(event, fn); },
  registerCommand(name, def) { commands.set(name, def); },
});
await handlers.get('session_start')({}, { cwd: process.argv[3] });
assert.ok(tools.get('image_generate').parameters.required?.includes('size'));
assert.ok(tools.get('image_generate_batch').parameters.properties.items.items.required?.includes('size'));
assert.ok(tools.get('image_generate').promptGuidelines.some((g) => g.includes('image_generate_batch.items')));

const settings = { defaultModel: MODEL, providers: { openrouter: { apiKey: 'test-only' } } };
const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
let fetchCalls = 0;
const sentSizes = [];
const fetchImpl = async (_url, init) => {
  fetchCalls++;
  sentSizes.push(JSON.parse(init.body).size);
  return new Response(JSON.stringify({
    data: [{ b64_json: png, media_type: 'image/png' }],
    usage: { cost: 0.04, is_byok: false, completion_tokens_details: { image_tokens: 4096 } },
  }), { status: 200, headers: { 'content-type': 'application/json' } });
};

for (const bad of [undefined, '', '4K', 'auto', '4096x4096', '5856x2880', '3072x5472', '2048x2048', '100x100']) {
  const params = bad === undefined
    ? { prompt: 'x', outputDir: process.argv[3] }
    : { prompt: 'x', size: bad, outputDir: process.argv[3] };
  await assert.rejects(() => generateImage(params, { cwd: process.argv[3], settings, fetchImpl }), /size/i);
}
assert.equal(fetchCalls, 0);

const batch = await mod.runImageBatch([
  { prompt: 'a', outputDir: process.argv[3], filename: 'miss' },
  { prompt: 'b', size: '4096x4096', outputDir: process.argv[3], filename: 'too-big' },
  { prompt: 'c', size: '1024x1024', outputDir: process.argv[3], filename: 'sym' },
  { prompt: 'd', size: '1080x1920', outputDir: process.argv[3], filename: 'bg' },
  { prompt: 'e', size: ' 1600X784 ', outputDir: process.argv[3], filename: 'poster' },
], 3, (item) => generateImage(item, { cwd: process.argv[3], settings, fetchImpl }), MODEL);
assert.equal(batch.details.succeeded, 3);
assert.equal(batch.details.failed, 2);
assert.equal(fetchCalls, 3);
assert.deepEqual(sentSizes.sort(), ['1024x1024', '1080x1920', '1600x784']);

const nonOrSettings = { defaultModel: 'gpt-image-2', providers: { openai: { apiKey: 'test-only' } } };
await generateImage({ prompt: 'ok', outputDir: process.argv[3], filename: 'openai' }, { cwd: process.argv[3], settings: nonOrSettings, fetchImpl });
assert.equal(fetchCalls, 4);
assert.equal(commands.has('image-gen'), true);
console.log(JSON.stringify({ ok: true, fetchCalls, sentSizes }));
"""
            result = self.run_node(script, str(shim), tmp)
            self.assertTrue(result["ok"])
            self.assertEqual(result["fetchCalls"], 4)

    def test_image_generate_batch_retries_transient_errors_and_accumulates_billing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shim = Path(tmp) / "pi-ai-shim.mjs"
            shim.write_text(
                "export const StringEnum = (values, opts = {}) => ({ type: 'string', enum: [...values], ...opts });\n",
                encoding="utf-8",
            )
            script = r"""
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';

const require = createRequire(import.meta.url);
const { createJiti } = require('./agent/runtime/node_modules/jiti/lib/jiti.cjs');
const jiti = createJiti(import.meta.url, {
  alias: {
    'typebox': resolve('./agent/runtime/node_modules/typebox/build/index.mjs'),
    '@earendil-works/pi-ai': process.argv[2],
  },
});
const mod = await jiti.import('./agent/extensions/image-gen/dist/index.js');
const { ImageGenError } = await jiti.import('./agent/extensions/image-gen/dist/errors.js');

const billing = (cost) => ({
  schemaVersion: 1, currency: 'USD', cost, source: 'provider_reported', isByok: false,
});

const counts = [0, 0, 0];
const items = [{ prompt: 'transient-429' }, { prompt: 'transient-503-billed' }, { prompt: 'permanent-400' }];
const res = await mod.runImageBatch(
  items,
  3,
  async (_item, idx) => {
    counts[idx]++;
    if (idx === 0) {
      if (counts[idx] < 3) {
        throw new ImageGenError('rate limited', 'OpenRouter HTTP 429 (rate-limit)');
      }
      return { model: 'm', provider: 'OpenRouter', images: [{ path: '/p0.png' }], billing: billing(0.03) };
    }
    if (idx === 1) {
      if (counts[idx] === 1) {
        throw new ImageGenError('server fail', 'OpenRouter HTTP 503 (server-error)', billing(0.01));
      }
      return { model: 'm', provider: 'OpenRouter', images: [{ path: '/p1.png' }], billing: billing(0.02) };
    }
    throw new ImageGenError('bad request', 'OpenRouter HTTP 400 (bad-request)');
  },
  'm',
  { retryDelaysMs: [1, 1] },
);

assert.deepEqual(counts, [3, 2, 1]);
assert.equal(res.details.succeeded, 2);
assert.equal(res.details.failed, 1);
assert.equal(res.details.results[0].attempts, 3);
assert.equal(res.details.results[1].attempts, 2);
assert.equal(res.details.results[2].attempts, undefined);
// 计费账本严格保留所有已扣费尝试（0.03 + 0.01 + 0.02）
assert.deepEqual(res.details.billings.map((b) => b.cost), [0.03, 0.01, 0.02]);
console.log(JSON.stringify({ ok: true, counts, costs: res.details.billings.map((b) => b.cost) }));
"""
            result = self.run_node(script, str(shim))
            self.assertTrue(result["ok"])
            self.assertEqual(result["counts"], [3, 2, 1])
            self.assertEqual(result["costs"], [0.03, 0.01, 0.02])


if __name__ == "__main__":
    unittest.main()
