import { appendFileSync } from "node:fs";

// Exercise the real SDK transport without opening a socket. Only the retry timers are accelerated.
export default function () {
    const outcomes = JSON.parse(process.env.PI_TEST_OUTCOMES);
    const schedule = globalThis.setTimeout;
    const retryDelays = new Set([2_000, 4_000, 8_000, 10_000, 20_000]);
    if (process.env.PI_TEST_REAL_WAITS !== "1") {
        globalThis.setTimeout = (fn, ms, ...args) => schedule(fn, retryDelays.has(ms) ? 1 : ms, ...args);
    }
    globalThis.fetch = async () => {
        const started = performance.now();
        await new Promise(resolve => schedule(resolve, 50));
        const outcome = outcomes.shift();
        appendFileSync(process.env.PI_TEST_CALLS, JSON.stringify({ started, ended: performance.now(), outcome }) + "\n");
        if (outcome === "disconnect") throw new TypeError("simulated network disconnect");
        if (outcome !== "ok") {
            const status = outcome === "rate limit" ? 429 : 401;
            return Response.json({ error: { message: outcome ?? "unexpected extra request" } }, { status });
        }
        const chunk = { choices: [{ index: 0, delta: { role: "assistant", content: "ok" }, finish_reason: "stop" }] };
        return new Response("data: " + JSON.stringify(chunk) + "\n\ndata: [DONE]\n\n", {
            headers: { "Content-Type": "text/event-stream" },
        });
    };
}
