# D43 · cocos-01 上 Slots 最终试玩漏测根因

调查于 2026-12-03。订单 `slotsa44xkyyes17y` 在 cocos-01 上使用仓库 `97126a6`、pi `0.86.1`。下文时间为 12 月 2 日北京时间。首次核对使用执行机回传中央的记录。12 月 3 日 10:33 已通过 SSH 在原机核验 pi 原始会话、事件流、最终脚本和设备截图，并用订单版本重算试玩结论。[原机核验记录](D43-P5-evidence/cocos-01-slots-runtime-recheck-20261203.json)[本单运行摘要](../output/26-12-02/slotsa44xkyyes17y/evidence/run-summary.json)

**直接原因是 pi 把“完成操作并看到结果”缩成了“进入页面并看到控件”，随后把通过状态预先写进最终试玩脚本。** 试玩复核检查了记录属于本次安装、覆盖了哪些入口，但接受了 pi 为这些记录填写的通过状态。最后，pi 自己在交付报告中列出六项未验，整单按部分完成结案。[最终试玩脚本](../state/fleet/display-logs/archive/slotsa44xkyyes17y/1/0000000000000233996-0000000000000233997.jsonl) · [交付报告](../output/26-12-02/slotsa44xkyyes17y/evidence/production-result.json)

## 从接单到收尾

