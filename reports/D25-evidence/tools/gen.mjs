// D25 validation: full-poster V1 generator.
// Calls the same pi-image-gen generateImage() the pi tool uses, with reference images.
// Usage: node gen.mjs jobs.json
import { readFile, appendFile, mkdir } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

// 仓库根目录由本文件位置推导（tools -> D25-evidence -> reports -> repo），不依赖机器绝对路径。
const cwd = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');
const distDir = resolve(cwd, 'pi-extensions/pi-image-gen/dist');
let generateImage;
let loadImageGenSettings;
try {
  ({ generateImage } = await import(resolve(distDir, 'generate.js')));
  ({ loadImageGenSettings } = await import(resolve(distDir, 'config.js')));
} catch (error) {
  console.error(`FATAL: cannot load pi-image-gen from ${distDir}: ${String(error?.message ?? error)}`);
  console.error('Build it first: pnpm -C pi-extensions/pi-image-gen build');
  process.exit(4);
}
const jobsPath = process.argv[2];
if (!jobsPath) {
  console.error('usage: node gen.mjs <jobs.json>');
  process.exit(2);
}
const settings = loadImageGenSettings(cwd, true);
if (!settings || !settings.defaultModel) {
  console.error('FATAL: image-gen settings/defaultModel not loaded');
  process.exit(3);
}
let parsedJobs;
try {
  parsedJobs = JSON.parse(await readFile(jobsPath, 'utf8'));
} catch (error) {
  console.error(`FATAL: cannot read jobs file ${jobsPath}: ${String(error?.message ?? error)}`);
  process.exit(4);
}
const jobs = parsedJobs?.jobs ?? [];
if (!Array.isArray(jobs)) {
  console.error('FATAL: jobs file must contain a "jobs" array');
  process.exit(4);
}
for (const [index, job] of jobs.entries()) {
  const where = `jobs[${index}]`;
  if (!job || typeof job !== 'object' || Array.isArray(job)) {
    console.error(`FATAL: ${where} must be an object`);
    process.exit(4);
  }
  for (const key of ['id', 'prompt', 'filename', 'outputDir']) {
    if (typeof job[key] !== 'string' || !job[key].trim()) {
      console.error(`FATAL: ${where}.${key} must be a non-empty string`);
      process.exit(4);
    }
  }
  if (job.attempts !== undefined && (!Number.isInteger(job.attempts) || job.attempts < 1)) {
    console.error(`FATAL: ${where}.attempts must be a positive integer`);
    process.exit(4);
  }
  if (job.promptPath !== undefined && (typeof job.promptPath !== 'string' || !job.promptPath.trim())) {
    console.error(`FATAL: ${where}.promptPath must be a non-empty string when provided`);
    process.exit(4);
  }
}
const manifest = resolve(cwd, 'reports/D25-evidence/samples/logs/generations.jsonl');
// 计费/证据日志是唯一记录；日志目录必须在生成前就绪，不能靠写盘失败后的 WARN 兜底。
try {
  await mkdir(dirname(manifest), { recursive: true });
} catch (error) {
  console.error(
    `FATAL: cannot create log directory ${dirname(manifest)}: ${String(error?.message ?? error)}`,
  );
  process.exit(4);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// pi-image-gen 的 ImageGenError 没有稳定的 error.code；用其净化后的 logSummary
// （provider + HTTP 状态，如 "OpenAI HTTP 401 (auth)"）区分不可重试错误，避免重复计费。
const NON_RETRYABLE = /HTTP (?:400|401|403|404|422)\b|missing API key|rejected the API key|rejected the request/i;
const isRetryable = (error) =>
  !NON_RETRYABLE.test(`${error?.logSummary ?? ''}\n${error?.message ?? ''}`);
function defaultPromptPath(id) {
  const cut = id.lastIndexOf('-');
  return cut === -1
    ? `reports/D25-evidence/samples/prompts/${id}.txt`
    : `reports/D25-evidence/samples/prompts/${id.slice(0, cut)}/${id.slice(cut + 1)}.txt`;
}
const failed = [];

for (const job of jobs) {
  const started = Date.now();
  if (job.skipIfExists) {
    // pi-image-gen 按返回的 MIME 决定扩展名（见 generate.js 的 MIME_TO_EXT），
    // 只查 .png 会在 provider 返回 jpg/webp/gif 时重复生图并重复计费。
    const exts = ['png', 'jpg', 'jpeg', 'webp', 'gif'];
    const guess = exts
      .map((ext) => resolve(cwd, job.outputDir, `${job.filename}.${ext}`))
      .find((path) => existsSync(path));
    if (guess) {
      console.log(`SKIP ${job.id} (exists: ${guess})`);
      continue;
    }
  }
  let lastErr = null;
  const maxAttempts = job.attempts ?? 3;
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const result = await generateImage(
        {
          prompt: job.prompt,
          image: job.image,
          size: job.size,
          quality: job.quality,
          filename: job.filename,
          outputDir: job.outputDir,
          n: 1,
        },
        { cwd, settings },
      );
      const entry = {
        id: job.id,
        promptPath: job.promptPath ?? defaultPromptPath(job.id),
        image: job.image,
        size: job.size,
        quality: job.quality ?? null,
        model: result.model,
        provider: result.provider,
        paths: result.images.map((i) => i.path),
        billing: result.billing ?? null,
        seconds: Math.round((Date.now() - started) / 1000),
        attempt,
        at: new Date().toISOString(),
      };
      // 图片已生成并计费；日志写入失败不能触发重试，否则会重复生图/重复计费。
      try {
        await appendFile(manifest, JSON.stringify(entry) + '\n', 'utf8');
      } catch (logError) {
        console.error(`WARN ${job.id}: success log not written: ${String(logError?.message ?? logError)}`);
      }
      console.log(`OK ${job.id} -> ${entry.paths.join(', ')} (${entry.seconds}s, attempt ${attempt})`);
      lastErr = null;
      break;
    } catch (error) {
      const entry = {
        id: job.id,
        image: job.image,
        size: job.size,
        error: String(error?.message ?? error),
        code: error?.code ?? null,
        billing: error?.billing ?? null,
        seconds: Math.round((Date.now() - started) / 1000),
        attempt,
        at: new Date().toISOString(),
      };
      // 失败日志同样不能因为写盘错误让脚本崩溃（尤其 logs 目录缺失时）。
      try {
        await appendFile(manifest, JSON.stringify(entry) + '\n', 'utf8');
      } catch (logError) {
        console.error(`WARN ${job.id}: failure log not written: ${String(logError?.message ?? logError)}`);
      }
      lastErr = entry.error;
      const retryable = isRetryable(error);
      console.error(`FAIL(${attempt}) ${job.id}: ${entry.error}${retryable ? '' : ' (non-retryable)'}`);
      if (!retryable) break;
      if (attempt < maxAttempts) await sleep(attempt === 1 ? 10000 : 25000);
    }
  }
  if (lastErr) {
    console.error(`GIVE-UP ${job.id}`);
    failed.push(job.id);
  }
}
if (failed.length) {
  console.error(`SUMMARY ${failed.length}/${jobs.length} job(s) failed: ${failed.join(', ')}`);
  process.exitCode = 1;
}
