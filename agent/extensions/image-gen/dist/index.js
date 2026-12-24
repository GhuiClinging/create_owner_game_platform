import { isProjectTrusted } from '@amaster.ai/pi-shared/settings';
import { StringEnum } from '@earendil-works/pi-ai';
import { Type } from 'typebox';
import { capabilitySizeDescription, hasAspectRatioKnob, hasImageSizeKnob, referenceImageDescription, } from './capabilities.js';
import { listConfiguredProviders, listKnownModelIds, loadImageGenSettings, resolveModel, } from './config.js';
import { billingForError, errorMessageForUser, toLogSummary } from './errors.js';
import { generateImage } from './generate.js';
export { loadImageGenSettings, resolveModel } from './config.js';
export { errorMessageForUser, toLogSummary } from './errors.js';
export { generateImage } from './generate.js';
/**
 * Quality levels advertised for providers whose `quality` vocabulary we have
 * verified: the built-in OpenAI gpt-image and OpenRouter image APIs. This is
 * deliberately NOT applied by wire format — a custom OpenAI-compatible provider
 * may use a different vocabulary (e.g. DALL·E 3 uses "standard"/"hd") or none at
 * all, so matching `api: "openai"` does not imply these values. See
 * {@link resolveImageToolCapabilities}.
 */
