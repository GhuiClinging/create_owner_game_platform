import type { ApiStyle, BuiltInProviderId, ImageModelCapabilities } from './types.js';
/**
 * Built-in known image models. Maps a model id (or alias) to its built-in
 * provider. Custom providers may add or override entries via settings.
 */
export type BuiltInModelEntry = {
    id: string;
    aliases?: string[];
    provider: BuiltInProviderId;
    /** Remote model id sent to the provider (defaults to id). */
    remoteId?: string;
    /**
     * The model's capability contract — drives the tool schema (which params
     * exist, their enums/patterns) and pre-flight validation before any paid
     * call. Every built-in entry must declare one (enforced by the registry
     * test); custom models may inherit it by id (see config.ts).
     */
    capabilities?: ImageModelCapabilities;
};
/**
 * Capability values reflect the official provider docs as of 2026-09:
 * - GPT Image 2.5 / 2: https://developers.openai.com/api/docs/guides/image-generation
 * - Gemini: https://ai.google.dev/gemini-api/docs/image-generation
 * - Qwen 3.0: https://help.aliyun.com/zh/model-studio/qwen-image-generation-and-editing-api-reference
 * - Qwen 2.0: https://help.aliyun.com/zh/model-studio/qwen-image-api (+ qwen-image-edit-api)
 * - Seedream: https://www.volcengine.com/docs/82379/1824121 (+ /1666946)
 */
export declare const BUILT_IN_MODELS: BuiltInModelEntry[];
/** Resolve a model id or alias against the built-in registry. */
export declare function findBuiltInModel(idOrAlias: string): BuiltInModelEntry | undefined;
export declare const DEFAULT_BASE_URL: Record<BuiltInProviderId, string>;
export declare const DEFAULT_API_STYLE: Record<BuiltInProviderId, ApiStyle>;
export declare const ENV_VARS: Record<BuiltInProviderId, string>;
export declare const PROVIDER_DISPLAY_NAME: Record<BuiltInProviderId, string>;
//# sourceMappingURL=models.d.ts.map