# D43 P5 真实双单与 Unity 补单验收

2026 年 11 月 30 日至 12 月 1 日，两批均已结束。中央实际收到 **1 份交付 ZIP，正式合格 0 份**。三项任务都有已签收的成本记录，合计 **2.84003702328 美元**。D43 要求同一真实双单批次收到两份合格 ZIP，本次未达标。[原批次晨报](2026-12-01-自动化生产.md) · [补单晨报](2026-12-01-自动化生产-26a85e18-ac0a-42cb-b9c3-3d66fc8dcd23.md) · [收据及文件核对记录](D43-P5-evidence/production.json)

## 执行与收件

表内时间均为北京时间，凌晨时间为 12 月 1 日。三单均按冻结的完整交付范围执行。两份晨报和逐单核对记录随仓库归档，文中 `output/` 文件链接指向中央机本地原件。

| 批次与任务 | 执行机与时段 | 中央实际收件 | 正式合格 | 实际费用（美元） |
|---|---|---|---:|---:|
| 原批次 · Teen Patti 横屏 Unity · `teenpattialkf12oi40ek` | 中央机，19:57:36 至 20:33:38 | 38 份证据，0 ZIP | 0 | 0.5880397264 |
| 原批次 · Slots 竖屏 Cocos · `slotsmugwl2enr18u` | cocos-01，19:57:45 至次日 01:33:38 | 01:34:03 签收 ZIP，含包共 250 个文件 | 0 | 1.9490302448 |
| 补单 · Teen Patti 横屏 Unity · `teenpattitcjfyyj9h9ub` | 中央机，01:34:17 至 04:30:51 | 21 份证据，含 Android 安装包，0 交付 ZIP | 0 | 0.30296705208 |

原批次 `b416c91c-5d0f-4789-8955-f1555f6ef3ca` 耗费 2.5370699712 美元。两台机器并发执行了 35 分 53 秒。原批收尾后单独提交批次 `26a85e18-ac0a-42cb-b9c3-3d66fc8dcd23`，只含一份 Unity 订单，验收范围摘要与原 Unity 单一致。逐单核对了中央签收文件的字节数和 SHA-256，两批待收件和未知费用单数均为 0。[逐单核对记录](D43-P5-evidence/production.json)

### cocos-01 的 Slots

中央通过正式取件接口取回了 **46,978,569 字节**的 `slotsmugwl2enr18u.zip`。执行机原件、中央收据、中央磁盘和取回副本的 SHA-256 都是 `187a3d3364043330dda3f99f032619bce4556c4c50ea1c1cd2766e8c7a95b3bc`。外层八项齐全，内包摘要与签收报告一致。执行机报告记录了两层解压和独立重建通过。[中央实收 ZIP](../output/26-11-30/slotsmugwl2enr18u/slotsmugwl2enr18u.zip) · [解包重建报告](../output/26-11-30/slotsmugwl2enr18u/evidence/reports/04-delivery-structure-and-verification.md)