export const QUALITY_VALUES = ['low', 'medium', 'high', 'auto'];
export const BATCH_MAX_ITEMS = 16;
export const BATCH_DEFAULT_CONCURRENCY = 4;
export const BATCH_MAX_CONCURRENCY = 6;
export const BATCH_TRANSIENT_RETRY_DELAYS_MS = [1500, 3000];
export default function piImageGenExtension(pi) {
    let settings = {};
    let sessionCwd = process.cwd();
    // Single generate path shared by the tool's execute() and the /image-gen
    // generate command, so options construction and signal wiring can't drift
    // between the two. Callers layer their own result formatting / error surface
    // on top (a tool result vs. a UI notification).
    const runGenerate = (params, cwd, signal) => {
        const opts = { cwd, settings };
        if (signal)
            opts.signal = signal;
        return generateImage(params, opts);
    };
    // Register (or re-register) the tool with a schema shaped for the currently
    // configured provider. `registerTool` is keyed by name, so a repeat call
    // overwrites the previous definition — we call this on session_start (once
    // settings are loaded) and again after `/image-gen reload`, so the parameter
    // set always reflects the active model. Notably, `quality` only appears for
    // providers whose API honors it; the model never sees a no-op knob it would
    // otherwise have to reason about.
    const registerImageTool = () => {
        const caps = resolveImageToolCapabilities(settings);
        pi.registerTool({
            name: 'image_generate',
            label: 'ImageGen',
            description: 'Generate or edit images. The image model is fixed by the production configuration for this session (this tool does not accept a model parameter). Pass `image` to do image-to-image / edit / style transfer / character preservation: a regular image file inside the session cwd (absolute or relative) or a public http(s) URL. To iterate on a previous result, pass its file path back when it is inside cwd. Do NOT pass base64 or data: URIs — write bytes to a file under cwd first. Saves the output to disk and returns the absolute path(s). When reporting the result to the user, render each generated image as inline markdown — copy the `![alt](…)` line(s) from the tool result verbatim so the UI can display it; do not just paste the bare path. Run /image-gen list to see the active model.',
            promptSnippet: 'Generate or edit raster images (photos, illustrations, textures, mockups). Not for icons/logos/diagrams that should be repo-native SVG/CSS/canvas.',
            promptGuidelines: buildImageGuidelines(caps),
            parameters: buildImageToolParameters(caps),
            async execute(_toolCallId, rawParams, signal, _onUpdate, ctx) {
                const params = rawParams;
                const cwd = ctx?.cwd ?? sessionCwd;
                try {
                    const result = await runGenerate(params, cwd, signal);
                    return {
                        content: [{ type: 'text', text: formatToolResultText(result) }],
                        details: result,
                    };
                }
                catch (error) {
                    // Both surfaces are sanitized (see errors.ts): errorMessageForUser
                    // returns an ImageGenError's vetted, body-free hint (and a generic
                    // sentence for any unexpected throw), while toLogSummary gives stderr a
                    // terse category. Neither echoes a raw fs/fetch error or response body.
                    console.error(`[pi-image-gen] image_generate failed: ${toLogSummary(error)}`);
                    const billing = billingForError(error);
                    return {
                        content: [
                            {
                                type: 'text',
                                text: `image_generate failed: ${errorMessageForUser(error)}`,
                            },
                        ],
                        details: billing ? { billing } : undefined,
                        isError: true,
                    };
                }
            },
        });
        pi.registerTool({
            name: 'image_generate_batch',
            label: 'ImageGenBatch',
            description: `Generate or edit 1 to ${BATCH_MAX_ITEMS} distinct images concurrently (default concurrency ${BATCH_DEFAULT_CONCURRENCY}, max ${BATCH_MAX_CONCURRENCY}). Uses the session's fixed image model. Each item accepts the same parameters as image_generate. A single item failure never aborts sibling items; every item's sanitized result and provider billing is preserved in details.`,
            promptSnippet: `Generate multiple distinct raster images concurrently (1-${BATCH_MAX_ITEMS} items, default ${BATCH_DEFAULT_CONCURRENCY} parallel workers) in one tool call.`,
            promptGuidelines: [
                ...buildImageGuidelines(caps),
                `Use image_generate_batch when generating 2 to ${BATCH_MAX_ITEMS} distinct assets (e.g. store posters, backgrounds, symbols, buttons) so they run concurrently. Lower concurrency to 2 or 1 if the provider rate-limits.`,
            ],
            parameters: buildImageBatchParameters(caps),
            async execute(_toolCallId, rawParams, signal, _onUpdate, ctx) {
                const cwd = ctx?.cwd ?? sessionCwd;
                const items = Array.isArray(rawParams?.items) ? rawParams.items : [];
                const defaultModel = settings.defaultModel?.trim() ?? '';
                if (items.length < 1 || items.length > BATCH_MAX_ITEMS) {
                    return {
                        content: [
                            {
                                type: 'text',
                                text: `image_generate_batch failed: items must contain 1 to ${BATCH_MAX_ITEMS} entries (got ${items.length}).`,
                            },
                        ],
                        details: {
                            total: 0,
                            succeeded: 0,
                            failed: 0,
                            model: defaultModel,
                            results: [],
                            billings: [],
                        },
                        isError: true,
                    };
                }
                return runImageBatch(items, rawParams?.concurrency, (item) => runGenerate(item, cwd, signal), defaultModel, { signal });
            },
        });
    };
    pi.on('session_start', async (_event, ctx) => {
        sessionCwd = ctx.cwd;
        settings = loadImageGenSettings(ctx.cwd, isProjectTrusted(ctx));
        registerImageTool();
    });
    pi.registerCommand('image-gen', {
        description: 'pi-image-gen: /image-gen [list|reload|generate <prompt>]',
        handler: async (args, ctx) => {
            const raw = (args ?? '').trim();
            const tokens = raw.split(/\s+/).filter(Boolean);
            if (tokens[0] === 'reload') {
                settings = loadImageGenSettings(ctx.cwd, isProjectTrusted(ctx));
                // Re-register so the schema (e.g. whether `quality` is exposed) tracks
                // the newly loaded model, not just the settings read at execute time.
                registerImageTool();
                ctx.ui.notify('pi-image-gen settings reloaded.', 'info');
                return;
            }
            if (tokens[0] === 'generate') {
                const prompt = raw.slice(tokens[0].length).trim();
                if (!prompt) {
                    ctx.ui.notify('Usage: /image-gen generate <prompt>', 'error');
                    return;
                }
                const cwd = ctx.cwd ?? sessionCwd;
                try {
                    const cmdCaps = resolveImageToolCapabilities(settings);
                    const cmdParams = cmdCaps.api === 'openrouter' && !(cmdCaps.model && hasAspectRatioKnob(cmdCaps.model))
                        ? { prompt, size: '1024x1024' }
                        : { prompt };
                    const result = await runGenerate(cmdParams, cwd, ctx.signal);
                    // notify() renders as a plain status line, not markdown — surface a
                    // readable path summary here rather than `![](…)` image syntax (which
                    // would show up literally). The tool path keeps markdown for the LLM.
                    ctx.ui.notify(formatCommandSummary(result), 'info');
                }
                catch (error) {
                    // Terse category summary to stderr; the notify surface gets the fuller
                    // (still body-free) sanitized message. See execute() and errors.ts.
                    console.error(`[pi-image-gen] /image-gen generate failed: ${toLogSummary(error)}`);
                    ctx.ui.notify(`image generation failed: ${errorMessageForUser(error)}`, 'error');
                }
                return;
            }
            const providers = listConfiguredProviders(settings);
            const defaultModel = settings.defaultModel?.trim();
            let activeLine = `Default model: ${defaultModel ?? '(not set — check models.image_gen in the production configuration)'}`;
            if (defaultModel) {
                const resolved = resolveModel(defaultModel, settings);
                if ('error' in resolved) {
                    activeLine += `\n  ! ${resolved.error}`;
                }
                else {
                    const provider = resolved.provider;
                    const keyOk = Boolean(provider.apiKey);
                    activeLine += `\n  routes to: ${provider.id} [${provider.api}] ${provider.builtIn ? '' : '(custom) '}${keyOk ? 'apiKey: set' : 'apiKey: MISSING'}`;
                }
            }
            const lines = [
                activeLine,
                `Output dir: ${settings.outputDir ?? '.pi/images'}`,
                '',
                'Configured providers:',
                ...(providers.length
                    ? providers.map((p) => {
                        const tags = [`[${p.api}]`];
                        if (!p.builtIn)
                            tags.push('(custom)');
                        if (p.catchAll)
                            tags.push('(catch-all — accepts any model)');
                        else if (p.modelCount > 0)
                            tags.push(`(${p.modelCount} model${p.modelCount === 1 ? '' : 's'})`);
                        return `  - ${p.id} ${tags.join(' ')}`;
                    })
                    : [
                        '  (none — set OPENAI_API_KEY / GEMINI_API_KEY / DASHSCOPE_API_KEY / OPENROUTER_API_KEY / ARK_API_KEY)',
                    ]),
                '',
                'Built-in models:',
                ...listKnownModelIds().map((m) => `  - ${m}`),
            ];
            ctx.ui.notify(lines.join('\n'), 'info');
        },
    });
}
/**
 * The `low`/`medium`/`high`/`auto` vocabulary is specific to OpenAI's **gpt-image**
 * family. Other OpenAI-wire models served under the same API use a different
 * vocabulary — DALL·E 3, for instance, takes `standard`/`hd` — so matching the
 * wire format (or even the built-in `openai` provider) is not enough; we must
 * see a gpt-image model id.
 *
 * This holds for two routes to gpt-image:
 *   - the built-in OpenAI provider (remote id `gpt-image-2`), and
 *   - OpenRouter, whose remote id embeds the underlying model (`openai/gpt-image-2`).
 *
 * It deliberately excludes `openai/dall-e-3` (built-in openai, but non-gpt-image)
 * and OpenRouter routes to non-OpenAI models (`bytedance-seed/seedream-4.5`, …).
 */
