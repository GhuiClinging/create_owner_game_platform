import assert from "node:assert/strict";
import { generateBranchSummary } from "../../agent/runtime/dist/bundle/index.js";

const timer = globalThis.setTimeout;
globalThis.setTimeout = (fn, ms, ...args) => timer(fn, 1, ...args);
const entries = [{ type: "message", message: { role: "user", content: "Summarize.", timestamp: 1 } }];

for (const cancel of [false, true]) {
    const controller = new AbortController();
    const waits = [];
    let calls = 0;
    const summary = await generateBranchSummary(entries, {
        model: { contextWindow: 32000, maxTokens: 512 },
        retry: { enabled: true, maxRetries: 3, baseDelayMs: 2000 },
        signal: controller.signal,
        streamFn: () => {
            calls++;
            return { result: async () => ({ stopReason: "error", errorMessage: "Connection error.", content: [] }) };
        },
        callbacks: {
            onRetryScheduled(attempt, maxAttempts, ms) {
                waits.push(ms);
                assert.equal(attempt, waits.length);
                assert.equal(maxAttempts, 5);
                if (cancel) queueMicrotask(() => controller.abort());
            },
        },
    });
    if (cancel) {
        assert.equal(summary.aborted, true);
        assert.equal(calls, 1);
        assert.deepEqual(waits, [2000]);
    } else {
        assert.match(summary.error, /Connection error/);
        assert.equal(calls, 6);
        assert.deepEqual(waits, [2000, 10000, 20000, 20000, 20000]);
    }
}
