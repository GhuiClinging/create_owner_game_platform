# D26 · Phase 4 Step 0 前置门记录

> 日期：2026-10-26（UTC 12:42–12:45 / 本地 20:42–20:45）
> 依据：[`docs/D26-Unity引擎接入Phase4实施方案.md`](../../docs/D26-Unity引擎接入Phase4实施方案.md) §6
> 结论：**PASS**（未启动生产；未改生产代码）

## 1. 工作区与基线

| 项 | 值 |
|---|---|
| 分支 | `phase4` |
| HEAD | `492c2f219c6592ae286c88a96800746ee33662ec` |
| 工作区 | `current.md` 已修改；Phase 4 方案文档未跟踪；无生产代码改动 |
| 磁盘 | `df -h` 可用 186 GiB；TUI 显示 199G（十进制） |

基线 SHA-256（`baseline-hashes.txt`）：

```text
153a015bcb5092ca14eb78b8480bf8c1d98b56a1fce662bc32cbc7d99a1685ae  pipeline/cocos_android_pipeline.py
5d3db5fb68bd9f2a92e213a3080de3d1bc1d4ad4c7089fc90fcb2a91e39b7e6c  templates/交付ZIP生产Prompt-v3.md
d1dace0daaf4831a7c8a38cd5ced308540c5c27fd9e2411b9185ec37f1fc78c9  pipeline/unity_android_pipeline.py
e11f6c2a02b96877ef0acf4fb95f7285a7f6f9af361088b096e330aaea5f95d6  templates/交付ZIP生产Prompt-v3-unity.md
f936702c6435d98d820d4832e9d5951112a69738efd228b5c390aa599e3ccea2  config/environment.json
```

- Cocos 模板 SHA 与 `tests/test_prompt.py` 的字节锁一致。
- Unity pipeline SHA 与 `config/environment.json` 一致。

## 2. 进程与锁

| 检查 | 结果 | 证据 |
|---|---|---|
| dispatcher/console 进程 | 无 | `process-check.txt` |
| 锁文件 | 残留 holder：`teenpattim1m6lh2yxxtr`，pid 66568 | `process-check.txt` |
| holder 进程 | **不存在**（`ps` 无输出） | `process-check.txt` |
| `lsof state/factory.lock` | 无持有者 | `process-check.txt` |
| 清理 | 已删除锁文件 | `lock-cleanup.txt` |
| 清理后 probe | `present=False`、`busy=False` | `lock-cleanup.txt` |

锁清理前已确认：无 dispatcher/console 进程、holder pid 不存在、无 `lsof` 持有者。
未在 holder 存活时删除锁。

## 3. 登录 shell 与预检

| 检查 | 结果 | 证据 |
|---|---|---|
| 登录 shell `OPENROUTER_API_KEY` | **SET**（只判存在性，未读取/打印值） | `key-check.txt` |
| Unity preflight | **46/46 通过**；`failed=[]`、`warnings=[]` | `preflight-unity.json` |
| Cocos preflight | **42/42 通过**；`failed=[]`、`warnings=[]` | `preflight-cocos.json` |

非登录 shell 的 Unity preflight 仍只缺 `openrouter_api_key`（环境变量问题）；
生产控制台应从登录终端启动。

## 4. Unity dry-run 与模板

| 检查 | 结果 | 证据 |
|---|---|---|
| `run --engine unity --game gomoku --dry-run` | `ok=true`；`engine=unity`；`unity_version=2022.3.62f2`；`zip_name=...-unity.zip` | `dry-run.json` |
| dry-run 任务目录 | **不存在**（零写入） | `dry-run.json` 中的 `task_dir` |
| `prompt show --engine unity` | `complete=true`；17 个占位符 / 92 处；`missing=[]`、`unknown=[]` | `prompt-show.json` |

dry-run 的 `package_name` 为占位值 `com.example.dryrun`，未分配 identity；这是预期行为。

## 5. AVD 与 adb

