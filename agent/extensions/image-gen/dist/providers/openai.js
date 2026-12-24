import { describeNetworkError, ImageGenError, missingKeyError, providerLogLabel, readBodyText, redactUrl, throwHttpError, } from '../errors.js';
import { classifyImageOutput, MAX_BASE64_IMAGE_CHARS, MAX_GENERATED_IMAGES, sniffMime, } from '../image-input.js';
import { withDefaultPath } from '../url.js';
export function bearerHeaders(provider) {
    const headers = {};
    if (provider.apiKey)
        headers.authorization = `Bearer ${provider.apiKey}`;
    if (provider.headers)
        Object.assign(headers, provider.headers);
    return headers;
}
/**
 * OpenAI-compatible image API. Used for OpenAI directly and any
 * customProvider with `api: 'openai'`.
 *
 * Two endpoints:
 *   - POST /v1/images/generations  (text-to-image, JSON body)
 *   - POST /v1/images/edits        (image-to-image, multipart/form-data)
 *
 * The edit path is selected when the caller passes `inputs` (resolved
 * reference images). Mask is intentionally not exposed to keep scope small.
 *
 * OpenRouter is NOT OpenAI-compatible for images — it uses POST /api/v1/images
 * (no `/generations` suffix). See providers/openrouter.ts.
 */
