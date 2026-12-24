import { readResponseBytes } from '@amaster.ai/pi-shared';
/**
 * Trust boundary for the whole extension. Raw provider bodies — and plain
 * `fs`/`fetch` errors, which embed absolute paths, errno strings, or signed
 * `?token=…` URLs — must reach NEITHER the user/LLM surface NOR a log. So every
 * EXPECTED failure is thrown as an `ImageGenError`, the only value whose text is
 * vetted body-free, carrying two curated views: `message` (LLM-facing, "what
 * happened + what to do") and `logSummary` (a terse provider/status/category
 * one-liner, e.g. `OpenAI HTTP 400 (bad-request)`). The sinks below surface
 * those views and redact anything else.
 */
export class ImageGenError extends Error {
    logSummary;
    billing;
    constructor(message, logSummary, billing) {
        super(message);
        this.name = 'ImageGenError';
        this.logSummary = logSummary.split(/[\r\n]/, 1)[0] || 'image generation failed';
        if (billing)
            this.billing = billing;
    }
}
/** Attach sanitized billing, wrapping an untrusted local error in a body-free error. */
export function withBilling(error, billing) {
    if (!billing)
        return error;
    if (!(error instanceof ImageGenError)) {
        return new ImageGenError('Image generation failed locally after the provider completed the request. The request may have been billed.', 'local image processing failed after provider response', billing);
    }
    if (!error.billing)
        error.billing = billing;
    return error;
}
/** Confirmed zero-cost pre-bill rejection marker (local preflight or HTTP 400/401/403/404/422/429). */
export function unbilledRejectionBilling() {
    return {
        schemaVersion: 1,
        currency: 'USD',
        cost: 0,
        source: 'unbilled_rejection',
        isByok: false,
    };
}
/** Never inspect arbitrary thrown values: only ImageGenError crosses this trust boundary. */
export function billingForError(error) {
    return error instanceof ImageGenError ? error.billing : undefined;
}
/**
 * stderr sink: an ImageGenError's curated summary, else a fixed label. Anything
 * that isn't an ImageGenError is untrusted — an Error's `message` and its
 * (writable) `name` can carry a path, errno, signed URL, or a log-injection
 * newline, and a thrown non-Error is arbitrary — so we surface a constant string
 * and never read a single byte off the value.
 */
export function toLogSummary(error) {
    if (error instanceof ImageGenError)
        return error.logSummary;
    return error instanceof Error ? 'unexpected error' : 'unexpected non-error throw';
}
/** user/LLM sink: an ImageGenError's vetted message, else a fixed sentence. */
export function errorMessageForUser(error) {
    if (error instanceof ImageGenError)
        return error.message;
    return 'Image generation failed unexpectedly. Retry once; if it persists, report a pi-image-gen bug.';
}
/**
 * Reduce a URL to `scheme://host/path`, dropping the query (where signed
 * `?token=…` / `?X-Amz-Signature=…` credentials live), the fragment, and any
 * userinfo. Non-parseable input collapses to `<url>` so it can't smuggle bytes.
 */
export function redactUrl(raw) {
    try {
        const u = new URL(raw);
        return `${u.protocol}//${u.host}${u.pathname}`;
    }
    catch {
        return '<url>';
    }
}
/** Fixed-safe provider label for stderr; custom display names are user-controlled. */
export function providerLogLabel(provider) {
    return provider.builtIn ? provider.name : 'Custom provider';
}
/** Missing-API-key error naming the exact env var / settings path to fix. */
export function missingKeyError(provider) {
    return new ImageGenError(`Provider "${provider.id}" has no API key. Tell the user to set ${providerLocator(provider)}.`, `${providerLogLabel(provider)} missing API key`, unbilledRejectionBilling());
}
/** Short, body-free category label for an HTTP status. */
function httpCategory(status) {
    if (status === 401 || status === 403)
        return 'auth';
    if (status === 404)
        return 'not-found';
    if (status === 429)
        return 'rate-limit';
    if (status >= 500 && status < 600)
        return 'server-error';
    if (status === 400 || status === 422)
        return 'bad-request';
    return 'http-error';
}
/**
 * Actionable, body-free error for a provider HTTP failure. The raw response body
 * (which can echo the prompt, credentials, a signed URL, or another tenant's
 * data) is never interpolated — only status + category leave this module.
 */
