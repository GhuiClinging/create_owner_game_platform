# vendored: pi-image-gen（本地固化）

本目录是第三方扩展 **`@amaster.ai/pi-image-gen`** 的**本地固化（vendor）副本**，
pi 直接从本仓库加载它，不再从 `~/.pi/agent/npm/node_modules/` 加载。

## 为什么固化

上游 OpenRouter 适配器在构造参考图入参时**漏了必填的判别字段**，导致"参考图 → 生图"
（image-to-image）**逢调必 HTTP 400**：

```
POST https://openrouter.ai/api/v1/images
{ "model": "openai/gpt-5.4-image-2", "prompt": "…",
  "input_references": [ { "image_url": { "url": "data:image/png;base64,…" } } ] }   ← 缺 "type"
→ 400 ZodError: input_references[0].type: Invalid input: expected "image_url"
```

补上 `type: 'image_url'` 后同一请求返回 200（实测见 `reports/D6-…`）。

**上游至今未修**（本地 0.1.16、npm `latest` 0.1.24 的 `dist/providers/openrouter.js`
构造逻辑完全相同）。若仅改本机 `node_modules`，任何一次扩展升级 / 重装 / 换机都会**无声覆盖**补丁；
故改为 vendor 进仓库，使其受 git 管理、可复现、可审计。

## 来源

| 项 | 值 |
|---|---|
| 上游包 | `@amaster.ai/pi-image-gen` |
| 版本（基线） | `0.1.16` |
| 上游仓库 | `github.com/TGYD-helige/pi`（`packages/pi-image-gen`） |
| 许可证 | Apache-2.0（见 `LICENSE`） |
| 依赖 | `@amaster.ai/pi-shared`（同版本，零依赖，随包固化于 `node_modules/`） |

## 相对上游的改动

### 1. OpenRouter 参考图判别字段

`dist/providers/openrouter.js`：

```diff
         if (inputs && inputs.length > 0) {
             body.input_references = inputs.map((input) => ({
+                type: 'image_url',
                 image_url: { url: toDataUri(input) },
             }));
         }
```

### 2. 保留 Image API 的实际费用（D18）

OpenRouter 的 Image API 成功响应自带 `usage.cost`，但上游 `parseImagesResponse()` 只返回图片数组，
把整块 usage 丢弃，导致任务无法核算生图费用。本地补丁只白名单透传安全字段：

- `cost` / `is_byok`；
- prompt / completion / total / image token 计数；
- 固定的 `currency=USD`、`source=provider_reported`。

它们以 `ImageGenResult.billing` 返回，最终落在 pi 事件的
`tool_execution_end.result.details.billing`；原始响应、提示词、URL、header 和凭据均不透传。
provider 已产生费用但随后本地写图失败时，billing 会附在受信任的 `ImageGenError` 上并随错误 tool result
返回，避免“已扣款但账本漏记”。不含合法非负 `usage.cost` 的 provider 响应不做价格猜测。

涉及编译产物：

- `dist/providers/openai.js` / `.d.ts`；
- `dist/generate.js`；
- `dist/errors.js` / `.d.ts`；
- `dist/index.js` / `.d.ts`；
- `dist/types.d.ts`。

### 3. 使用生产系统生图模型

`dist/config.js` 优先读取调用方传入的 `PI_FACTORY_IMAGE_MODEL`，否则沿用扩展自身的模型选择。不再读取已退役的原生生产配置。创游默认不开启此扩展。

### 4. 并发批量生图工具 `image_generate_batch`（D44）

`dist/index.js` / `dist/index.d.ts` 在保留单张 `image_generate` 的同时新增批量并发工具 `image_generate_batch`：

- 入参 `items`（1–16 项，单条参数复用 `buildImageToolParameters(caps)`）与可选 `concurrency`（默认 `4`，允许 `1..6`）；
- 采用固定大小异步工作池并发调用既有 `runGenerate(item, cwd, signal)`；单条失败在条目内捕获并保留 `billingForError(error)`，绝不中断同批其余条目；
- `details` 严格白名单透传 `{ total, succeeded, failed, model, results, billings }`（不含原始响应、URL 或凭据）；即便全批均失败也通过 `details.billings` 保留已扣费记录。

### 5. OpenRouter 像素尺寸必填与预算门禁（防漏传 `size` 默认出 4K）

OpenRouter 上的 `minimax/minimax-h3-image-highspeed` 在请求未带 `size` 时默认输出 4K（`4096×4096` / `5856×2880`，约 `16,384` 生图 token，单价约 `$0.13–$0.15`，为 1K 的 3–4 倍）。本地补丁同时覆盖 `image_generate` 与 `image_generate_batch`：

- `dist/index.js`：OpenRouter 像素尺寸模型下将 `size` 设为 schema 必填项并补充明确指引，`/image-gen generate` 手工命令默认传 `1024x1024`；
- `dist/capabilities.js` / `.d.ts` + `dist/generate.js`：在发出网络请求前执行 `enforceOpenRouterPixelSize`，拒绝缺失、非 `<width>x<height>`、单边超出 `256–2048px` 或总像素大于 `2,200,000` 的请求（`$0` 拦截并提示目标尺寸，规范化为小写 `wxh`）。

