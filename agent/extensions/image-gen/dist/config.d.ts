import type { ImageGenSettings, ResolvedModel, ResolvedProvider } from './types.js';
export declare function loadImageGenSettings(cwd: string, projectTrusted?: boolean): ImageGenSettings;
/**
 * Resolve a model id (or alias) to a (provider, remoteModelId) pair using:
 *   1. Custom providers' explicit model lists (alias or id match).
 *   2. Built-in known models (alias or id match).
 *   3. `<provider>/<remote-id>` fallback for explicit routing.
 *   4. Catch-all: any custom provider that didn't declare a `models` list
 *      will accept any unknown model id, passing it through as the remote id.
 *      This lets users configure a single OpenAI-compatible gateway and use
 *      any model name without restating it in `models`.
 */
export declare function resolveModel(modelOrAlias: string, settings: ImageGenSettings): ResolvedModel | {
    error: string;
};
export declare function listKnownModelIds(): string[];
export type ConfiguredProvider = ResolvedProvider & {
    /** True for customProviders without an explicit `models` list — accepts any unknown id. */
    catchAll: boolean;
    /** Number of model entries explicitly declared. */
    modelCount: number;
};
export declare function listConfiguredProviders(settings: ImageGenSettings): ConfiguredProvider[];
//# sourceMappingURL=config.d.ts.map