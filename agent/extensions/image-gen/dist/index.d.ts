import type { ExtensionAPI } from '@earendil-works/pi-coding-agent';
import { Type } from 'typebox';
import type { ApiStyle, ImageGenResult, ImageGenSettings, ImageModelCapabilities } from './types.js';
export { loadImageGenSettings, resolveModel } from './config.js';
export { errorMessageForUser, toLogSummary } from './errors.js';
export { generateImage } from './generate.js';
export type { GenerateImageParams, ImageGenSettings, ImageBilling } from './types.js';
/**
 * Quality levels advertised for providers whose `quality` vocabulary we have
 * verified: the built-in OpenAI gpt-image and OpenRouter image APIs. This is
 * deliberately NOT applied by wire format — a custom OpenAI-compatible provider
 * may use a different vocabulary (e.g. DALL·E 3 uses "standard"/"hd") or none at
 * all, so matching `api: "openai"` does not imply these values. See
 * {@link resolveImageToolCapabilities}.
 */
export declare const QUALITY_VALUES: readonly ["low", "medium", "high", "auto"];
export declare const BATCH_MAX_ITEMS: number;
export declare const BATCH_DEFAULT_CONCURRENCY: number;
export declare const BATCH_MAX_CONCURRENCY: number;
export declare const BATCH_TRANSIENT_RETRY_DELAYS_MS: readonly number[];
export declare function isTransientImageError(error: unknown): boolean;
export interface BatchImageItemResult {
    index: number;
    ok: boolean;
    paths: string[];
    error?: string;
    attempts?: number;
}
export interface BatchImageToolDetails {
    total: number;
    succeeded: number;
    failed: number;
    model: string;
    results: BatchImageItemResult[];
    billings: import('./types.js').ImageBilling[];
}
/** Provider-derived shape decisions for the `image_generate` schema. */
export interface ImageToolCapabilities {
    /** Active provider wire format, or null when the default model is unset/unresolvable. */
    api: ApiStyle | null;
    /** Allowed `quality` enum values, or null to omit `quality` from the schema entirely. */
    quality: readonly string[] | null;
    /**
     * Active model's capability contract — drives which of size/aspectRatio/
     * imageSize/n appear and with what enums, patterns, and descriptions. Null
     * (unset/unresolvable model, or a custom model with no contract) yields the
     * fully-generic fallback schema.
     */
    model: ImageModelCapabilities | null;
}
export default function piImageGenExtension(pi: ExtensionAPI): void;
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
export declare function resolveImageToolCapabilities(settings: ImageGenSettings): ImageToolCapabilities;
/**
 * Fallback description for the `size` parameter when the active model has no
 * capability contract (custom providers without a registry match). Models
 * with a contract get a precise description from {@link capabilitySizeDescription}.
 */
export declare function sizeDescription(api: ApiStyle | null): string;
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
export declare function buildImageToolParameters(caps: ImageToolCapabilities): Type.TObject<{
    filename: Type.TOptional<Type.TString>;
    outputDir: Type.TOptional<Type.TString>;
    quality?: Type.TOptional<Type.TUnsafe<string>>;
    imageSize?: Type.TOptional<Type.TUnsafe<string>>;
    aspectRatio?: Type.TOptional<Type.TUnsafe<string>>;
    size?: Type.TOptional<Type.TString | Type.TUnsafe<string>>;
    n?: Type.TOptional<Type.TNumber>;
    prompt: Type.TString;
    image: Type.TOptional<Type.TArray<Type.TString>>;
}>;
/**
 * Build the tool's prompt guidelines for the resolved capabilities. Most bullets
 * are provider-independent; the `quality` tip is included only when the schema
 * actually exposes a `quality` param, so guidance never references a knob the
 * model cannot use.
 */
export declare function buildImageGuidelines(caps: ImageToolCapabilities): string[];
export declare function buildImageBatchParameters(caps: ImageToolCapabilities): Type.TObject<{
    items: Type.TArray<ReturnType<typeof buildImageToolParameters>>;
    concurrency: Type.TOptional<Type.TNumber>;
}>;
export declare function runImageBatch(items: readonly import('./types.js').GenerateImageParams[], concurrency: number | undefined, generateOne: (item: import('./types.js').GenerateImageParams, index: number) => Promise<ImageGenResult>, defaultModel?: string): Promise<{
    content: { type: 'text'; text: string }[];
    details: BatchImageToolDetails;
    isError?: true;
}>;
export declare function formatBatchToolResultText(details: BatchImageToolDetails): string;
/**
 * Format a generated-image result as text the LLM can paste verbatim into its
 * reply. Uses inline markdown image syntax with the file stem as the alt text.
 */
export declare function formatToolResultText(result: ImageGenResult): string;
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
export declare function markdownImageUrl(absolutePath: string): string;
/**
 * Format a generated-image result as a plain-text summary for `ctx.ui.notify`,
 * which renders a status line rather than markdown. Lists the saved absolute
 * paths (and any revised prompt) without `![](…)` syntax, which notify would
 * otherwise show literally.
 */
export declare function formatCommandSummary(result: ImageGenResult): string;
/**
 * Derive a markdown `alt` from the saved file path. We use the filename without
 * its extension so the user-supplied `filename` (or our auto-generated stamp)
 * shows up in the rendered image label, not the model id.
 */
export declare function altFromPath(absolutePath: string): string;
//# sourceMappingURL=index.d.ts.map
