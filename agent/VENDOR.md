# Vendor Notes — agent runtime

> D32 阶段 1 vendor 与阶段 5 扩展迁移（2026-11-04）。本目录是生产 agent 运行时；
> 生产 dispatcher/控制台已切到 `bin/pi`（常规任务 2 `teenpattie7tdrjnwtnaa` 成功）。
> 2026-11-05 维护阶段新增并加固自研 `command-guard`（3 文件），清单重生成后为 7,773 行；
> 2026-11-06 合并前审查修复 command-guard 后再次重生成（行数不变）。

## 1. 组件

| 组件 | 版本 | 上游 | 本目录路径 | 许可证 |
|---|---|---|---|---|
| pi coding agent | **0.86.1** | `https://github.com/earendil-works/pi`（`packages/coding-agent`） | `runtime/` | MIT（`agent/LICENSE`） |
| pi-web-search | **0.8.1** | `https://github.com/TianZuo555/pi-extensions`（`packages/pi-web-search`） | `extensions/web-search/` | MIT（随包 `LICENSE`） |
| pi-image-gen | **0.1.16**（本地补丁） | `github.com/TGYD-helige/pi`（`packages/pi-image-gen`） | `extensions/image-gen/` | Apache-2.0（随包 `LICENSE`） |
| context-guard | 自研 | 本仓库 | `extensions/context-guard/` | 本仓库（自研，无第三方声明） |
| command-guard | 自研（2026-11-05 维护） | 本仓库 | `extensions/command-guard/` | 本仓库（自研，无第三方声明） |
| chord | 0.86.1 | pi 运行时外置依赖 | `runtime/node_modules/@earendil-works/chord/` | MIT |
| typebox | 1.3.27 | pi 运行时外置依赖 | `runtime/node_modules/typebox/` | MIT |
| jiti | 2.7.0 | pi 扩展加载器依赖 | `runtime/node_modules/jiti/` | MIT |
| @silvia-odwyer/photon-node | 0.3.4 | pi 图片缩放外置依赖 | `runtime/node_modules/@silvia-odwyer/photon-node/` | Apache-2.0 |

web-search 依赖闭包：**30 个物理包 / 24 个唯一包名**，5,121 个文件，65.55 MiB；
逐包名称、版本、许可证与路径见 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md)。

## 2. 裁剪与复制规则

### runtime

