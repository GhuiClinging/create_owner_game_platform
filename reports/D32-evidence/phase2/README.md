# D32 阶段 2 证据

> 日期：2026-11-04｜状态：**代码接入已完成，生产配置未切换**
> 方案：[`docs/D32-阶段2-代码接入实施方案.md`](../../../docs/D32-阶段2-代码接入实施方案.md)
> 报告：[`reports/D32-仓库内agent运行时.md`](../../D32-仓库内agent运行时.md)

## 结果摘要

| 项 | 结果 | 证据 |
|---|---|---|
| `bin/pi --version` | `0.86.1`，exit 0 | `bin-pi-version.txt` |
| `bin/pi` 软链调用 | `0.86.1`，exit 0 | `bin-pi-symlink.txt` |
| `bin/pi` git mode | `100755` | `git-status.txt` |
| 清单校验 | 7,728 文件，0 错误；清单 SHA `e5cb37dc…` | `manifest-verify.json` |
| 预检 Cocos | 59 项全绿（新增 3 项全绿） | `preflight-cocos.json` |
| 预检 Unity | 69 项全绿（新增 3 项全绿） | `preflight-unity.json` |
| RPC 冒烟 | `ok=true`；5 个扩展命令齐全；无 `extension_error` | `rpc-smoke/rpc-summary.json` |
| run-summary 指纹 | `source=explicit`、`version=0.86.1`、`manifest_sha256=null` | `run-summary-agent-runtime.json` |
| 当前解析（未切换） | `source=path`、`bin=/opt/homebrew/bin/pi`、`manifest_sha256=null` | `fingerprint-path.json` |
| 目标配置解析（未写生产） | 临时配置 `pi.runtime=bin/pi`：`source=repo`、清单 SHA 正确；预检 59 项全绿 | `fingerprint-repo-config.json`、`preflight-pilot-config.json` |
| 全量测试 | 阶段 2 基线 840 tests，OK（60 skipped），exit 0 | `unit-tests.txt` |

> 注：`preflight-cocos.json` / `preflight-unity.json` 生成于 `1fce349` 门控修复前；HEAD 在系统 pi
> 配置下 `agent_runtime.manifest` 为 `skipped` 并进入 `warnings`，复跑不会得到 `warnings: []`。
> 见报告 §12.5。

## 复现命令

```bash
cd /Users/openclaw/workspace/linkcat-agent

# 1. 入口
bin/pi --version
ln -sfn "$PWD/bin/pi" "$TMPDIR/d32-pi-link" && "$TMPDIR/d32-pi-link" --version

# 2. 清单
python3 -m pi_factory.agent_runtime verify

# 3. 预检（需要登录 shell 的 ANDROID_HOME / JAVA_HOME；输出目录用临时目录避免沙箱写限制）
python3 -m pi_factory.preflight --engine cocos \
  --output-dir "$TMPDIR/d32-preflight-output" --state-dir "$TMPDIR/d32-preflight-state"
python3 -m pi_factory.preflight --engine unity --unity-version 2022.3.62f2 \
  --output-dir "$TMPDIR/d32-preflight-output" --state-dir "$TMPDIR/d32-preflight-state"

# 4. RPC 冒烟
python3 -m pi_factory.agent_runtime smoke --pi-bin bin/pi \
  -e agent/extensions/web-search/index.ts \
  -e pi-extensions/pi-image-gen/dist/index.js \
  -e pi-extensions/context-guard/index.ts

# 5. 全量测试
python3 -m unittest discover -s tests -q
```

## 说明

- `bin/pi --version` 的 stderr 有 macOS 沙箱/钥匙串导致的
  `ERROR: failed to copy trust settings of system certificate-25291` 噪声；不影响版本输出与
  RPC 冒烟，`rpc-summary.json` 的 `stderr_extension_hits` 为空。
- 预检使用 `OPENROUTER_API_KEY=preflight-dummy` 仅用于“是否存在”检查，不调用模型；
  证据 JSON 不包含密钥值。
- 阶段 2 **未写生产配置**：`config/environment.json` 没有 `pi.runtime`，因此
  `fingerprint-path.json` 显示 `source=path`，真实生产仍走系统 pi。
- `git diff --stat agent/` 为空，说明 vendor 内容未被改动。