export function classifyHttpError(res, provider) {
    const where = providerLocator(provider);
    const summary = `${providerLogLabel(provider)} HTTP ${res.status} (${httpCategory(res.status)})`;
    const err = (message, billing) => new ImageGenError(message, summary, billing);
    if (res.status === 401 || res.status === 403) {
        return err(`${provider.name} rejected the API key (HTTP ${res.status}). Tell the user to verify ${where}. Do not retry — this will keep failing until the key is fixed.`, unbilledRejectionBilling());
    }
    if (res.status === 404) {
        return err(`${provider.name} returned 404 at this baseUrl. Tell the user to verify ${providerBaseUrlLocator(provider)} — the model id may be wrong, or this gateway doesn't expose the image API.`, unbilledRejectionBilling());
    }
    if (res.status === 429) {
        return err(`${provider.name} rate-limited the request (HTTP 429). Wait a few seconds before retrying, or suggest a different provider/model.`, unbilledRejectionBilling());
    }
    if (res.status >= 500 && res.status < 600) {
        return err(`${provider.name} had a server-side failure (HTTP ${res.status}). This is likely transient — one retry is reasonable, but if it keeps failing tell the user the provider is down.`);
    }
    if (res.status === 400 || res.status === 422) {
        return err(`${provider.name} rejected the request (HTTP ${res.status}) — likely a bad parameter or unsupported model id. Tell the user the model name or size may not be supported by this provider.`, unbilledRejectionBilling());
    }
    return err(`${provider.name} returned HTTP ${res.status}.`);
}
/** Release an unread HTTP error body, then throw its body-free classification. */
export async function throwHttpError(res, provider) {
    const error = classifyHttpError(res, provider);
    await cancelResponseBody(res);
    throw error;
}
async function cancelResponseBody(res) {
    try {
        await res.body?.cancel();
    }
    catch {
        // Preserve the useful HTTP classification if best-effort connection cleanup fails.
    }
}
/** Structured cancellation check; the writable name is compared, never logged. */
export function isAbortError(error) {
    return error instanceof Error && error.name === 'AbortError';
}
/** Short, body-free category label for a non-HTTP (network/parse) error. */
function networkCategory(error) {
    if (isAbortError(error))
        return 'cancelled';
    const msg = error instanceof Error ? error.message : String(error);
    if (/timeout|timed out|ETIMEDOUT/i.test(msg))
        return 'timeout';
    if (/ENOTFOUND|EAI_AGAIN|ECONNREFUSED|ECONNRESET/i.test(msg))
        return 'unreachable';
    return 'network-error';
}
/**
 * Actionable, body-free error for a non-HTTP failure (timeout / DNS / abort).
 * The underlying message is used ONLY to classify the failure — it can carry the
 * full request URL (incl. a signed `?token=…`) or host internals, so it is never
 * reproduced. Only the provider name + derived category leave this module.
 */
export function describeNetworkError(error, provider) {
    const category = networkCategory(error);
    const summary = `${providerLogLabel(provider)} request failed (${category})`;
    const err = (message) => new ImageGenError(message, summary);
    if (category === 'cancelled') {
        return err(`Request to ${provider.name} was cancelled.`);
    }
    if (category === 'timeout') {
        return err(`Request to ${provider.name} timed out. The provider was too slow — try a smaller \`n\`, a different model, or check ${providerBaseUrlLocator(provider)}.`);
    }
    if (category === 'unreachable') {
        return err(`Cannot reach ${provider.name}. Tell the user to check network connectivity or verify ${providerBaseUrlLocator(provider)}.`);
    }
    return err(`${provider.name} request failed because of a network error.`);
}
/** Read a successful provider body, converting mid-stream failures without echoing raw text. */
export async function readBodyText(res, provider) {
    try {
        if (!res.body)
            return await res.text();
        return new TextDecoder().decode(await readResponseBytes(res, 128 * 1024 * 1024));
    }
    catch (error) {
        if (error instanceof Error && /size ceiling/i.test(error.message)) {
            throw new ImageGenError(`${provider.name} returned a response that exceeds the size ceiling.`, `${providerLogLabel(provider)} response too large`);
        }
        throw describeNetworkError(error, provider);
    }
}
/**
 * Body-free error for a failed image download (a caller-supplied URL or the
 * provider CDN URL, either of which may embed a signed `?token=…`). The URL is
 * always redacted and no raw fetch text / HTTP body is interpolated. `what` is a
 * fixed caller label. Pass `{ httpStatus }` for a non-OK response, or
 * `{ rejected }` with the raw thrown value for a fetch rejection (classify only).
 */