- 源目录全量复制，**排除 `node_modules/`**。
- 额外复制四个白名单包：`@earendil-works/chord`、`typebox`、`jiti`、`@silvia-odwyer/photon-node`。
- 四者缺一或版本不符即失败；不做递归依赖解析。`photon-node` 用于 read 工具/图片缩放。
- 同步工具在暂存副本上应用 [pi 0.86.1 连接重试补丁](../tools/runtime-patches/pi-0.86.1-connection-retry.patch)。补丁包含可读模块和生产入口加载的打包代码，升级时需对照新上游重新验证。[重试设计](../docs/D32-仓库内agent运行时.md#模型请求的连接重试)

### web-search

- 复制根包（排除其 `node_modules/`）。
- 源 npm 根存在 `package-lock.json` 时复制为 `agent/VENDOR.lock.json`，并逐包校验闭包版本；
  缺失时打印 warning，不静默通过。
- 递归解析 `dependencies` + **已安装的 `optionalDependencies`**；排除 `peerDependencies`（由 pi 宿主提供）。
- 必须纳入 optional 的原因：`defuddle/node` → `dist/markdown.js` 无条件 `require("turndown")`；
  只按 `dependencies` 会得到 RPC 能加载、实际抓取失败的残缺树。
- 依赖按 Node 解析路径保留嵌套版本（如 `htmlparser2/node_modules/dom-serializer`），不拍平。
- 排除包内的 `.gitmodules`（VCS 元数据，运行时不需要；当前环境也禁止在仓库内创建该文件名）。

## 3. 完整性与规模

| 项 | 值 |
|---|---|
| `agent/MANIFEST.sha256` | `a77c106daa9da39b8340c0cae9c030a186852f8366187d45a451bd3918a45d55` |
| `agent/VENDOR.lock.json` | `795a6137a34c2d3c87f54ac030260bf7c7f992b8f725100700909de198cfa414` |
| 清单行数 | 7,775 |
| `agent/VENDOR.lock.json` | 源 npm `package-lock.json` 快照（含闭包版本/integrity） |
| `runtime/` | 2,608 文件 / 29,404,395 B（28.04 MiB）/ 36,048 KB（`du -sk`） |
| `extensions/web-search/` | 5,121 文件 / 65.55 MiB / 78,672 KB（`du -sk`） |
| `extensions/image-gen/` | 41 文件（含 `node_modules/@amaster.ai/pi-shared` 6 文件）/ 312 KB（`du -sk`） |
| `extensions/context-guard/` | 1 文件（`index.ts`） |
| `extensions/command-guard/` | 3 文件（`index.js` / `package.json` / `README.md`） |

关键文件 SHA-256：

| 文件 | SHA-256 |
|---|---|
| `runtime/package.json` | `8e8e5cf99a033e9aae1db15e8455f819e1921b7c8351b1044acdab9525c14fd7` |
| `runtime/dist/bundle/cli.js` | `e79626f2dd6f94aa45d30f3fa63cd84319a6eefcd150b353cfaf274366926774` |
| `extensions/web-search/package.json` | `47f5b0665cd62bac10d0ae95820dbd82c72e5c461fb897cf0353d67a4b1ef3f2` |
| `extensions/web-search/LICENSE` | `db4e2d348c70e866957bb3cebc050957bef3ef0f1a3eaa115f563eb5cddf873b` |
| `LICENSE` | `4f6a1985796db5225e3b1e59972bd47e07a27a0748427cb3d3c8fbf39f9311f0` |
| `THIRD-PARTY-NOTICES.md` | `a571e3762f1f9a2a3ea93a426329f5a26ebbdd1de395458f9e76c8f93ad1432f` |

`MANIFEST.sha256` 覆盖 `runtime/` 与 `extensions/` 下全部普通文件，路径相对 `agent/`；
不覆盖 `README.md`、`VENDOR.md`、`LICENSE`、`THIRD-PARTY-NOTICES.md` 与清单自身。

## 4. 同步命令

```bash
# 运行时
python3 tools/sync_agent_runtime.py runtime \
  --source /opt/homebrew/lib/node_modules/@earendil-works/pi-coding-agent \
  --dest agent/runtime

# 扩展（含依赖闭包）
python3 tools/sync_agent_runtime.py extension \
  --source ~/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search \
  --dest agent/extensions/web-search \
  --with-deps

# 只重生成清单（不重新 vendor；阶段 5 扩展迁移后使用）
python3 tools/sync_agent_runtime.py manifest
```

`runtime` / `extension` 会重新生成 `agent/MANIFEST.sha256`；`extension` 还会重新生成
`agent/THIRD-PARTY-NOTICES.md`；`manifest` 只扫描 `runtime/` 与 `extensions/` 两棵树并重写清单。
重复执行是幂等的。

## 5. 升级流程

1. 安装或指定新版本源包；确认 `package.json` 的 `name`/`version`。
2. 如版本变化，修改 `tools/sync_agent_runtime.py` 中的 `PI_VERSION` / `WEB_SEARCH_VERSION` /
   `PI_RUNTIME_EXTERNAL_VERSIONS`（或使用 `--expect-version`）。
3. 运行上面的 `runtime` / `extension` / `manifest` 命令。
4. 跑依赖导入检查与 vendored RPC 门禁（见阶段 1 实施方案 §7 步骤 5–6）。
5. 重新计算 `MANIFEST.sha256` 与关键文件 SHA-256，更新本文件 §3。
6. 跑阶段 3 的测试与阶段 4/5 的预检/试点；**不要**在未验证时切换生产配置。

## 6. 回滚

- 配置未指向 `agent/` 时，删除本目录即可回到系统 pi；生产行为不变。
- 已提交后使用 `git revert <vendor commit>`。
- 升级失败时用旧 `--source` 重跑 sync，`MANIFEST` 会回到旧 SHA。

## 7. 说明

- `bin/pi` 入口与 `pi_factory` 接入见阶段 2；生产已于阶段 5（2026-11-04）切换到本目录。
- `image-gen` / `context-guard` 已在阶段 5 迁入 `agent/extensions/`；`pi-extensions/` 不再保留。
- `MANIFEST.sha256` 与 `config/environment.json` 的 `pi.manifest_sha256` 必须同步；
  清单变化后先重生成、再更新配置锚。
- `peerDependencies`（`@earendil-works/pi-ai`、`@earendil-works/pi-coding-agent`、
  `@earendil-works/pi-tui`、`typebox`）由 pi 宿主提供，不重复 vendor。
- `chord` 声明的 `esbuild` 未 vendor；当前链路未触发，列入观察项。