### 6. 批量生图单条瞬态错误短退避重试（D48）

`dist/index.js` / `dist/index.d.ts` 在 `runImageBatch` 单条目执行逻辑中内置瞬态重试：

- 遇到上游瞬态错误（`HTTP 429 / 500 / 502 / 503 / 504` 或网络断流/超时 `timeout`/`unreachable`/`network-error`）时，自动按 `1.5s`、`3s` 短退避最多重试 2 次（支持 `AbortSignal` 立即取消）；
- 认证/参数错误（`HTTP 400 / 401 / 403 / 404 / 422`）及主动取消不重试；
- 计费账本 `details.billings` 按所有尝试的实际 provider 响应严格累计，不漏记任何已扣费请求。

### 7. OpenRouter 极端长宽比预拦截与小像素尺寸自动升采样（D49）

`dist/capabilities.js` / `dist/capabilities.d.ts` 与 `dist/index.js` 在 `enforceOpenRouterPixelSize` 中消除小图 `HTTP 400` 试错：

- 极端长宽比（`> 3:1` 如 `1024x256`）在发网前 `$0` 本地拦截并给出推荐标准尺寸；
- 合法比例（`1:3..3:1`）但总像素低于 `786,432`（如 `512x512`、`768x768`、`512x768`、`1024x512`）的请求自动按原比例升采样至 `~1K`（`1,048,576` 目标像素，对齐 `32px` 倍数，单边不超过 `2048px`、总像素不超过 `2,200,000`），零报错直通生成。

### 8. 升采样 32 像素网格比例不变量与确权 `$0` 拒绝账单标记（D55）

`dist/capabilities.js`、`dist/errors.js`、`dist/generate.js`、`dist/index.js` 修复两项生产长跑缺陷：

- `enforceOpenRouterPixelSize()` 改用构造性 32 像素整数网格求解器，强制满足 `256 <= short <= long <= 2048`、`long <= 3 * short` 与 `786,432 <= long * short <= 2,200,000`，消除 `768x256` / `1152x384` 等合法 `3:1` 尺寸被独立取整为 `1760x576`（`3.0556:1 > 3.0`）触发 OpenRouter HTTP 400 的 bug；
- `errors.js` 新增 `unbilledRejectionBilling()`（`source: 'unbilled_rejection', cost: 0`），仅附加在本地预检拦截与 HTTP `400/401/403/404/422/429` 明确未扣费拒绝上；HTTP `5xx`、超时与响应后错误仍保持 fail-closed。`image_generate_batch` 仅在条目最终失败且未产生真实扣费时写入 1 条该标记，供 `pi_factory/costs.py` 保持精准 `actual` 成本。

除以上八组补丁外，其余文件与 npm `0.1.16` 发布物一致（仅删除了 `preview.png`、`*.js.map`、
`*.d.ts.map`）。

## 依赖处理

- `@amaster.ai/pi-shared`：**必须随包**（上游未给 pi 做别名注入）。已放在
  `node_modules/@amaster.ai/pi-shared/`，供 Node 从 `dist/` 逐级向上解析到。
  `.gitignore` 里对 `node_modules/` 开了**精确例外**，否则该依赖不会被提交。
- `@earendil-works/pi-ai`、`typebox`：**不需要带**——pi 的扩展加载器（jiti alias 表，
  `dist/core/extensions/loader.js`）会把它们指向宿主自带实现。

## 如何挂载

`~/.pi/agent/settings.json` 的 `packages` 用**本地绝对路径**（pi 对本地源是原地读取，不复制、不 npm install），
供应商连接参数沿用 `pi-image-gen` 设置。生产模型由仓库配置和订单快照决定。

```jsonc
"packages": [
  "npm:@tian.zuo/pi-web-search",
  "/Users/openclaw/workspace/pi/agent/extensions/image-gen"   // ← 原为 "npm:@amaster.ai/pi-image-gen"
]
```

用本地路径包（而非 `extensions` 单文件）挂载，是为了让 `package.json` 的 `pi` 字段一并生效，
**自带技能 `skills/image-gen` 也会被注册**。

## 重新同步上游（上游修好后）

```bash
SRC=~/.pi/agent/npm/node_modules/@amaster.ai/pi-image-gen   # 或从 npm tarball 解包
cp -R "$SRC/dist" agent/extensions/image-gen/
cp -R "$SRC/skills" agent/extensions/image-gen/
cp "$SRC/package.json" "$SRC/LICENSE" agent/extensions/image-gen/
find agent/extensions/image-gen -name "*.map" -delete
# 重新同步后逐项核对上游是否已包含“参考图 type”、“billing 透传”和“生产生图模型”；未包含的补丁必须重打
```

## 回退（回归官方 npm 包）

1. `~/.pi/agent/settings.json` 把 `packages` 里的本地路径改回 `"npm:@amaster.ai/pi-image-gen"`；
2. 删除本目录。

## 注意

- 改的是**编译产物 `dist/*.js`**（npm 包不含 TS 源码），与源码/sourcemap 不同步；
  改动请同步登记在本文件的 diff 一节。
- 本目录内容随仓库提交，**不参与任何密钥**；`defaultModel`/`apiKey` 引用仍在全局 settings 中。