function honorsGptImageQuality(api, remoteId) {
    if (api !== 'openai' && api !== 'openrouter')
        return false;
    return /(?:^|\/)gpt-image/i.test(remoteId);
}
/**
 * Derive the provider-dependent schema shape from settings.
 *
 * `quality` is exposed (as a constrained enum) ONLY when the resolved model is a
 * built-in-routed OpenAI gpt-image model — via the built-in `openai` provider or
 * OpenRouter (see {@link honorsGptImageQuality}). For everything else — Gemini,
 * DashScope/Qwen, Ark/Seedream (no such knob), non-gpt-image OpenAI models like
 * DALL·E 3 (different vocabulary), and any custom provider (unknown vocabulary) —
 * `quality` is omitted so the model never sees a knob whose legal values we can't
 * guarantee. When the default model is unset or fails to resolve, we fall back to
 * the fully-featured schema so the tool stays usable and `execute` can surface a
 * friendly config error.
 */
export function resolveImageToolCapabilities(settings) {
    const defaultModel = settings.defaultModel?.trim();
    if (!defaultModel)
        return { api: null, quality: QUALITY_VALUES, model: null };
    const resolved = resolveModel(defaultModel, settings);
    if ('error' in resolved)
        return { api: null, quality: QUALITY_VALUES, model: null };
    const { provider } = resolved;
    const quality = provider.builtIn && honorsGptImageQuality(provider.api, resolved.remoteId)
        ? QUALITY_VALUES
        : null;
    return { api: provider.api, quality, model: resolved.capabilities ?? null };
}
/**
 * Fallback description for the `size` parameter when the active model has no
 * capability contract (custom providers without a registry match). Models
 * with a contract get a precise description from {@link capabilitySizeDescription}.
 */
