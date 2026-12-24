import type { GenerateImageParams, ImageModelCapabilities } from './types.js';
/**
 * Capability-driven description helpers, shared by the tool schema builder
 * (index.ts) and the generate path (generate.ts).
 *
 * Philosophy: the capability contract is ADVICE, not a gate. The documented
 * values are rendered into the tool schema's descriptions so the LLM picks
 * valid values on the first call; anything it still gets wrong is answered
 * by the provider's own error — private deployments and gateways may
 * legitimately diverge from the cloud platform's documented limits, so
 * numeric limits (size ranges, n ceilings, reference counts/bytes) are never
 * hard-enforced client-side. The only pre-flight rejections are parameter
 * combinations OUR adapters would silently drop (see validateGenerateParams).
 */
/** Shared pixel-size matcher ("<w>x<h>" or "<w>*<h>") — also used by the DashScope adapter. */
export declare const SIZE_PIXEL_RE: RegExp;
export declare const OPENROUTER_MIN_EDGE: number;
export declare const OPENROUTER_MAX_EDGE: number;
export declare const OPENROUTER_MIN_PIXELS: number;
export declare const OPENROUTER_UPSCALE_TARGET_PIXELS: number;
export declare const OPENROUTER_MAX_PIXELS: number;
export declare const OPENROUTER_MAX_ASPECT_RATIO: number;
export declare function enforceOpenRouterPixelSize(params: GenerateImageParams, provider: { api?: string } | null | undefined, caps: ImageModelCapabilities | null | undefined, modelId: string): GenerateImageParams;
/** True when the model uses aspectRatio/imageSize instead of a pixel size. */
export declare function hasAspectRatioKnob(caps: ImageModelCapabilities): boolean;
/** True when the schema should expose an `imageSize` enum for this model. */
export declare function hasImageSizeKnob(caps: ImageModelCapabilities): boolean;
/**
 * `size` parameter description for a capability-bearing model. Returns null
 * when the model has no pixel-size knob (Gemini aspect-ratio models) — the
 * schema must hide the param entirely in that case. The documented limits are
 * stated as advice ("documented…"); the provider remains the authority.
 */
export declare function capabilitySizeDescription(caps: ImageModelCapabilities): string | null;
/**
 * Suffix for the `image` parameter description spelling out the active
 * model's documented reference-image contract (formats, count, byte ceiling,
 * advisory) — advisory text; the provider enforces its own limits.
 */
export declare function referenceImageDescription(caps: ImageModelCapabilities): string;
/**
 * Pre-flight guards against parameter combinations OUR adapters would
 * silently drop — the provider never sees them, so it cannot be the backstop
 * (a pixel size passed to a Gemini aspect-ratio model, or aspectRatio/
 * imageSize passed to a pixel-size model). Documented numeric limits are
 * deliberately NOT enforced here: they are advice in the schema descriptions,
 * and the provider's own error is the backstop for anything out of range.
 */
export declare function validateGenerateParams(params: GenerateImageParams, caps: ImageModelCapabilities, modelId: string): void;
/**
 * Shape-check a user-supplied capability declaration (customProviders model
 * entry). Invalid fields are dropped with a stderr warning rather than
 * flowing into the tool schema and validators — settings are a trust boundary
 * (CLAUDE.md), and pi-video-gen enforces the same at settings load. Returns a
 * clean Partial; valid fields pass through untouched.
 */
export declare function sanitizeCapabilities(explicit: Partial<ImageModelCapabilities>, owner: string): Partial<ImageModelCapabilities>;
//# sourceMappingURL=capabilities.d.ts.map