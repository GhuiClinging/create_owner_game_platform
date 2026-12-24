# 正式开发前准备工作 TODO

> **历史归档（2026-11-17）**：准备阶段历史记录，不再作为现行规范。
> 现行状态见 [`current.md`](../current.md)，架构见 [`整体设计.md`](整体设计.md)。

> 工作区：`/Users/openclaw/workspace/pi`
> 目标：在正式开发（dispatcher 编码、包名模块实现、集成联调）之前，完成全部决策冻结、环境基线、冒烟验证与定稿产物。
> 日期：2026-10-10（清单定稿）｜状态更新：2026-10-27
> 状态：**准备阶段 0–10 步全部完成并通过**；正式开发 **D1–D25 已实现，D26 Phase 1–5 已完成（引擎抽象/调度/Unity pipeline/真实试点/文档回填/证据落盘修复）**
> （D5 首跑成功；D6–D25 见 `reports/`；D26 Phase 6 待实施），
> 首次真实端到端已跑通、2026-10-15 `slots` 全链生产成功；2026-10-19 `teenpatti14io1qg7rtpw`
> 在 provider fallback 修复后生产成功并完成 LinkCat 注册上传；`teenpattid9jr5w9gnj5p` 与
> `teenpattiov5dua8bguc0` 已验证 D19 手动放行；2026-10-20 `teenpattiwt8okrcv0bk1` resume 生产成功
> （见 `current.md`；D21–D25 见 `reports/`）
> **本文件是准备阶段历史记录**；当前进度以 `current.md` 为准，当前架构以 `docs/整体设计.md` 为准。
> D26 Unity 接入基线已形成；Phase 1（引擎抽象 + 双提示词模板）与 Phase 2（调度与控制台引擎化）
> 已于 2026-10-24 实施；Phase 3 Step 0–7（pipeline + Editor C# + `new-project`/`test`/`export`/
> `package`/`verify-bundle`/`build-verify`/`verify-bundle --rebuild`，空工程六步冒烟与全新目录重建
> 均通过 D11，SHA/预检/回归已收口）已完成；Phase 4（2026-10-26）完成真实试点
> `gomokujp4mo3s3kjph`（`gomoku`/PANEXIA）；Phase 5（2026-10-27）完成文档回填；Phase 6 待实施，
> 见 `docs/D26-Unity引擎接入基线.md` 与 `reports/D26-Unity引擎接入.md`。

## 执行顺序与依赖

- **核心串行路径**：第 0 → 1 → 2 → 3 → 4 → 5 → 10（冒烟不过先解决，再往下）
- **可与冒烟并行**：第 6 → 7 → 8（提示词 v3）、第 9
- **需要你审阅确认**：第 6（游戏注册表）、第 9（包名模块设计稿）
- 第 8 依赖第 2、6、7 的结论

---

## 第 0 步 · 工作区初始化

- [x] 在 `/Users/openclaw/workspace/pi` 执行 `git init`，建立目录骨架：`docs/`、`decisions/`、`prep/`、`templates/`、`pi-extensions/`、`state/`
- [x] 编写 `AGENTS.md`（本仓库对 agent 的工作规则）
- [x] 编写 `README.md`（项目定位与入口）
- [x] 建立 `.gitignore`（忽略 `output/`、`state/`、临时冒烟产物等）

**产出**：可用的仓库骨架
**通过标准**：目录齐全、可提交

## 第 1 步 · 决策冻结清单

- [x] 将本次对话确认的全部决策整理成 `decisions/00-生产约束清单.md`
- [x] 覆盖：模型与 thinking=max、扩展三件套、生图模型、任务编号规则、一次一个调度、无验收层、无清理策略、手动上传、6 款游戏、技术栈 Python、安全边界等

**产出**：决策清单文档
**通过标准**：无遗漏，后续工作统一引用

## 第 2 步 · 环境基线固化