export function sizeDescription(api) {
    if (api === 'ark') {
        return 'Image size such as "2048x2048". Seedream 5.0 / 5.0-lite / 4.5 require 2K or larger — "1024x1024" fails with InvalidParameter; only Seedream 4.0 accepts 1K sizes.';
    }
    if (api === 'openrouter') {
        return 'Required pixel size "<width>x<height>" matching the target asset (recommended: "1024x1024" for icons/symbols/cards, "1536x864" or "864x1536" or "1080x1920" for backgrounds, "768x1152" or "1152x768" for portraits/panels, "1600x784" for store posters). Aspect ratio must be within 1:3..3:1; max 2048px per edge and <= 2,200,000 total pixels (4K rejected); smaller valid-ratio sizes are transparently upscaled to ~1K.';
    }
    return 'Image size hint such as "1024x1024". Provider-specific; ignored if unsupported.';
}
/** Capability-independent part of the `image` parameter description. */
const IMAGE_PARAM_BASE = 'Optional reference image(s) for image-to-image / edit / style transfer / character preservation. Each entry MUST be either (a) a regular image file inside the session cwd — absolute or relative — or (b) a public http(s) URL. Symlinks, Base64 strings, and data: URIs are rejected; write raw image bytes to a file under cwd first. For a single image pass ["path"]. Multi-image conditioning is supported by OpenAI gpt-image-2, Gemini, and Qwen sync models. To iterate on a previous output inside cwd, pass that file path here.';
/**
 * Build the `image_generate` parameter schema for the resolved capabilities.
 * The invariant params are always present; everything else is shaped by the
 * active model's contract so the LLM sees exactly the knobs the provider
 * honors, with the documented values as ADVICE in enums and descriptions:
 * - `size` carries the model's documented form and limits in its description
 *   (never a schema pattern — the provider validates; private deployments may
 *   diverge from the cloud docs) and is hidden for Gemini-style models;
 * - `aspectRatio` / `imageSize` appear only for models that honor them
 *   (imageSize only when more than one tier exists);
 * - `n` carries the documented ceiling in its description (no `maximum`) and
 *   is hidden for models with no count knob;
 * - `image` spells out the model's documented reference-image contract;
 * - `quality` appears only when {@link resolveImageToolCapabilities} says the
 *   active provider honors it.
 */