执行机在回传前检查 `evidence/runtime/` 中的 Android 运行截图，报出三个文件。中央归档后逐张解码，同样是 121 张中 118 张可读。`final3-spin-7.png` 有 1,238,866 字节，数据截断。`final3-spin-8.png` 和 `final3-spin-9.png` 都是 0 字节。文件与签收哈希相符，这三张图在执行机验收时已经损坏。下文记录了复核时找出的截图命令和同时段的设备报错。执行记为“失败”，中央收件记为“ZIP 已校验”。[执行机报错](2026-12-01-自动化生产.md#5-失败--孤儿) · [文件核对记录](D43-P5-evidence/production.json) · [执行机正式截图检查](../pi_factory/dispatcher.py#L2030)

这三张是 ZIP 外的运行证据。ZIP 内五张商店成品图均可解码为 1024×500，商店图与玩法清单也都引用了其他源图。制作方自报部分完成。第 3 张商店图的装饰阴影比例为 0.2194，超过上限 0.20。两项活动缺最终领取验证，两个模式沿用上一版截图。P4 冷启动修复作用于 Creator 编辑器的布局预览。这次失败发生在正式 Android 取证环节，现有记录不能据此判定预览白屏复发。[制作方验收明细](../output/26-11-30/slotsmugwl2enr18u/evidence/production-result.json) · [P4 冷启动验证](D43-P4-Creator场景导入根因.md#日常预览修复与双机验收)

### 中央机的 Teen Patti

原单因本机 Unity 离线许可证过期，创建工程时失败。重新登录后，20:47 使用正式编辑器成功创建临时空工程。补单中，Unity 成功创建实际工程，28 项编辑器测试全部通过，中央签收了 42,189,237 字节的 Android 安装包和 4 张启动截图。通过中央取件接口取回的安装包与归档哈希一致。[原单构建日志](../output/26-11-30/teenpattialkf12oi40ek/evidence/build-logs/unity-create.log) · [补单测试结果](../output/26-12-01/teenpattitcjfyyj9h9ub/evidence/test-results/unity-editmode.xml) · [补单安装包](../output/26-12-01/teenpattitcjfyyj9h9ub/evidence/acceptance.apk)

补单共尝试 5 次。模型调用记录里，5 段最终失败的自动重试都返回 `Connection error.`。调度器用完尝试次数后结束，最终交付 ZIP 缺失。模型日志只记录连接失败。12 月 1 日现场负责人另行确认当晚公司 Wi-Fi 中断，此项按现场网络故障结案。[补单运行摘要](../output/26-12-01/teenpattitcjfyyj9h9ub/evidence/run-summary.json) · [补单晨报](2026-12-01-自动化生产-26a85e18-ac0a-42cb-b9c3-3d66fc8dcd23.md)

## 部署与两端可见性

两台正式工作区在启动原批次时均为 `0ef5142`。cocos-01 原有的未跟踪预览文件已另存，更新后逐字节核对一致。原批执行期间和结束后，中央操作员 TUI 与 cocos-01 只读 TUI 均可打开两单查看日志。两端都显示 Slots“已失败／ZIP 已校验”，原 Unity 单“已失败／仅证据”。补单终态已在中央 TUI 复核。12 月 1 日上午从本机另行 SSH 登录专精机时需要重新认证，补单的专精机界面未作第二次实测。[两端角色、任务与回放游标](D43-P5-evidence/production.json)

## 12 月 1 日故障复核

**安卓截图。** 北京时间 00:34:58，制作机用一条循环依次拍 25 张，把安卓调试工具（ADB）的输出直接写进正式截图文件。00:36:16–00:36:23，本地 ADB 后台多次重新启动，并报告模拟器离线。第 1–6 张能完整读取，第 7 张只写入 1,238,866 字节，第 8、9 张为空，第 10–25 张又能完整读取。命令开始执行就会创建目标文件，中途失败会留下已经写入的部分。循环没有逐张检查退出状态或读完整张图，只在最后列出第 25 张，00:39:28 显示命令完成。正式验收随后查出了三张坏图。[连续 18 条制作机事件（原始时间为 UTC）](D43-P5-evidence/slots-screenshot-events.jsonl) · [签收文件核对](D43-P5-evidence/production.json)

**为何反复重启。** 在 cocos-01 上核实了 Apple M6、macOS 27.0 和事发时的 Android 平台工具 37.0.1。12 月 1 日北京时间 00:36:15 至 00:36:22，macOS 记录了四个不同的 ADB 服务进程自行异常退出（`SIGABRT`）。四份原始崩溃报告都指向局域网服务发现线程（`libadbmdns_zero_config_driver`）处理服务名称时，在收集调用栈（`_Unwind_Backtrace`）的过程中终止。ADB 自身日志同时报栈回溯编码无效。Google 在 37.0.3 发布说明中明确列出同芯片、同系统、同一崩溃位置的修复：旧版在忽略与 ADB 无关的局域网服务广播时尝试收集调用栈，在此处崩溃。由此判断本次命中了该已知缺陷。事发记录没有给出广播来源。[现场四份崩溃报告摘要及原件指纹](D43-P5-evidence/slots-adb-crashes.json) · [Android 官方版本说明](https://developer.android.com/tools/releases/platform-tools#revisions)

制作机上第 7 张文件的最后写入时间为 00:36:15.359，第一个 ADB 进程的崩溃记录时间为 00:36:15.468。随后每次需要与模拟器通信时，ADB 客户端都会在服务缺失时重新启动服务；接连三个新进程仍在同一处崩溃。第 8、9 张分别在 00:36:18 和 00:36:21 留下空文件，第 10 张于 00:36:34 写完并可完整读取。[截图时间、进程及信号](D43-P5-evidence/slots-adb-crashes.json) · [启动服务与设备离线日志](D43-P5-evidence/slots-screenshot-events.jsonl)

**升级后同场景验证。** cocos-01 的原 SDK 路径已升级到 Google 稳定版平台工具 37.0.3（构建 16887417），旧版保留在该机本次复测临时目录。12 月 1 日北京时间 11:29:10–11:33:55，在同一 Pixel_10 模拟器、同一 APK 的 Eternal 模式，按原坐标 (600, 2274) 点击，每次等待 2.5 秒后截屏。每张只拍一次，25 张在执行机和中央机逐张完整解码，尺寸均为 1080×2424，文件指纹逐份一致。局域网服务发现功能开启，ADB 服务进程全程为 72961，服务日志新增启动记录 0 条，新增 ADB 崩溃报告 0 份。这是截图专项复测，原单验收仍为失败。[逐张结果、服务标识及崩溃检查](D43-P5-evidence/slots-adb-37.0.3-retest.json)

**Unity 个人版。** 中央机原单的授权诊断记录了离线有效期已过，北京时间 11 月 29 日 17:30:12 到期。编辑器也报告找不到可用于更新授权的登录状态。11 月 30 日重新登录后，20:47 已能用生产版本创建空工程。12 月 1 日在生产用户环境用 Hub 自带的授权客户端 1.18.3 查询，个人版状态为有效（`Valid`），具备无人值守编辑器授权（`com.unity.editor.headless`），客户端显示的下次更新日期（`Update Date`）为 12 月 31 日 10:08:51（北京时间）。沙箱内同一次只读查询显示机器绑定无效，因此日常检查应使用实际运行任务的用户环境。[原单授权状态](../output/26-11-30/teenpattialkf12oi40ek/evidence/test-results/unity-license-status.txt) · [原单编辑器记录](../output/26-11-30/teenpattialkf12oi40ek/evidence/reports/03-unity-android-build-runtime.md)

### Unity 许可证长期维护方案

Unity 公布的个人版离线宽限期为 30 天，日常由已登录的 Hub 联网更新授权；Hub 的设置中也有许可证刷新入口。官方问题库记录过一种情况：旧许可文件刷新报错，但当前账户授权依然有效。生产机应以个人版授权状态和实际编辑器的结果判断可用性。[Unity 官方 30 天说明](https://discussions.unity.com/t/sign-in-and-unity-hub/932485) · [Hub 许可证管理](https://docs.unity.com/en-us/hub/manage-license) · [官方刷新异常案例](https://issuetracker.unity.com/issues/24030/unable-to-refresh-license-error-is-shown-when-an-expired-unityliculf-and-a-valid-nul-entitlement-are-present)

1. 在生产用户的 macOS 图形会话中保持 Hub 登录，随用户登录启动。每天在该用户环境调用 Hub 自带的 `Unity.Licensing.Client --showAllEntitlements`。仅记录个人版状态、无人值守编辑器权限、更新时间和检查时间，以连续两次观察到的更新日期向后推进确认续期成功。保留现有许可文件存在性检查，无须直接读取许可证或保存账户密码。
2. 建议剩余 7 天仍未推进时在机队控制台和当天报告提醒操作员，剩余 48 小时升级提醒。恢复联网后通过 Hub 的“设置 → 许可证 → 刷新”更新，若会话失效则由人重新登录。之后重新核对授权状态及日期。7 天和 48 小时是本方案预留的处理时间。
3. 每个含 Unity 的夜间批次在发出付费任务前重新查一次。由实际接单用户用配置的生产编辑器在独立临时目录创建空工程，核对退出码和工程标志。授权失效、状态未知或剩余时间不足以覆盖该单最长运行时间，就保留 Unity 订单排队，并在界面说明原因。其他已就绪的引擎照常领单。若临时工程因磁盘或编辑器问题失败，单独显示实际错误。恢复后以同一探针成功作为放行依据。[既有预检](../pi_factory/preflight.py#L844) · [当晚同版本探针](../prep/scratch/d43-p5-production-GNi7UM/verify-unity-start.py)

12 月 1 日已用隔离机队重放原单授权过期的记录，中央保留 Unity 的排队状态，双引擎 worker 可领取 Cocos。恢复后同一 worker 以生产版编辑器创建空工程，并在临时中央库领取 Unity 的首个租约。[复核数据](D43-P5-evidence/unity-license-gate.json) · [日常维护](../docs/D41-单机夜间运维手册.md#unity-生产机的授权维护)