- [x] 记录并写成一个配置文件（供提示词渲染器与 dispatcher 引用）：
  - Cocos Creator CLI：`/Applications/Cocos/Creator/3.8.8/CocosCreator.app/Contents/MacOS/CocosCreator`
  - Cocos engine native：`/Applications/Cocos/Creator/3.8.8/CocosCreator.app/Contents/Resources/resources/3d/engine/native`
  - Android SDK：`/Users/openclaw/Library/Android/sdk`
  - JDK17：`/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home`
  - NDK：`28.1.13356709`
  - AVD：`Pixel_10`
  - 字体库：`/Users/openclaw/Library/LinkCatLocalGameFactory/font-library`
  - 参考图库：`/Users/openclaw/Library/LinkCatLocalGameFactory/reference-images/lobby`
  - 公共导出脚本：本仓库 `pipeline/cocos_android_pipeline.py` + 版本/SHA
    （2026-10-14 D12 从 `/Users/openclaw/workspace/a-to-b/bundle/py/` 迁入；当前 v1.3.0；见 `decisions/00` §19）
  - pi 版本锁：`0.86.1`（准备阶段不升级）

**产出**：环境基线配置文件
**通过标准**：路径与版本经一次实机核对

## 第 3 步 · pi 基础冒烟（S1）

- [x] 在隔离 scratch 目录跑最小任务：`pi -p --mode json`
- [x] 验证 `--no-extensions -e ...` 只加载指定扩展（当前 4 个，含 `command-guard`；工具面仍为 read/bash/edit/write + web_search + image_generate）
- [x] 验证长命令（分钟级，模拟构建类）执行行为
- [x] 验证 `--session-dir` + `--name` + 会话续跑
- [x] 验证退出码与 `pi-events.jsonl` 事件流落盘

**产出**：确定的完整启动命令 + 冒烟报告（存 `prep/`）
**通过标准**：以上全部通过；否则先解决再进入 S2

## 第 4 步 · 生图冒烟（S2）

- [x] headless 下调用 `image_generate` 成功出图
- [x] 记录实际返回的模型 id（应为 `openai/gpt-5.4-image-2`）
- [x] 任务级 `.pi/settings.json` 将输出目录固定到任务目录并验证生效
- [x] 验证 OpenRouter 凭据链路可用

**产出**：任务级 `.pi/settings.json` 模板 + 冒烟报告
**通过标准**：出图成功、模型 id 正确、输出路径符合预期

## 第 5 步 · 图片治理冒烟（S3，含 context-guard 移植）

- [x] 编写探针扩展：在 `before_provider_request` 记录每次出站请求的字节数
- [x] 复现基线：连续读多张大图（复用现有参考图，不额外生图省成本），记录请求体积
- [x] 把你 opencode 的 `context-guard` 移植为 pi 扩展（只保留最新一条含图消息，其余替换为文字说明；非破坏性）
- [x] 复测：请求体积有界
- [x] 验证压缩摘要（compaction）调用是否仍带图；若带图则追加 payload 级兜底

**产出**：可用的 `agent/extensions/context-guard/` + 数字化验收报告（D32 后路径）
**通过标准**：长会话请求体积有界，图片质检能力保留（最新图可见、旧图可重读）

## 第 6 步 · 游戏注册表定稿

- [x] 审阅并修订注册表草案（6 款：blackjack、slots、teen-patti、ludo、gomoku、puzzle；D9 新增 gold-miner，现 7 款）
- [x] 落盘 `registry.json`（含 category、orientation、玩法描述、参考图目录）
- [x] 落盘选择策略（默认最久未生产）与参考图挑选规则（最少使用优先 + 记录选中文件）

**产出**：`registry.json` + 使用记录约定
**通过标准**：你审核通过

## 第 7 步 · 输出/证据布局冻结

- [x] 冻结任务目录骨架：
  `output/<YY-MM-DD>/<任务编号>/{ <任务编号>.zip, production/, delivery-staging/, evidence/{reports,build-logs,test-results,source,runtime,acceptance.apk,SHA256SUMS} }`
- [x] 明确系统侧追加文件：`evidence/prompt.md`、`evidence/pi-events.jsonl`、`evidence/run-summary.json`
- [x] 与提示词 v3 的路径写法联动确认
- 当前布局以 [`docs/输出与证据布局.md`](输出与证据布局.md) 为准（D18 `cost-summary.json`、D20-B `design-banned-names.json`、D25 `store-posters.json` 等追加证据）。

**产出**：布局约定（文档 + 提示词同步）
**通过标准**：所有路径固定、无歧义

## 第 8 步 · 提示词 v3 定稿

