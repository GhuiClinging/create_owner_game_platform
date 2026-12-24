# D6 · 参考图调用 HTTP 400 根因与 vendor 固化

> 日期：2026-10-13
> 范围：`@amaster.ai/pi-image-gen` 的 OpenRouter 参考图（image-to-image）通道
> 结论：**上游 bug（非本机环境）**；已本地固化（vendor）修复并双路径验证通过
> 关联：`pi-extensions/pi-image-gen/VENDOR.md`、`reports/D5-真实端到端首跑与验收.md` §未决项 2

---

## 1. 现象

D5 首跑共 35 次 `image_generate`，失败 9 次；把事件流（`evidence/pi-events.jsonl`）里的
调用参数与结果对齐后，相关性 100%：

| 调用是否带 `image`（参考图） | 成功 | 失败 |
|---|---|---|
| 不带（纯文生图） | 26 | 2（网络错误，与本问题无关） |
| **带**（参考图 → 生图/编辑） | 0 | **7（全部 HTTP 400）** |

失败样本覆盖了各种组合——相对路径 / 绝对路径、PNG / JPG、带 / 不带 `size`——**全部 400**；
而带 `size` 的纯文生图成功。→ 与路径解析、图片格式、尺寸参数无关，**只要带参考图就必然 400**。
（`evidence/pi-stderr.log`：7 次 `OpenRouter HTTP 400 (bad-request)` + 2 次 `network-error`。）

## 2. 根因

`@amaster.ai/pi-image-gen` 的 OpenRouter 适配器构造 `input_references` 时**漏了必填的判别字段 `type`**：

```js
// dist/providers/openrouter.js（0.1.16；0.1.24 与上游 master 完全相同）
body.input_references = inputs.map((input) => ({
    image_url: { url: toDataUri(input) },   // ← 缺 "type": "image_url"
}));
```

OpenRouter 对 `POST /api/v1/images` 的 `input_references` 做严格 schema 校验，缺 `type` 直接拒绝。

### 决定性证据（A/B 对照，同图同模型）

只改 `type` 一处，其余完全一致：

| 变体 | 请求体 | 结果 |
|---|---|---|
| A | `[{"image_url":{"url":"data:image/png;base64,…"}}]`（扩展当前形状） | **HTTP 400** |
| B | `[{"type":"image_url","image_url":{"url":"data:image/png;base64,…"}}]`（官方文档形状） | **HTTP 200**，返回图像 |

变体 A 的原始报错正文（上游日志里看不到，被扩展的 body-free 错误摘要吞掉了）：

```json
{"success":false,"error":{"name":"ZodError","message":"[
  {\"code\":\"invalid_value\",\"values\":[\"image_url\"],
   \"path\":[\"input_references\",0,\"type\"],
   \"message\":\"Invalid input: expected \\\"image_url\\\"\"}]"}}
```

### 排除项

- **模型能力**：`GET /api/v1/images/models` 显示 `openai/gpt-5.4-image-2` 的
  `supported_parameters.input_references = {min:0,max:16}`、`input_modalities` 含 `image`。模型侧没问题。
- **本机网络/凭据**：文生图 26 次成功；4xx（而非 5xx/超时）。7 次 400 均为失败不计费。

## 3. 上游状态

- 该适配器由上游 PR **#70（2026-06-29 合入）** 引入；该 PR 的**单元测试断言的就是这个被拒的错误形状**
  （`input_references: [{image_url: {url: data:…}}]`）——所以修复时必须同步改测试。
- issue #69 / #70 讲的是"**路由到错误端点**"，与本次"**字段缺 `type`**"是不同问题。
- 核对结果：npm `latest` = **0.1.24** 与上游 **master 源码** `src/providers/openrouter.ts`
  **仍未修**（构造逻辑与 0.1.16 一致）。→ 升级不能解决，需上报。

## 4. 方案选择：vendor 固化

| 方案 | 补丁位置 | 升级/重装会否丢 | 结论 |
|---|---|---|---|
| 只改本机 `node_modules` | `~/.pi/agent/npm/…`（无版本控制） | **会**（版本变化 / `npm ci` / 换机即覆盖） | ❌ |
| 上游报缺陷 + 等发版 | 上游源码 | 不会 | ⏳ 周期不可控，先做不了 |
| **vendor 进仓库（采用）** | `pi-extensions/pi-image-gen/` | **不会** | ✅ |
| fork + `git:` 源安装 | 自己的 fork | 不会 | 备选（需维护 fork） |

实测佐证"会被覆盖"：临时目录复现中，补丁后普通 `npm install`（无变更）**仍在**；
但 `npm install …@latest`（版本变化）与 `npm ci` 后**均消失**。

## 5. 实施内容

1. **固化目录** `pi-extensions/pi-image-gen/`（相对上游 0.1.16 的唯一改动即上面那一行 `type`）：
   - 主包：`dist/`、`skills/`、`package.json`、`LICENSE`（丢弃 `preview.png`、`*.map`）
   - 依赖：`node_modules/@amaster.ai/pi-shared/`（零依赖，232 KB）——
     上游未给 pi 做别名注入，故必须随包；`@earendil-works/pi-ai`、`typebox` 由 pi 的
     jiti alias 表注入，**不需要带**
   - 体积：约 300 KB / 40 个文件；说明与再同步步骤见 `pi-extensions/pi-image-gen/VENDOR.md`
2. **`.gitignore` 精确例外**：`node_modules/` 被全局忽略，故为 vendor 目录开例外
   （`!pi-extensions/pi-image-gen/node_modules/` 及其 `/**`），否则依赖不会入库。
3. **生产路径同步** `config/environment.json`：`extensions.image_gen` 由 npm 路径改为 vendor 路径
   （dispatcher 用 `--no-extensions` + `-e`，**不读全局 settings**，不改这里生产就仍加载旧副本）。