export const openaiAdapter = {
    async generate(provider, remoteModelId, params, fetchImpl, signal, inputs) {
        if (!provider.apiKey) {
            throw missingKeyError(provider);
        }
        const base = withDefaultPath(provider.baseUrl, '/v1');
        if (inputs && inputs.length > 0) {
            return generateWithImages(provider, base, remoteModelId, params, inputs, fetchImpl, signal);
        }
        return generateFromText(provider, base, remoteModelId, params, fetchImpl, signal);
    },
};
async function generateFromText(provider, base, remoteModelId, params, fetchImpl, signal) {
    const url = `${base}/images/generations`;
    const body = {
        model: remoteModelId,
        prompt: params.prompt,
        n: params.n ?? 1,
    };
    if (params.size)
        body.size = params.size;
    if (params.quality)
        body.quality = params.quality;
    let res;
    try {
        res = await fetchImpl(url, {
            method: 'POST',
            headers: { ...bearerHeaders(provider), 'content-type': 'application/json' },
            body: JSON.stringify(body),
            signal: signal ?? null,
        });
    }
    catch (error) {
        throw describeNetworkError(error, provider);
    }
    return parseImagesResponse(res, url, provider);
}
async function generateWithImages(provider, base, remoteModelId, params, inputs, fetchImpl, signal) {
    const url = `${base}/images/edits`;
    const form = new FormData();
    form.append('model', remoteModelId);
    form.append('prompt', params.prompt);
    form.append('n', String(params.n ?? 1));
    if (params.size)
        form.append('size', params.size);
    if (params.quality)
        form.append('quality', params.quality);
    // OpenAI accepts repeated `image[]` for multi-image edits on gpt-image-2.
    const fieldName = inputs.length > 1 ? 'image[]' : 'image';
    for (const [i, input] of inputs.entries()) {
        const ext = input.mimeType.split('/')[1] ?? 'png';
        const blob = new Blob([input.bytes], { type: input.mimeType });
        form.append(fieldName, blob, `image-${i}.${ext}`);
    }
    let res;
    try {
        res = await fetchImpl(url, {
            method: 'POST',
            headers: bearerHeaders(provider),
            body: form,
            signal: signal ?? null,
        });
    }
    catch (error) {
        throw describeNetworkError(error, provider);
    }
    return parseImagesResponse(res, url, provider);
}
export async function parseImagesResponse(res, url, provider) {
    // Check status BEFORE reading the body: an HTTP error is classified by status
    // (body-free), and a body that breaks mid-read is classified as a network
    // failure rather than swallowed and misreported as "invalid JSON".
    if (!res.ok) {
        await throwHttpError(res, provider);
    }
    const text = await readBodyText(res, provider);
    const contentType = res.headers.get('content-type') ?? '';
    if (!contentType.includes('json')) {
        // The raw body may carry credentials / another tenant's data — never
        // interpolate it; `redactUrl(url)` drops any signed query on the endpoint.
        const detail = `${provider.name} returned ${contentType || 'non-JSON'} from ${redactUrl(url)}. The endpoint probably doesn't expose the OpenAI-compatible images API at this path.`;
        throw new ImageGenError(detail, `${providerLogLabel(provider)} returned non-JSON`);
    }
    let json;
    try {
        json = JSON.parse(text);
    }
    catch {
        // The parse error message echoes response bytes, so it's dropped entirely.
        const detail = `${provider.name} returned invalid JSON.`;
        throw new ImageGenError(detail, `${providerLogLabel(provider)} returned invalid JSON`);
    }
    const response = json && typeof json === 'object' ? json : {};
    const billing = normalizeBilling(response.usage);
    const data = Array.isArray(response.data) ? response.data : [];
    if (data.length > MAX_GENERATED_IMAGES) {
        throw new ImageGenError(`Provider returned too many images (maximum ${MAX_GENERATED_IMAGES}).`, `${providerLogLabel(provider)} returned too many images`, billing);
    }
    const out = [];
    for (const entry of data) {
        if (!entry || typeof entry !== 'object')
            continue;
        // Prefer explicit b64_json field (OpenAI shape). If absent, classify the
        // `url` field — some gateways return a `data:` URI or even raw base64
        // there instead of a real URL.
        let payload = null;
        if (typeof entry.b64_json === 'string' && entry.b64_json.length > 0) {
            if (entry.b64_json.length > MAX_BASE64_IMAGE_CHARS) {
                throw new ImageGenError('Provider returned an image that exceeds the size ceiling.', `${providerLogLabel(provider)} returned an oversized image`, billing);
            }
            const prefix = Buffer.from(entry.b64_json.slice(0, 24), 'base64');
            const mimeType = sniffMime(prefix) ?? entry.media_type ?? 'image/png';
            payload = { kind: 'base64', bytes: entry.b64_json, mimeType };
        }
        else {
            const classified = classifyImageOutput(entry.url);
            if (classified)
                payload = classified;
        }
        if (!payload)
            continue;
        const item = { data: payload };
        if (entry.revised_prompt)
            item.revisedPrompt = entry.revised_prompt;
        out.push(item);
    }
    if (out.length === 0) {
        // Entry count is safe metadata; the raw body ("Raw: …") is not — drop it.
        const detail = `${provider.name} returned no usable images. Response had ${data.length} entries but none had b64_json or a valid url.`;
        throw new ImageGenError(detail, `${providerLogLabel(provider)} returned no usable images`, billing);
    }
    if (billing)
        out.billing = billing;
    return out;
}
function safeCount(value) {
    return Number.isSafeInteger(value) && value >= 0 ? value : undefined;
}
/** Whitelist the small, non-sensitive billing subset needed by the task cost ledger. */
function normalizeBilling(usage) {
    if (!usage || typeof usage !== 'object' || typeof usage.cost !== 'number' || !Number.isFinite(usage.cost) || usage.cost < 0)
        return undefined;
    const details = usage.completion_tokens_details;
    const normalizedUsage = {
        promptTokens: safeCount(usage.prompt_tokens),
        completionTokens: safeCount(usage.completion_tokens),
        totalTokens: safeCount(usage.total_tokens),
        imageTokens: details && typeof details === 'object' ? safeCount(details.image_tokens) : undefined,
    };
    for (const key of Object.keys(normalizedUsage)) {
        if (normalizedUsage[key] === undefined)
            delete normalizedUsage[key];
    }
    return {
        schemaVersion: 1,
        currency: 'USD',
        cost: usage.cost,
        source: 'provider_reported',
        isByok: usage.is_byok === true,
        ...(Object.keys(normalizedUsage).length > 0 ? { usage: normalizedUsage } : {}),
    };
}
//# sourceMappingURL=openai.js.map
