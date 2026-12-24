import { loadPiSettings } from '@amaster.ai/pi-shared/settings';
import { sanitizeCapabilities } from './capabilities.js';
import { BUILT_IN_MODELS, DEFAULT_API_STYLE, DEFAULT_BASE_URL, ENV_VARS, findBuiltInModel, PROVIDER_DISPLAY_NAME, } from './models.js';
const SETTINGS_KEY = 'pi-image-gen';
/**
 * Conservative capability fallback for custom models that declare partial
 * capabilities (or inherit by id) but leave fields unset: today's generic
 * contract — n up to 8, any sniffable format, the global byte ceiling.
 * Custom models with neither an explicit declaration nor a built-in id match
 * get NO capabilities at all (generic schema, no validation), so their
 * behavior is unchanged.
 */
const GENERIC_CAPABILITIES = {
    nMax: 8,
    maxReferenceImages: 8,
    // Keep in sync with sniffMime's detectable set in image-input.ts.
    inputFormats: ['PNG', 'JPEG', 'GIF', 'WEBP', 'BMP', 'TIFF', 'HEIC', 'HEIF'],
    inputMaxBytes: 20 * 1024 * 1024,
};
/**
 * Resolve a custom model's capabilities: explicit per-field declarations win
 * (after a shape check — settings are a trust boundary), then the built-in
 * registry entry of the same id, then the generic contract. Mirrors
 * pi-video-gen's capability inheritance for custom models.
 */