4. **全局 settings** `~/.pi/agent/settings.json`：`packages` 里
   `"npm:@amaster.ai/pi-image-gen"` → 本地绝对路径（供交互式使用；本地源为原地读取，不复制、不 npm install）；
   `pi-image-gen` 配置块（`defaultModel` 等）不变。已备份原文件。

## 6. 验证

| 项 | 命令 / 结果 |
|---|---|
| 扩展注册 | `pi list` → 显示本地包路径 `/Users/openclaw/workspace/pi/pi-extensions/pi-image-gen` |
| 预检 | `python3 -m pi_factory.dispatcher preflight` → **28 项全绿**（`extension.image_gen` 指向 vendor 路径） |
| 单测 | `python3 -m unittest discover -s tests -q` → **Ran 210 tests … OK** |
| **E2E（settings 加载）** | `pi -p --tools image_generate … image=['ref.png']` → 返回 `Generated 1 image(s) via openrouter`；产物 `vendored_check.png` 960 KB / 1254×1254（参考图 768×512） |
| **E2E（生产式加载）** | `pi -p --no-extensions -e <vendor>/dist/index.js --tools image_generate … image=['ref.png']` → 成功；产物 `prod_check.png` 619 KB / 1254×1254（另见 §6.1 双臂对照） |

> 证据目录 `prep/scratch/d6-vendor-verify/`（gitignore）；以上命令即复现步骤。

### 6.1 生产同款 argv 双臂对照（2026-10-13 补测）

**目的**：用 dispatcher **实际拼装的那套 argv**（`--no-extensions` + `-e <扩展>`）验证；
并以"**同一命令、仅换 `-e` 路径**"作对照臂，把因果锁定到那一行补丁。

命令（唯一变量为 `-e`）：

```bash
pi -p --no-context-files --thinking off --no-extensions \
  -e <扩展路径> --session-dir ../s-<臂> --session-id t-<臂> \
  --tools image_generate \
  "Call the image_generate tool exactly once with: prompt='Redraw this reference image as a simple flat
   vector poster with bold shapes; keep the layout but simplify all detail', image=['ref.png'],
   filename='img2img_<臂>', outputDir='out'."
```

输入：真实大厅参考图 `…/reference-images/lobby/blackjack/ChatGPT Image 2026年9月5日 16_09_45 (1).png`
（1672×941 / 2.5 MB），两臂各自复制为 cwd 内 `ref.png`。

| | **A 臂：vendor（当前生产生效）** | **B 臂：npm 原版（对照）** |
|---|---|---|
| `-e` | `pi-extensions/pi-image-gen/dist/index.js` | `~/.pi/agent/npm/…/@amaster.ai/pi-image-gen/dist/index.js` |
| 工具返回 | ✅ `Generated 1 image(s) via openrouter` | ❌ `image_generate failed: OpenRouter rejected the request (HTTP 400)…` |
| stderr | 仅 1 行 session 提示，**无错误** | `[pi-image-gen] image_generate failed: OpenRouter HTTP 400 (bad-request)`（与 D5 同签名） |
| 产物 | `img2img_vendor.png`（1672×941 / 1.9 MB） | 无 |
| 墙钟 | 58 s（含 agent 回合 + 2.5 MB 上传 + 生成） | 9 s（快速拒绝） |
| pi 退出码 | 0 | **0（同样为 0）** |

产物真实性校验（排除"原图直传 / 空图"）：

| 指标 | 值 | 判读 |
|---|---|---|
| 尺寸 | 1672×941 | 与参考图一致（模型保留画幅） |
| 整体像素差 | 32.6 / 255 | 明显不同 → **是重绘，非直传** |
| 结构相关系数 | r = 0.476 | 构图/布局中度保留、风格被改写（图生图编辑的典型特征） |
| 灰度对比度（std） | 47.5（参考图 45.0） | 非空白 / 非退化 |
| 唯一色数 | 3614 / 4096 | 画面信息量正常 |

**结论与注意**

- **修复生效**：图生图在**生产同款 argv** 下可用；A/B 对照（同命令、同输入，仅扩展路径不同）把因果锁定为
  那一行 `type: 'image_url'`。
- **退出码不可作判据**：两臂 `rc` 均为 0 —— 必须看工具返回文本 / stderr（与 D5 成功判定修正同源）。
- **局限**：本次是"扩展层 + 生产同款 argv"验证，**未**跑完整 dispatcher 生产任务（数小时级）；
  dispatcher 只是拼装同一套参数。成本 ≈ **$0.018**（400 那次不计费）。
- 证据（gitignore，不提交）：`prep/scratch/d6b-img2img-test/`（两臂 `stdout.log` / `stderr.log`、产物、
  上下对照图 `compare.png`）。

## 7. 回退

1. `config/environment.json` 与 `~/.pi/agent/settings.json` 的 `image_gen` / `packages` 改回 `npm:` 形式；
2. 删除 `pi-extensions/pi-image-gen/`（及 `.gitignore` 中的例外行）。

## 8. 未决 / 后续

- **上游 issue 已提交**（2026-10-13，`TGYD-helige/pi`；**链接不纳入仓库跟踪**）：原计划用 `gh` 代发，
  但本机 `gh` 未登录、环境亦无 `GH_TOKEN`，改由用户在浏览器/登录后提交。正文与历史命令见
  `reports/D6-上游issue草稿.md` / `reports/D6-上游issue正文.md`。
- 上游修好后：按 `VENDOR.md`「重新同步」拉取新版并撤掉本补丁；届时可回退本目录。
- D5 报告中"商店海报改用截图合成"的绕行**可以恢复为 image-to-image**（新任务自然会用到）。
