import type { GenerateImageParams, ImageGenResult, ImageGenSettings } from './types.js';
export type GenerateImageOptions = {
    cwd: string;
    settings: ImageGenSettings;
    fetchImpl?: typeof fetch;
    /** Cancellation signal — propagated to fetches, provider polling, and file writes. */
    signal?: AbortSignal;
    /** Override the wall-clock used for filenames. Useful for tests. */
    now?: () => Date;
};
export declare function generateImage(params: GenerateImageParams, options: GenerateImageOptions): Promise<ImageGenResult>;
//# sourceMappingURL=generate.d.ts.map