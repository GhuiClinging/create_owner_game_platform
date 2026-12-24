import type { ImageBilling, ResolvedProvider } from './types.js';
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
export declare class ImageGenError extends Error {
    readonly logSummary: string;
    billing?: ImageBilling;
    constructor(message: string, logSummary: string, billing?: ImageBilling);
}
/** Attach sanitized billing, wrapping an untrusted local error in a body-free error. */
export declare function withBilling<T>(error: T, billing?: ImageBilling): T | ImageGenError;
/** Read billing only from a vetted ImageGenError; arbitrary thrown objects are ignored. */
export declare function billingForError(error: unknown): ImageBilling | undefined;
/**
 * stderr sink: an ImageGenError's curated summary, else a fixed label. Anything
 * that isn't an ImageGenError is untrusted — an Error's `message` and its
 * (writable) `name` can carry a path, errno, signed URL, or a log-injection
 * newline, and a thrown non-Error is arbitrary — so we surface a constant string
 * and never read a single byte off the value.
 */
export declare function toLogSummary(error: unknown): string;
/** user/LLM sink: an ImageGenError's vetted message, else a fixed sentence. */
export declare function errorMessageForUser(error: unknown): string;
/**
 * Reduce a URL to `scheme://host/path`, dropping the query (where signed
 * `?token=…` / `?X-Amz-Signature=…` credentials live), the fragment, and any
 * userinfo. Non-parseable input collapses to `<url>` so it can't smuggle bytes.
 */
export declare function redactUrl(raw: string): string;
/** Fixed-safe provider label for stderr; custom display names are user-controlled. */
export declare function providerLogLabel(provider: ResolvedProvider): string;
/** Missing-API-key error naming the exact env var / settings path to fix. */
export declare function missingKeyError(provider: ResolvedProvider): ImageGenError;
/**
 * Actionable, body-free error for a provider HTTP failure. The raw response body
 * (which can echo the prompt, credentials, a signed URL, or another tenant's
 * data) is never interpolated — only status + category leave this module.
 */
export declare function classifyHttpError(res: Response, provider: ResolvedProvider): ImageGenError;
/** Release an unread HTTP error body, then throw its body-free classification. */
export declare function throwHttpError(res: Response, provider: ResolvedProvider): Promise<never>;
/** Structured cancellation check; the writable name is compared, never logged. */
export declare function isAbortError(error: unknown): boolean;
/**
 * Actionable, body-free error for a non-HTTP failure (timeout / DNS / abort).
 * The underlying message is used ONLY to classify the failure — it can carry the
 * full request URL (incl. a signed `?token=…`) or host internals, so it is never
 * reproduced. Only the provider name + derived category leave this module.
 */
export declare function describeNetworkError(error: unknown, provider: ResolvedProvider): ImageGenError;
/** Read a successful provider body, converting mid-stream failures without echoing raw text. */
export declare function readBodyText(res: Response, provider: ResolvedProvider): Promise<string>;
/**
 * Body-free error for a failed image download (a caller-supplied URL or the
 * provider CDN URL, either of which may embed a signed `?token=…`). The URL is
 * always redacted and no raw fetch text / HTTP body is interpolated. `what` is a
 * fixed caller label. Pass `{ httpStatus }` for a non-OK response, or
 * `{ rejected }` with the raw thrown value for a fetch rejection (classify only).
 */
export declare function describeDownloadError(what: string, url: string, cause: {
    httpStatus: number;
} | {
    rejected: unknown;
}): ImageGenError;
/** Release an unread download error body, then throw its body-free classification. */
export declare function throwDownloadHttpError(what: string, url: string, res: Response): Promise<never>;
/**
 * Body-free error for a filesystem write failure (creating the output dir or
 * writing an image file). The raw fs error embeds the absolute path + errno, so
 * we classify by its `.code` (validated against an errno shape) into an
 * actionable, path-free hint. `what` is a fixed caller label.
 */
export declare function describeWriteError(what: string, error: unknown): ImageGenError;
/** Body-free error for a cancelled operation (`what` is a fixed caller label). */
export declare function cancelledError(what: string): ImageGenError;
//# sourceMappingURL=errors.d.ts.map