- [x] 将 `~/Documents/交付ZIP生产Prompt-v2.md` 迁入 `templates/`
- [x] 删除/replace Gomoku 基准路径段（改为"以公共脚本内嵌基准校验为准"）
- [x] 牌类术语改为通用措辞（对 slots/puzzle/arcade 等适用）
- [x] 加入无人值守声明（不提问、不等待确认、自主决策、阻塞继续）
- [x] 修正"方向冲突"措辞（agent 无权改类别/方向，只能报告）
- [x] 删除或改造"历史设计"悬空句
- [x] 补生图约定（模型固定、张数预算、输出目录、素材来源说明固定文件名与格式）
- [x] icon 规格固定为 1024×1024 PNG
- [x] 固定四份验收报告与证据文件名，并加机器可读状态 JSON 要求
- [x] 补"从模拟器真实截屏"与"长输出写日志"要求
- [x] 改造成 `{{占位符}}` 形式（5 项必填 + 类别/方向 + 环境路径块），并输出占位符清单

**产出**：`templates/` 提示词 v3 模板 + 占位符清单
**通过标准**：占位符覆盖全部待填位置；你审核通过

## 第 9 步 · 包名模块设计稿

- [x] 生成规则：3~4 段、首段 `com/org/net/iodev`、结合玩法、总长 ≤ 40 字符、末段不为 `cn/app/game`
  （**D8（2026-10-13）修订**：玩法词段 = `1 随机小写字母 + 玩法词 + 4 随机小写字母`，末段长度按总长预算取值）
- [x] 本地永久去重存储设计（新状态库）
- [x] Google 注册状态查询（复用现有 API key 与接口语义）
- [x] 失败/重试语义与证据记录设计
- [x] 输出设计稿供你审核（已实现，D1）

**产出**：包名模块设计稿
**通过标准**：你审核通过

## 第 10 步 · 准备工作验收（进入正式开发的门槛）

- [x] 第 3~5 步冒烟报告齐全且达到各自通过标准
- [x] 第 6~9 步产物全部定稿并经你确认
- [x] 汇总准备阶段结论，明确进入正式开发

**产出**：准备阶段验收小结
**通过标准**：以上全部满足

---

## 附：正式开发阶段（不在本清单内，仅供边界参考）

> 状态（2026-10-27）：**D1–D25 已实现；D26 Phase 1–5 已完成（引擎抽象/调度/Unity pipeline/真实试点/文档回填），Phase 6 待实施**。D1 identity / D2 registry / D3 prompt / D4 dispatcher / D5 首跑成功
> （任务 `blackjackujia7yyotzaz`，交付 ZIP + 人工验收通过）/ D6 参考图 400 vendor 固化 / D7 失败自愈转正 /
> D8 包名玩法词段调整（玩法词段 = 1 随机小写字母 + 玩法词 + 4 随机小写字母）/ D9 注册新游戏 `gold-miner`
> （黄金矿工，ARCADE / LANDSCAPE，参考图库扩到 10 张）/ D10 运行控制台（终端 TUI）/ D11 Android 交付标准冻结 /
> D12 公共脚本迁入 `pipeline/`（v1.2.1）/ D13 控制台进度看板 / D14 `linkcat` 入口 /
> D15 设计差异化硬分配 / D16 字体库扩充（10→18 家族）与哈希锁 /
> D17 控制台进度显示修正（v1.3；首次真实生产 `slots` 实测驱动）/
> D18 任务成本账本、控制台显示与历史回填（v1.4.1）/ D19 控制台手动选择放行每日一包（v1.5，
> 已在真实生产中使用）/ D20 设计池扩容与容量实测 / D20-B 名称禁止清单完整化 /
> D21/D21-B CASINO 商店图强化 / D22 控制台 ATTEMPT / D23/D24 CASINO 图标品类元素与玩法名称标签 /
> D25 商店五图整张一次生图，见 `current.md` 与 `reports/`；D26 Phase 1–5 已完成
> （`engines.py` + Unity 模板 + dispatcher/preflight/TUI 引擎化；Unity pipeline + Editor C#；
> Phase 4 真实试点 `gomokujp4mo3s3kjph`；Phase 5 文档回填），Phase 6 待实施，见
> `docs/D26-Unity引擎接入基线.md` 与 `reports/D26-Unity引擎接入.md`。

- dispatcher 编码：模板渲染、环境注入、pi 拉起、事件落盘、并发锁、超时与续跑 ✅（D4，含 `preflight`/`status`）
- 包名模块实现 ✅（D1）
- 注册表/状态库实现、任务目录脚手架 ✅（D2）
- 集成联调 + 首次真实任务端到端试跑 ✅（D5，含 resume 续跑演练）