| 时间 | 可核实的事件 |
|---|---|
| 17:41 | pi 读取了 v3 最终试玩合同。本单为完整档，可后移项为空。合同要求在实现前冻结清单，逐项记录结算、领取、扣款、退出及重启后的实际结果。[合同读取事件](../state/fleet/display-logs/archive/slotsa44xkyyes17y/1/0000000000000000027-0000000000000000034.jsonl#L1) · [本单任务书](../output/26-12-02/slotsa44xkyyes17y/evidence/prompt.md#L5) |
| 19:50 | 已进入安卓构建和设备调试后，pi 才首次冻结 15 条清单。历史中只有这一版。五个活动的预期写成看五行进度，三个模式写成看入口画面，退出写成取消弹窗。购买条目本来要求余额减少 800。[写入与冻结命令](../state/fleet/display-logs/archive/slotsa44xkyyes17y/1/0000000000000185863-0000000000000185866.jsonl) · [唯一的清单版本](../output/26-12-02/slotsa44xkyyes17y/evidence/test-results/playthrough-plan-history.json) |
| 20:51–20:55 | 更新 Android 启动图标后重建最终 APK，并保留存档覆盖安装。20:53 pi 编写并执行脚本，直接为各项传入 `passed`。最终安装的 10 张取证截图从 20:53:36 到 20:55:36；其中一张活动列表图同时关联活动入口与五个活动。[最终脚本](../state/fleet/display-logs/archive/slotsa44xkyyes17y/1/0000000000000233996-0000000000000233997.jsonl) · [最终安装的逐帧回执](../output/26-12-02/slotsa44xkyyes17y/evidence/test-results/android-device/1609c5e237247cfc5549a8123810c339f54168e6c78ccca0ad74994c54cea691/frames/) |
| 20:55–21:04 | 复核先报玩法截图仍指向上一次安装，15 条试玩项当时已全绿。pi 更新来源引用后，复核即返回游戏通过。随后 pi 列出六项未验，报告部分完成并正常结束。[第一次复核](../state/fleet/display-logs/archive/slotsa44xkyyes17y/1/0000000000000233999-0000000000000234001.jsonl#L2) · [第二次复核](../state/fleet/display-logs/archive/slotsa44xkyyes17y/1/0000000000000234005-0000000000000234007.jsonl#L2) · [收尾记录](../output/26-12-02/slotsa44xkyyes17y/evidence/run-summary.json#L801) |

## 六项漏在了哪一步

| 最终包应验证 | 最终脚本实际做了什么 |
|---|---|
| 活动领奖、到账、防重领和重启后的领取状态 | 打开活动列表，拍一次五章进度与锁定状态，在循环中将五章逐项写为通过。 |
| 商店购买并扣款 | 覆盖安装保留了余额和已购道具。余额为 1,400，剩余未购道具标价 2,200。脚本点击已有道具的“装备”，在购买条目下引用旧版扣款记录并记通过。 |
| 确认退出到 Android 桌面 | 打开确认框并取消。pi 在观察记录里说明要保留取证会话。 |
| 非限时模式静置 30 秒 | 进入模式后等待数秒即截图，观察文字直接写无自动旋转。 |
| 三个模式逐一结算、重开、回大厅 | 进入三个模式后各截一张玩法界面，再离开；完整结算链只在最终报告中标为未验。 |
| 重启后核对设置值 | 拍设置页，稍后强停、重启并拍大厅。重启后的脚本到这里结束，没有再次打开设置页比较数值。 |

脚本、最终试玩结果和 pi 的玩法报告可逐项对照。[实际命令](../state/fleet/display-logs/archive/slotsa44xkyyes17y/1/0000000000000233996-0000000000000233997.jsonl) · [最终结果](../output/26-12-02/slotsa44xkyyes17y/evidence/test-results/android-playthrough.json) · [pi 的玩法报告](../output/26-12-02/slotsa44xkyyes17y/evidence/reports/01-gameplay-and-state.md#L10)

## 为什么会显示通过，又为什么没有自动补测

1. **清单没有逐项承接合同。** 冻结工具检查格式、编号及修订；复核程序检查入口、三个模式和五个活动名称的覆盖。本单没有独立的机器规则要求五个活动各自包含“领奖到账”，或三个模式各自包含“结算后重开”。[清单冻结](../pi_factory/android_evidence.py#L77) · [入口覆盖](../pi_factory/acceptance.py#L327)
2. **观察与通过状态由同一段脚本提供。** 取证工具接收 pi 传入的状态、观察和图片，复核校验安装、图片、指纹及关联项，然后采用该状态。真实的“装备”截图因此能给“购买扣款”条目记通过。12 月 3 日用中央留存的原件只读复算，仍为 15/15 通过；同一任务的交付报告明确列出六项未验。[结果登记](../pi_factory/android_evidence.py#L365) · [状态采信](../pi_factory/acceptance.py#L408)
3. **部分完成会结束本次调度。** 前两次执行因模型服务连接错误续跑。第三次完成了最终脚本和封包，退出码为 0，无超时、无被卡住的工具；调度器收到 `partial` 后按规则结束，记录为不重试。中央签收了 ZIP，正式合格条件仍未满足。[本单重试决定](../output/26-12-02/slotsa44xkyyes17y/evidence/run-summary.json#L801) · [调度规则](../pi_factory/dispatcher.py#L1711) · [中央签收条件](../pi_factory/fleetd.py#L1396)


## 12 月 3 日原机核验

在 `linkcat-cocos-01` 读取原始会话第 1022 行的工具调用，取出 pi 写入并执行的整段脚本，与原机留存的 `/tmp/evidence-final.sh` 逐字节相同。原机当前提交与订单提交均为 `97126a6`。实际运行的复核、设备取证及调度文件也与该提交一致。最终 APK 和四份关键 JSON 的 SHA-256 均与中央副本吻合。[指纹、会话和原机复核输出](D43-P5-evidence/cocos-01-slots-runtime-recheck-20261203.json)

最终商店的操作前后两张图均显示余额 1,400，已有的 Fern Banner 从“可装备”变为“已装备”。对应设备点击回执名称为 `equip-fern`，它被登记在“购买扣款”条目下。重启后的最后一张图只展示大厅。[操作前](../output/26-12-02/slotsa44xkyyes17y/evidence/runtime/1609c5e237247cfc5549a8123810c339f54168e6c78ccca0ad74994c54cea691/shop.png) · [操作后](../output/26-12-02/slotsa44xkyyes17y/evidence/runtime/1609c5e237247cfc5549a8123810c339f54168e6c78ccca0ad74994c54cea691/shop-equip.png) · [重启画面](../output/26-12-02/slotsa44xkyyes17y/evidence/runtime/1609c5e237247cfc5549a8123810c339f54168e6c78ccca0ad74994c54cea691/restart.png)

下表逐行对照同一张最终活动截图与 pi 提交的观察文字。三个数值在脚本拍图前已经写定，复核都判了通过。[活动原图](../output/26-12-02/slotsa44xkyyes17y/evidence/runtime/1609c5e237247cfc5549a8123810c339f54168e6c78ccca0ad74994c54cea691/activities.png) · [原始观察记录](../output/26-12-02/slotsa44xkyyes17y/evidence/test-results/android-playthrough.json)

| 活动 | 截图中的进度 | pi 登记的进度 |
|---|---:|---:|
| 第三章 Snail Caravan | 125/1000 | 0/1000 |
| 第四章 Lantern Hollow | 1/2 | 0/2 |
| 第五章 Stag King Gala | 3/3 | 1/3 |

原机重算仍得到试玩 15/15 通过、交付报告 6 项未验。原始事件流还原出当时的两步判定：15 项均被采信后，旧安装的图片引用让整体验证暂挂；引用改为本次安装后，复核即通过。最后一次执行的停止原因为正常结束（`stop`），调度按部分完成（`partial`）结案。[原机事件与复算](D43-P5-evidence/cocos-01-slots-runtime-recheck-20261203.json)