function inheritCapabilities(modelId, explicit, owner) {
    const builtIn = findBuiltInModel(modelId)?.capabilities;
    if (!builtIn && !explicit)
        return undefined;
    const merged = { ...GENERIC_CAPABILITIES, ...builtIn };
    if (explicit) {
        for (const [key, value] of Object.entries(sanitizeCapabilities(explicit, owner))) {
            if (value !== undefined) {
                merged[key] = value;
            }
        }
    }
    return merged;
}
export function loadImageGenSettings(cwd, projectTrusted = false) {
    let settings;
    try {
        settings = loadPiSettings(SETTINGS_KEY, { cwd, projectTrusted });
    }
    catch {
        settings = {};
    }
    const defaultModel = process.env.PI_FACTORY_IMAGE_MODEL ?? settings.defaultModel;
    return { ...settings, defaultModel };
}
function buildBuiltInProvider(id, settings) {
    const override = settings.providers?.[id] ?? {};
    const apiKey = override.apiKey || process.env[ENV_VARS[id]];
    const provider = {
        id,
        api: DEFAULT_API_STYLE[id],
        baseUrl: override.baseUrl || DEFAULT_BASE_URL[id],
        name: PROVIDER_DISPLAY_NAME[id],
        builtIn: true,
    };
    if (apiKey)
        provider.apiKey = apiKey;
    if (override.headers)
        provider.headers = override.headers;
    return provider;
}
function buildCustomProvider(name, raw) {
    const api = raw.api;
    if (!api)
        return null;
    const baseUrl = raw.baseUrl || DEFAULT_BASE_URL[api];
    if (!baseUrl)
        return null;
    const provider = {
        id: name,
        api,
        baseUrl,
        name: raw.name ?? name,
        builtIn: false,
    };
    const apiKey = raw.apiKey;
    if (apiKey)
        provider.apiKey = apiKey;
    if (raw.headers)
        provider.headers = raw.headers;
    return provider;
}
function customModels(raw) {
    const list = raw.models ?? [];
    return list.flatMap((entry) => {
        if (typeof entry === 'string')
            return [{ id: entry, alias: entry }];
        const m = entry;
        if (!m.id)
            return [];
        const out = {
            id: m.id,
            alias: m.alias ?? m.id,
        };
        if (m.capabilities)
            out.capabilities = m.capabilities;
        return [out];
    });
}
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
export function resolveModel(modelOrAlias, settings) {
    const requested = modelOrAlias.trim();
    if (!requested)
        return { error: 'Model id is empty.' };
    for (const [name, raw] of Object.entries(settings.customProviders ?? {})) {
        const provider = buildCustomProvider(name, raw);
        if (!provider)
            continue;
        for (const model of customModels(raw)) {
            if (model.alias === requested || model.id === requested) {
                const resolved = { provider, remoteId: model.id, requestedId: requested };
                const capabilities = inheritCapabilities(model.id, model.capabilities, `customProviders.${name} model "${model.id}"`);
                if (capabilities)
                    resolved.capabilities = capabilities;
                return resolved;
            }
        }
    }
    const builtIn = findBuiltInModel(requested);
    if (builtIn) {
        const provider = buildBuiltInProvider(builtIn.provider, settings);
        if (provider?.apiKey) {
            const resolved = {
                provider,
                remoteId: builtIn.remoteId ?? builtIn.id,
                requestedId: requested,
            };
            if (builtIn.capabilities)
                resolved.capabilities = builtIn.capabilities;
            return resolved;
        }
        // Built-in match without a configured API key — fall through so a
        // catch-all customProvider can still pick this up.
    }
    const slash = requested.indexOf('/');
    if (slash > 0) {
        const providerKey = requested.slice(0, slash);
        const remoteId = requested.slice(slash + 1);
        if (isBuiltInProviderId(providerKey)) {
            const provider = buildBuiltInProvider(providerKey, settings);
            if (provider)
                return { provider, remoteId, requestedId: requested };
        }
        const customRaw = settings.customProviders?.[providerKey];
        if (customRaw) {
            const provider = buildCustomProvider(providerKey, customRaw);
            if (provider)
                return { provider, remoteId, requestedId: requested };
        }
    }
    for (const [name, raw] of Object.entries(settings.customProviders ?? {})) {
        if (raw.models && raw.models.length > 0)
            continue;
        const provider = buildCustomProvider(name, raw);
        if (provider) {
            const resolved = { provider, remoteId: requested, requestedId: requested };
            if (builtIn?.capabilities)
                resolved.capabilities = builtIn.capabilities;
            return resolved;
        }
    }
    return { error: unknownModelError(requested, settings) };
}
function unknownModelError(requested, settings) {
    const customNames = Object.keys(settings.customProviders ?? {});
    const lines = [`Unknown image model "${requested}".`];
    if (customNames.length > 0) {
        const explicit = customNames.filter((n) => {
            const m = settings.customProviders?.[n]?.models;
            return m && m.length > 0;
        });
        if (explicit.length > 0) {
            lines.push(`Configured customProviders with explicit model lists: ${explicit.join(', ')}. The requested id didn't match any of their entries.`);
        }
        lines.push(`To accept any model id without listing it, omit the "models" field on a customProvider — that provider then becomes a catch-all.`);
    }
    const builtInIds = listKnownModelIds();
    lines.push(`Built-in model ids: ${builtInIds.slice(0, 10).join(', ')}${builtInIds.length > 10 ? ', ...' : ''}.`);
    return lines.join(' ');
}
export function listKnownModelIds() {
    return BUILT_IN_MODELS.flatMap((m) => [m.id, ...(m.aliases ?? [])]);
}
export function listConfiguredProviders(settings) {
    const out = [];
    for (const id of ['openai', 'gemini', 'dashscope', 'openrouter', 'ark']) {
        const provider = buildBuiltInProvider(id, settings);
        if (provider?.apiKey)
            out.push({ ...provider, catchAll: false, modelCount: 0 });
    }
    for (const [name, raw] of Object.entries(settings.customProviders ?? {})) {
        const provider = buildCustomProvider(name, raw);
        if (provider) {
            const modelCount = raw.models?.length ?? 0;
            out.push({ ...provider, catchAll: modelCount === 0, modelCount });
        }
    }
    return out;
}
function isBuiltInProviderId(value) {
    return (value === 'openai' ||
        value === 'gemini' ||
        value === 'dashscope' ||
        value === 'openrouter' ||
        value === 'ark');
}
//# sourceMappingURL=config.js.map
