import { sleep } from "../utils/sleep.js";

const CONNECTION_RETRY_DELAYS_MS = [2_000, 10_000, 20_000, 20_000, 20_000];

/** Both the UI's willRetry and the actual retry must use the same remaining budget. */
export function nextModelRetry(policy, message, completedRetries, exponentialDelay) {
    if (!policy?.enabled || !(policy.maxRetries > 0)) return undefined;
    const isConnectionError = /connection.?error/i.test(message.errorMessage);
    const maxAttempts = isConnectionError ? CONNECTION_RETRY_DELAYS_MS.length : policy.maxRetries;
    if (completedRetries >= maxAttempts) return undefined;
    const attempt = completedRetries + 1;
    const delayMs = isConnectionError
        ? CONNECTION_RETRY_DELAYS_MS[completedRetries]
        : exponentialDelay(policy, attempt);
    return { attempt, maxAttempts, delayMs };
}

/** Apply the same policy to a model request made for compaction or a branch summary. */
export async function retryModelCall(produce, policy, signal, callbacks, isRetryable, exponentialDelay) {
    let completedRetries = 0;
    for (;;) {
        const response = await produce();
        const step = isRetryable(response) && nextModelRetry(policy, response, completedRetries, exponentialDelay);
        if (!step) {
            if (completedRetries > 0) {
                if (response.stopReason === "error") {
                    await callbacks?.onRetryFinished?.(false, completedRetries, response.errorMessage);
                } else {
                    await callbacks?.onRetryFinished?.(response.stopReason !== "aborted", completedRetries);
                }
            }
            return response;
        }
        completedRetries = step.attempt;
        await callbacks?.onRetryScheduled?.(step.attempt, step.maxAttempts, step.delayMs, response.errorMessage);
        try {
            await sleep(step.delayMs, signal);
        } catch (error) {
            await callbacks?.onRetryFinished?.(false, step.attempt, response.errorMessage);
            if (!signal?.aborted) throw error;
            const { errorMessage, ...rest } = response;
            return { ...rest, stopReason: "aborted" };
        }
        await callbacks?.onRetryAttemptStart?.();
    }
}