export function buildImageToolParameters(caps) {
    const model = caps.model;
    const aspectRatios = model && hasAspectRatioKnob(model) ? model.aspectRatios : undefined;
    const tieredImageSizes = model && hasImageSizeKnob(model) ? model.imageSizes : undefined;
    const showSize = !aspectRatios;
    const sizeText = showSize
        ? ((model ? capabilitySizeDescription(model) : null) ?? sizeDescription(caps.api))
        : null;
    return Type.Object({
        prompt: Type.String({
            description: 'Describe the subject, intended use, composition, and constraints. For edits, specify what changes and what must stay unchanged.',
        }),
        image: Type.Optional(Type.Array(Type.String(), {
            description: model
                ? `${IMAGE_PARAM_BASE} ${referenceImageDescription(model)}`
                : IMAGE_PARAM_BASE,
        })),
        ...(!model || model.nMax > 1
            ? {
                n: Type.Optional(Type.Number({
                    minimum: 1,
                    // Advisory only: the documented ceiling goes in the description,
                    // not a schema `maximum` — a private deployment may legitimately
                    // differ from the cloud docs, and the provider's error is the
                    // backstop. The no-contract fallback keeps the original wording.
                    description: model
                        ? `Number of images. Default 1 (integer; the active model documents up to ${model.nMax}).`
                        : 'Number of images. Default 1 (integer).',
                })),
            }
            : {}),
        ...(showSize && sizeText
            ? {
                size: caps.api === 'openrouter'
                    ? (model?.sizes
                        ? StringEnum(model.sizes, { description: sizeText })
                        : Type.String({ description: sizeText }))
                    : Type.Optional(model?.sizes
                        ? StringEnum(model.sizes, { description: sizeText })
                        : Type.String({ description: sizeText })),
            }
            : {}),
        ...(aspectRatios
            ? {
                aspectRatio: Type.Optional(StringEnum(aspectRatios, {
                    description: 'Aspect ratio for the active model (it has no pixel-size knob).',
                })),
                ...(tieredImageSizes
                    ? {
                        imageSize: Type.Optional(StringEnum(tieredImageSizes, {
                            description: 'Output resolution tier for the active model (uppercase "K"). Omit for the default tier.',
                        })),
                    }
                    : {}),
            }
            : {}),
        ...(caps.quality
            ? {
                quality: Type.Optional(StringEnum(caps.quality, {
                    description: 'Quality level honored by the active provider (OpenAI gpt-image / OpenRouter): "low", "medium", "high", or "auto". Start with the default or requested setting; adjust for observed detail or legibility problems.',
                })),
            }
            : {}),
        filename: Type.Optional(Type.String({ description: 'Filename prefix (without extension).' })),
        outputDir: Type.Optional(Type.String({
            description: 'Directory to write images into. Relative paths resolve against the session cwd.',
        })),
    });
}
/**
 * Build the `image_generate_batch` parameter schema reusing {@link buildImageToolParameters}.
 */
export function buildImageBatchParameters(caps) {
    return Type.Object({
        items: Type.Array(buildImageToolParameters(caps), {
            minItems: 1,
            maxItems: BATCH_MAX_ITEMS,
            description: `1 to ${BATCH_MAX_ITEMS} distinct image generation or edit requests to run concurrently.`,
        }),
        concurrency: Type.Optional(Type.Number({
            minimum: 1,
            maximum: BATCH_MAX_CONCURRENCY,
            description: `Max concurrent requests (integer 1..${BATCH_MAX_CONCURRENCY}, default ${BATCH_DEFAULT_CONCURRENCY}).`,
        })),
    });
}
/**
 * Classify whether an error from image generation is a transient upstream HTTP/network failure
 * (HTTP 429/500/502/503/504 or transient timeout/unreachable/network-error).
 */
