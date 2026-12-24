import type { ImageProviderAdapter } from '../types.js';
/**
 * Google Generative Language API for `gemini-2.5-flash-image` (Nano Banana)
 * and successors.
 *   POST {baseUrl}/models/{model}:generateContent
 *   Header: x-goog-api-key
 * Response: candidates[].content.parts[].inline_data (base64).
 */
export declare const geminiAdapter: ImageProviderAdapter;
//# sourceMappingURL=gemini.d.ts.map