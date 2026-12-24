import type { ImageProviderAdapter } from '../types.js';
/**
 * OpenRouter image API. Looks OpenAI-shaped but the endpoint differs:
 *   - OpenAI:     POST /v1/images/generations  (text)  /  /v1/images/edits (multipart)
 *   - OpenRouter: POST /api/v1/images          (text)  /  same path + `input_references` JSON (edits)
 *
 * Response body uses `data[].b64_json` like OpenAI, so we reuse parseImagesResponse.
 * See https://openrouter.ai/blog/announcements/image-api/.
 */
export declare const openrouterAdapter: ImageProviderAdapter;
//# sourceMappingURL=openrouter.d.ts.map