export function isTransientImageError(error) {
    if (!error)
        return false;
    if (error instanceof Error && error.name === 'AbortError')
        return false;
    const summary = toLogSummary(error);
    if (/\bcancelled\b/i.test(summary))
        return false;
    if (/\bHTTP\s+(?:429|500|502|503|504)\b/i.test(summary))
        return true;
    if (/\((?:rate-limit|server-error|timeout|unreachable|network-error)\)/i.test(summary))
        return true;
    return false;
}
function sleepRetryDelay(ms, signal) {
    if (!(ms > 0) || signal?.aborted)
        return Promise.resolve();
    return new Promise((resolve) => {
        const onAbort = () => {
            clearTimeout(timer);
            resolve();
        };
        const timer = setTimeout(() => {
            signal?.removeEventListener('abort', onAbort);
            resolve();
        }, ms);
        signal?.addEventListener('abort', onAbort, { once: true });
    });
}
/**
 * Execute a batch of image requests with a fixed-size async worker pool.
 * Failures are isolated per item, retry transient HTTP/network failures up to 2 times with short backoff,
 * and preserve every provider billing entry across all attempts via {@link billingForError}.
 */
export async function runImageBatch(items, concurrency, generateOne, defaultModel = '', options = {}) {
    const requested = typeof concurrency === 'number' && Number.isFinite(concurrency)
        ? Math.trunc(concurrency)
        : BATCH_DEFAULT_CONCURRENCY;
    const limit = Math.min(BATCH_MAX_CONCURRENCY, Math.max(1, requested));
    const workerCount = Math.min(limit, items.length);
    const results = new Array(items.length);
    const billingSlots = Array.from({ length: items.length }, () => []);
    const retryDelays = Array.isArray(options?.retryDelaysMs)
        ? options.retryDelaysMs
        : BATCH_TRANSIENT_RETRY_DELAYS_MS;
    const signal = options?.signal;
    let model = defaultModel || '';
    let nextIndex = 0;
    const worker = async () => {
        while (true) {
            const index = nextIndex++;
            if (index >= items.length)
                return;
            for (let attempt = 0; attempt <= retryDelays.length; attempt++) {
                try {
                    const result = await generateOne(items[index], index);
                    if (!model && typeof result?.model === 'string' && result.model) {
                        model = result.model;
                    }
                    const paths = Array.isArray(result?.images)
                        ? result.images.map((img) => img?.path).filter((p) => typeof p === 'string')
                        : [];
                    results[index] = {
                        index,
                        ok: true,
                        paths,
                        ...(attempt > 0 ? { attempts: attempt + 1 } : {}),
                    };
                    if (result?.billing) {
                        billingSlots[index].push(result.billing);
                    }
                    break;
                }
                catch (error) {
                    const billing = billingForError(error);
                    const canRetry = attempt < retryDelays.length && !signal?.aborted && isTransientImageError(error);
                    if (billing) {
                        if (billing.source === 'unbilled_rejection') {
                            if (!canRetry && billingSlots[index].length === 0) {
                                billingSlots[index].push(billing);
                            }
                        }
                        else {
                            billingSlots[index].push(billing);
                        }
                    }
                    if (canRetry) {
                        const delayMs = retryDelays[attempt];
                        console.error(`[pi-image-gen] image_generate_batch[${index}] transient failure (attempt ${attempt + 1}/${retryDelays.length + 1}): ${toLogSummary(error)}; retrying in ${delayMs}ms`);
                        await sleepRetryDelay(delayMs, signal);
                        if (!signal?.aborted) {
                            continue;
                        }
                    }
                    console.error(`[pi-image-gen] image_generate_batch[${index}] failed: ${toLogSummary(error)}`);
                    results[index] = {
                        index,
                        ok: false,
                        paths: [],
                        error: errorMessageForUser(error),
                        ...(attempt > 0 ? { attempts: attempt + 1 } : {}),
                    };
                    break;
                }
            }
        }
    };
    await Promise.all(Array.from({ length: workerCount }, () => worker()));
    const billings = billingSlots.flat();
    const succeeded = results.filter((entry) => entry.ok).length;
    const failed = results.length - succeeded;
    const details = {
        total: items.length,
        succeeded,
        failed,
        model,
        results,
        billings,
    };
    return {
        content: [{ type: 'text', text: formatBatchToolResultText(details) }],
        details,
        ...(succeeded === 0 ? { isError: true } : {}),
    };
}
/**
 * Format a batch image result as sanitized text with inline markdown links for succeeded outputs.
 */