export function describeDownloadError(what, url, cause) {
    const where = redactUrl(url);
    if ('httpStatus' in cause) {
        return new ImageGenError(`Failed to download ${what} from ${where} (HTTP ${cause.httpStatus}). Tell the user to verify the URL is reachable.`, `${what} download failed (HTTP ${cause.httpStatus})`);
    }
    const category = networkCategory(cause.rejected);
    return new ImageGenError(category === 'cancelled'
        ? `Downloading ${what} from ${where} was cancelled.`
        : `Could not reach ${where} to download ${what}. Tell the user to verify the URL is reachable.`, `${what} download failed (${category})`);
}
/** Release an unread download error body, then throw its body-free classification. */
export async function throwDownloadHttpError(what, url, res) {
    const error = describeDownloadError(what, url, { httpStatus: res.status });
    await cancelResponseBody(res);
    throw error;
}
/**
 * Body-free error for a filesystem write failure (creating the output dir or
 * writing an image file). The raw fs error embeds the absolute path + errno, so
 * we classify by its `.code` (validated against an errno shape) into an
 * actionable, path-free hint. `what` is a fixed caller label.
 */
export function describeWriteError(what, error) {
    const rawCode = error?.code;
    const code = typeof rawCode === 'string' && /^E[A-Z]+$/.test(rawCode) ? rawCode : undefined;
    const reason = code === 'EACCES' || code === 'EPERM' || code === 'EROFS'
        ? 'permission was denied'
        : code === 'ENOSPC'
            ? 'the disk is full'
            : code === 'ENOTDIR' || code === 'ENOENT'
                ? 'the path is invalid'
                : 'of a filesystem error';
    return new ImageGenError(`Could not ${what} because ${reason}. Tell the user to check the configured output directory (pi-image-gen.outputDir or the tool's outputDir) points at a writable path.`, `${what} failed (${code ?? 'fs-error'})`);
}
/** Body-free error for a cancelled operation (`what` is a fixed caller label). */
export function cancelledError(what) {
    return new ImageGenError(`${what} was cancelled.`, `${what} cancelled`);
}
/**
 * Settings path where the user should fix the apiKey: the env var for built-ins,
 * the JSON path for customProviders. Also used to name the key in HTTP-401 hints.
 */
function providerLocator(provider) {
    if (provider.builtIn) {
        const envVar = BUILT_IN_ENV_VAR[provider.id] ?? `${provider.id.toUpperCase()}_API_KEY`;
        return `the ${envVar} env var (or pi-image-gen.providers.${provider.id}.apiKey in settings.json)`;
    }
    return `pi-image-gen.customProviders.${provider.id}.apiKey in settings.json`;
}
function providerBaseUrlLocator(provider) {
    if (provider.builtIn) {
        return `pi-image-gen.providers.${provider.id}.baseUrl`;
    }
    return `pi-image-gen.customProviders.${provider.id}.baseUrl`;
}
const BUILT_IN_ENV_VAR = {
    openai: 'OPENAI_API_KEY',
    gemini: 'GEMINI_API_KEY',
    dashscope: 'DASHSCOPE_API_KEY',
    openrouter: 'OPENROUTER_API_KEY',
    ark: 'ARK_API_KEY',
};
//# sourceMappingURL=errors.js.map