| 检查 | 结果 | 证据 |
|---|---|---|
| AVD 文件 | `Pixel_10.ini` + `Pixel_10.avd` 存在 | 本文件 + `avd-smoke.txt` |
| `emulator -list-avds` | `Pixel_10` | `avd-smoke.txt` |
| 启动 | headless 启动成功；6 次轮询（约 12s）完成 boot | `avd-smoke.txt` |
| 设备 | `emulator-5554`；Android 17 / SDK 37 / `arm64-v8a` / `sdk_gphone16k_arm64` | `avd-smoke.txt` |
| Phase 3 APK 安装 | `com.linkcat.phase3step5` 安装 **Success**；包存在 | `avd-smoke.txt` |
| Phase 3 APK 启动 | `monkey` 未找到 launcher activity（空工程 APK 的预期限制） | `avd-smoke.txt` |
| Cocos APK 安装+启动 | `net.pteenpattitodl.bvfwyttg` 44,540,773 B / SHA `683cc5…`；安装 Success；`monkey` 注入 1 个事件；PID 2328 | `avd-smoke-cocos.txt` |
| 清理 | `adb emu kill` 成功；`adb devices` 为空；无 emulator 进程 | `avd-cleanup.txt` |

结论：AVD 启动、adb 连接、安装、以及**真实游戏 APK 的启动路径**已验证。
Phase 3 空工程 APK 没有 launcher activity，不代表真实游戏 APK 不能启动；Phase 4 Step 2.6
必须用本次 `acceptance.apk` 再验证启动/运行。

## 6. 控制台 TUI

| 检查 | 结果 | 证据 |
|---|---|---|
| `./console.command` | TUI 正常启动 | `console-smoke.txt` |
| 状态栏 | `pi 0.86.1 · Cocos 3.8.8 · Unity 2022.3.62f2 · 磁盘空闲 199G · KEY 已设置 · 锁: 空闲` | `console-smoke.txt` |
| 当前任务 | 无（空闲） | `console-smoke.txt` |
| 任务表 | 引擎列正常；两个历史 Cocos 任务 success | `console-smoke.txt` |
| 生产任务 | **未启动** | — |

## 7. Step 0 结论

**PASS。** 可以进入 Phase 4 生产启动，但必须先得到用户确认；Step 0 本身未启动生产。

建议启动参数（与方案 §4.2 一致）：

| 参数 | 值 |
|---|---|
| 引擎 | Unity `2022.3.62f2` |
| 游戏 | `gomoku`（手动选择） |
| 最大尝试 | 3 |
| 监督总预算 | 720 分钟 |
| wall 超时 | 8 小时 |
| 启动方式 | 登录终端 `./console.command` → 新建任务 |

已知非阻塞项：

1. Phase 3 空工程 APK 无 launcher activity；真实游戏启动在 Step 2.6 验证。
2. 非登录 shell 缺 `OPENROUTER_API_KEY`；生产必须从登录终端启动。
3. 锁文件已清理；启动前若再次出现残留锁，按同样流程确认 holder 不存在后处理。

## 8. 证据索引

| 文件 | 内容 |
|---|---|
| `process-check.txt` | 进程/锁/holder 检查 |
| `lock-cleanup.txt` | 锁清理与 probe 结果 |
| `key-check.txt` | 登录 shell API key 存在性 |
| `preflight-unity.json` | Unity 46 项预检 |
| `preflight-cocos.json` | Cocos 42 项预检 |
| `baseline-hashes.txt` | 五个基线文件 SHA-256 |
| `dry-run.json` | Unity gomoku dry-run |
| `prompt-show.json` | Unity 模板 17/92 |
| `avd-smoke.txt` | AVD 启动 + Phase 3 APK 安装 |
| `avd-smoke-cocos.txt` | AVD + Cocos APK 安装/启动 |
| `avd-cleanup.txt` | AVD 停止/无残留 |
| `console-smoke.txt` | TUI 启动状态 |
