# D36：重复 partial 修复方案

## 背景

2026-11-09 两次真实生产任务（Cocos `teenpattie2zf5zus27ww`、Unity `teenpattih3ronjj6e1e9`）都以
`DISPATCHER_NOT_SUCCESS` / `status=partial` 结束。两者都不是构建或运行失败：pi 进程 `exit=0`、
`agent_settled`、`last_stop_reason=stop`，是 agent 按模板自评 `partial`，dispatcher 按设计把
`partial` 映射为退出码 1（待人工验收），且 `partial` 不重试。

重复出现的具体原因：

1. **音频人工试听不可执行**：Pixel_10 AVD 是 headless / `-no-audio`，agent 也无法真的“听”；
   两份模板 §7.3 要求试听音频，导致每单必然 partial。
2. **海报截图区 22%–38% 无法自动检查**：只是设计块文案，`pi_factory/posters.py` 不校验面积；
   生图模型稳定产出 48%–58%，agent 只能自曝偏差。
3. **最终构建后未重跑受影响验收**：Unity 最终 APK 的 Trial/Endless 未重跑、Cocos 外层 ZIP 组装后
   未重做两层解压复验；模板要求“修改后重跑”，但 agent 为收尾省时跳过。
4. **合同指纹漂移**：Unity 运行中仓库提交 `35162ed` 改了 `docs/contracts/证据格式.md`
   （`24366c3a…` → `7f506f0a…`），agent 记录的是启动时 SHA；Cocos 跑在旧 dispatcher 上，
   `production-evidence-manifest.json` 缺失未被拦截。
5. **证据完整性**：Cocos 四份报告是 155–285 B 占位、`SHA256SUMS` 只覆盖 2 个文件。

## 冻结口径（用户确认）

- 音频：拆成人工项。程序化音频检查必须通过；人工试听列入 `humanAcceptanceItems`，不再阻塞
  `success`，但控制台与交付说明显著提示。
- 海报面积：22%–38% 降为视觉建议，不作为 `partial` 判定依据；其余海报硬项保持。
- 合同漂移：任务启动时快照合同/模板/设计池/注册表，prompt 与 evidence manifest 按快照校验；
  运行中仓库变化只记录，不影响本轮状态。
- 证据完整性门禁：维持现状，只保留现有 manifest 合同路径/SHA 校验，不新增报告/SHA256SUMS
  完整性硬门禁。

## 实施结果

五块改动已落地：`run-inputs` 启动快照、音频人工项、海报截图区建议、证据门禁一致性、控制台待人工项展示。
实现细节、测试与合并前审查见 [`reports/D36-重复partial修复.md`](../reports/D36-重复partial修复.md)；
字段级定义以 [`docs/contracts/证据格式.md`](contracts/证据格式.md) 为准。本文件只保留设计口径：

- `run-inputs` 在启动前快照合同/模板/设计池/注册表/pipeline/环境并写 manifest；resume 与任务结束校验
  manifest、快照文件 SHA 与 `engine.contracts`，不读仓库实时文件。
- 音频：程序化 `audioVerification` 五项必须全 true；人工试听只作为 `humanAcceptanceItems`
  （白名单仅 `audio-audition`），不阻塞 `success`。
- 海报截图区 22%–38% 仅为视觉建议，不作为 `partial`/失败判定；其余海报硬项不变。
- `engine.json` 存在但 `contracts` 非法/为空 → `evidence_failed`；缺失 `contracts` 的旧任务跳过。
- 控制台对 `success` + 人工项显示 `success ⏳` 与待人工验收文案，不回写状态。

## 兼容与回滚

- `engine.json` schemaVersion 仍 1，`runInputs` 可选；旧任务读取/resume 不受影响。
- `production-result.json` 新字段可选，旧证据解析不变；旧任务状态不回写。
- `prompt_prefix` 默认 `None`，CLI `prompt render` 不受影响。
- 回滚 revert 本提交；旧任务无 `run-inputs/` 不受影响，新任务证据保留 `run-inputs/`（可人工删除）。

## 验收

- 单元测试：`tests/test_run_inputs.py`；`tests/test_dispatcher.py` 的快照/resume/human items/门禁
  用例；`tests/test_prompt.py` 的 prefix；`tests/test_console_probe.py` 的人工项。
- 全量 `pytest tests pipeline -q`；覆盖矩阵 `docs/contracts/coverage-v3-v4.tsv` 重生成；Cocos 模板字节锁
  `a3a57e50…`。
- 真实任务不必立即重跑；下一单按新模板验证 `success + audio-audition` 路径。
