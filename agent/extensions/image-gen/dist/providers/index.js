import { ImageGenError } from '../errors.js';
import { arkAdapter } from './ark.js';
import { dashscopeAdapter } from './dashscope.js';
import { geminiAdapter } from './gemini.js';
import { openaiAdapter } from './openai.js';
import { openrouterAdapter } from './openrouter.js';
const ADAPTERS = {
    openai: openaiAdapter,
    gemini: geminiAdapter,
    dashscope: dashscopeAdapter,
    openrouter: openrouterAdapter,
    ark: arkAdapter,
};
export function getAdapter(api) {
    const adapter = ADAPTERS[api];
    if (!adapter)
        throw new ImageGenError(`Unsupported api "${api}".`, `unsupported api "${api}"`);
    return adapter;
}
//# sourceMappingURL=index.js.map