export function formatBatchToolResultText(details) {
    const header = `Batch generated ${details.succeeded}/${details.total} item(s) (${details.failed} failed)${details.model ? ` via ${details.model}` : ''}.`;
    const lines = [header, ''];
    for (const entry of details.results) {
        if (entry.ok) {
            const rendered = entry.paths.map((p) => `![${altFromPath(p)}](${markdownImageUrl(p)})`).join(', ');
            lines.push(`[${entry.index}] OK: ${rendered}`);
        }
        else {
            lines.push(`[${entry.index}] FAILED: ${entry.error}`);
        }
    }
    return lines.join('\n');
}
/**
 * Build the tool's prompt guidelines for the resolved capabilities. Most bullets
 * are provider-independent; the `quality` tip is included only when the schema
 * actually exposes a `quality` param, so guidance never references a knob the
 * model cannot use.
 */
export function buildImageGuidelines(caps) {
    const showN = !caps.model || caps.model.nMax > 1;
    const guidelines = [
        'Read the `image-gen` skill bundled with this package before using image_generate; it contains the prompt-shaping workflow.',
        'Use image_generate for bitmap assets: photos, illustrations, textures, sprites, product/UI mockups, concept art. Do NOT use it for icons, logos, or diagrams that should match existing repo-native SVG/vector/CSS/canvas assets — edit or write those directly instead.',
        'Generate vs edit: with no `image`, or when `image` entries are only style/composition/mood references, this is a fresh generation. To modify an existing image while preserving most of it, pass that image and describe the change as an edit.',
        ...(showN
            ? [
                '`n` produces variants of ONE prompt, not distinct assets. For several different assets, make one image_generate call per asset with its own prompt (do not raise `n` to cover distinct subjects).',
            ]
            : []),
        'For edits and multi-image conditioning, label each reference by role (e.g. "Image 1: edit target; Image 2: style reference") and restate invariants every iteration ("change only X; keep Y unchanged") to reduce drift.',
        'Inspect generated images with an available image-viewing tool before claiming requirements passed; report what remains unverified if inspection is unavailable.',
        'For text inside an image, quote the exact string verbatim, preserving capitalization and punctuation; specify placement, repetition count, and whether extra text is allowed. Spell uncommon words letter-by-letter when accuracy matters.',
    ];
    guidelines.push(caps.quality
        ? 'Prefer one targeted change per iteration over rewriting the whole prompt. Start with the default or requested `quality`; adjust it for observed detail or legibility problems.'
        : 'Prefer one targeted change per iteration over rewriting the whole prompt.');
    if (caps.model && hasAspectRatioKnob(caps.model)) {
        guidelines.push('The active model has no pixel-`size` knob — set `aspectRatio` (and `imageSize` where offered) instead; passing `size` is rejected.');
    }
    else if (caps.api === 'openrouter') {
        guidelines.push('Always pass an explicit pixel `size` ("<width>x<height>") on every `image_generate` call and every item in `image_generate_batch.items` (e.g. "1024x1024" for symbols/icons/cards, "1080x1920" or "1536x864" for backgrounds, "1600x784" for store posters). Never omit `size` and never request 4K.');
    }
    guidelines.push('The active model is fixed in settings — there is no `model` parameter. If generation fails on model/size, run /image-gen list and tell the user which supported setting or parameter to adjust.');
    return guidelines;
}
/**
 * Format a generated-image result as text the LLM can paste verbatim into its
 * reply. Uses inline markdown image syntax with the file stem as the alt text.
 */
