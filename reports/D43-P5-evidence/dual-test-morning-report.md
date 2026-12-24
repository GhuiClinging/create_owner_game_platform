# 自动化生产晨报 · 002db5f5-d699-44ef-8609-de008db9183e

- 状态：completed（completed）
- 生成时间：2026-11-30T11:36:04Z
- 实际起止：2026-11-30T11:35:27Z → 2026-11-30T11:35:43Z
- 请求/产出：2 / 2（partial 2，失败 0，orphaned 0，取消 0）
- 已准备 2，中央已收 ZIP 2，正式合格 0，待收件 0
- 政策：取消日限；不设每游戏软上限；不设截止/预算硬门禁（只记录实际消耗）

## 1. 订单完成表

| 订单 | 选择器 | 引擎 | 请求 | 成功 | partial | 失败 | orphaned | 取消 | 可准备 | 设计耗尽未派 | 停止未派 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| o-002db5f5-d699-44ef-8609-de008db9183e-1 | game=teen-patti | unity | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| o-002db5f5-d699-44ef-8609-de008db9183e-2 | game=slots | cocos | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |

## 2. 任务表

| 任务 | 游戏 | 方向 | 引擎 | lane | worker | 执行 | 收件 | 耗时(s) | 成本 USD | ZIP | 人工项 |
|---|---|---|---|---|---|---|---|---:|---:|---|---|
| teenpattif4gzuovyssqj | teen-patti | LANDSCAPE | unity | unity | p5-unity | partial | zip_verified | 15.0 | 未知 | teenpattif4gzuovyssqj-unity.zip (ab64ad9af8b8bdfc0488b0cb2f3b750a1d57a0ad8988e15aef571f085a12c101) | - |
| slotsiqg4axf9c9eo | slots | PORTRAIT | cocos | cocos-specialist | p5-cocos | partial | zip_verified | 13.0 | 未知 | slotsiqg4axf9c9eo.zip (e6642e490bec658d2e3a2ad76d4a4d88f258c8e46017ea9a3f4f87c58f493198) | - |

## 3. 实际消耗

- 总 USD：已知金额 未知 + 未知 2 单（模型 未知，生图 未知）
- 每包平均：未知
- unity：已收 ZIP 1，已知金额 未知 + 未知 1 单
- cocos：已收 ZIP 1，已知金额 未知 + 未知 1 单
- teen-patti：已收 ZIP 1，已知金额 未知 + 未知 1 单
- slots：已收 ZIP 1，已知金额 未知 + 未知 1 单

## 4. 引擎路由统计

- Cocos 专精机接单：1
- 当前机器 Cocos 溢出：0
- Unity：1
- 未记录 lane：0

## 5. 失败 / 孤儿

| 任务 | 状态 | 错误码 | 摘要 | worker | 本地任务目录 | 建议 |
|---|---|---|---|---|---|---|
| - | - | - | 无 | - | - | - |

## 6. 设计 / 参考图 / 名称 / 包名

- 设计使用：{'teen-patti/LANDSCAPE': {'count': 1, 'orientations': {'LANDSCAPE': 1}}, 'slots/PORTRAIT': {'count': 1, 'orientations': {'PORTRAIT': 1}}}
- 参考图：2 张
- 包名：2 个
- 设计容量剩余（上界）：slots/LANDSCAPE=146, slots/PORTRAIT=133, teen-patti/LANDSCAPE=144, teen-patti/PORTRAIT=131

## 7. 机队利用率

- 窗口：16.0s；忙碌：28.0s（1.75）
- 平均排队：0.5s；吞吐：450.0 包/小时

| Worker | 在线 | 引擎 | 默认 | 磁盘剩余 |
|---|---|---|---|---:|
| p5-cocos | True | cocos | cocos | 359.7G |
| p5-unity | True | unity | unity | 190.9G |

## 8. 磁盘与清理提醒

- 系统**不自动清理** worker/coordinator 产物；请按磁盘余量手动处理。
- p5-cocos：386237259776 bytes；正常
- p5-unity：204944465920 bytes；正常

## 9. 次日动作

- `python3 -m pi_factory.fleet report 002db5f5-d699-44ef-8609-de008db9183e` 查看/归档晨报
- `python3 -m pi_factory.fleet pull <task_id>` 取回 ZIP + curated evidence
- 按需复跑 pipeline `verify-bundle`（coordinator 只做 ZIP 结构轻检，不重跑 rebuild）
- 人工试听（若任务含 `audio-audition`）并验收商店图/icon
- 确认磁盘余量，手动清理不需要的 worker 任务目录（系统不自动清理）
- LinkCat 上传保持人工（publish.enabled=false）