export function formatToolResultText(result) {
    const lines = [
        `Generated ${result.images.length} image(s) via ${result.provider} (${result.model}). Show each one to the user as inline markdown — copy the lines below verbatim into your reply:`,
        '',
        ...result.images.flatMap((img) => {
            const alt = altFromPath(img.path);
            const md = `![${alt}](${markdownImageUrl(img.path)})`;
            return img.revisedPrompt ? [md, `> revised prompt: ${img.revisedPrompt}`] : [md];
        }),
    ];
    return lines.join('\n');
}
/**
 * Markdown-safe image URL for a saved absolute path — valid CommonMark for
 * any host renderer (desktop, TUI, CLI alike):
 * - Windows drive-letter paths (`C:\…`) become percent-encoded
 *   `file:///C:/…` URLs — markdown URL sanitizers read `C:` as an unknown
 *   URI scheme and strip the img `src` otherwise.
 * - POSIX paths stay bare absolute paths; only markdown/URL-unsafe
 *   characters are percent-escaped, so clean paths stay byte-identical.
 * Hand-rolled (not pathToFileURL) so the Windows case behaves the same on
 * every OS and stays testable off-Windows.
 */
export function markdownImageUrl(absolutePath) {
    const drive = /^([A-Za-z]:)[\\/]/.exec(absolutePath)?.[1];
    if (!drive)
        return escapeMarkdownUnsafe(absolutePath);
    const segments = absolutePath
        .slice(3)
        .split(/[\\/]+/)
        .filter(Boolean)
        .map(encodeUrlSegment);
    return `file:///${drive}/${segments.join('/')}`;
}
/**
 * file:// URLs must be ASCII, so Windows path segments get full
 * percent-encoding; ( ) additionally need escaping (encodeURIComponent
 * leaves them) or they unbalance the markdown link destination.
 */
function encodeUrlSegment(segment) {
    return encodeURIComponent(segment).replace(/[()]/g, hexEscape);
}
/**
 * Escape just the characters that break a bare path inside a markdown link
 * destination or a URL parse: whitespace, # ? % < > and ( ). Everything else
 * — including CJK — passes through byte-identical, so POSIX paths that render
 * inline today keep their exact current output.
 */
function escapeMarkdownUnsafe(path) {
    return path.replace(/[\s#%()?<>]/g, hexEscape);
}
function hexEscape(ch) {
    return `%${ch.charCodeAt(0).toString(16).toUpperCase().padStart(2, '0')}`;
}
/**
 * Format a generated-image result as a plain-text summary for `ctx.ui.notify`,
 * which renders a status line rather than markdown. Lists the saved absolute
 * paths (and any revised prompt) without `![](…)` syntax, which notify would
 * otherwise show literally.
 */
export function formatCommandSummary(result) {
    const header = `Generated ${result.images.length} image(s) via ${result.provider} (${result.model}):`;
    const lines = result.images.flatMap((img) => img.revisedPrompt
        ? [`  ${img.path}`, `    revised prompt: ${img.revisedPrompt}`]
        : [`  ${img.path}`]);
    return [header, ...lines].join('\n');
}
/**
 * Derive a markdown `alt` from the saved file path. We use the filename without
 * its extension so the user-supplied `filename` (or our auto-generated stamp)
 * shows up in the rendered image label, not the model id.
 */
export function altFromPath(absolutePath) {
    const segments = absolutePath.split(/[\\/]/);
    const base = segments[segments.length - 1] ?? 'image';
    const dot = base.lastIndexOf('.');
    const stem = dot > 0 ? base.slice(0, dot) : base;
    // Escape `]` so the markdown link doesn't break if the filename has one.
    return stem.replace(/\]/g, '\\]') || 'image';
}
//# sourceMappingURL=index.js.map
