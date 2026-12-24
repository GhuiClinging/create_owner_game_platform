请实际完成一个可游玩、可重新构建、可供后续融合脚本使用的完整游戏 ZIP。所有产物必须来自同一次生产、同一设计、同一 Android 身份。

**无人值守执行声明：** 本任务在无人值守模式下自动执行。全程不得向用户提问、不得等待人工确认、不得因不确定而停止；遇到可自主判断的问题，按下文规则与工程常识自主决定，并在最终报告中记录决策；遇到真正的阻塞（缺少工具、权限、设备或依赖），继续完成不受影响的部分，把结果保留为待验收候选，并在报告中明确列出阻塞项与恢复步骤。

## 一、任务参数

* 任务编号（job id，外层 ZIP 名为 `blackjackdm2hxmiq5b1n.zip`）：`blackjackdm2hxmiq5b1n`
* Android 包名使用（applicationId，必须同时等于最终 Android 导出的 Gradle `APPLICATION_ID`、AndroidManifest 的 `package`/`applicationId` 和 `manifest.json.targetPackageName`）：`com.example.d25`
* 后端类别 category（**本任务已由上游固定，只能取此值**）：`CASINO`
* 屏幕方向 orientation（**本任务已由上游固定，只能取此值**）：`LANDSCAPE`
* 游戏玩法/类型：二十一点（Blackjack）比点数：玩家对庄家，目标是点数接近 21 且不爆牌，含要牌/停牌/加倍等玩家决策。
* 游戏名称（英文默认名，由你决定；须与 `manifest.json.defaultName`、Android 应用名、大厅标题一致；**必须符合"设计方向"的命名风格，且不得命中"历史产出摘要"的禁止清单**）：
* 大厅参考图（**仅用于理解信息架构、功能分区、信息层级与交互路径**；不得继承其布局版式、配色与美术风格；大厅布局以"设计方向"的布局原型为准）：`/Users/openclaw/Library/LinkCatLocalGameFactory/reference-images/lobby/blackjack/ChatGPT Image 2026年9月5日 16_09_46 (2).png`
* 界面语言：默认英文
* 融合脚本目录：`/Users/openclaw/workspace/a-to-b/shell_cocos_core`
* 最终输出目录（一切产物都要存储到这里）：`/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n`
* 版本：固定 `versionCode=1`、`versionName="1.0"`、`minSdkVersion=23`、`compileSdkVersion=36`、`targetSdkVersion=36`（后两项由公共脚本固定并校验，工程与导出不得改写）
* 字体目录：`/Users/openclaw/Library/LinkCatLocalGameFactory/font-library`

**设计方向（系统硬分配，不得更改；逐项落地）：**

【设计方向（系统硬分配，不得更改）】
布局原型：scrolling-journey｜卷轴长路式
  开始入口：场景中段主角/载具旁的浮签 CTA
  模式：沿长卷分布的 3 个节点入口
  商店：长卷右端的驿站/摊位
  活动：长卷左端的告示板
  设置：场景角落挂件（右上）
  进度：路径上的里程刻度条
  退出：场景角落挂件（左上）
  必现特征：单条场景长卷（横屏横向/竖屏纵向，多层视差）承载全部内容；入口=沿路径分布的节点/浮签；主角或载具位于长卷中段
  禁止形态：网格/卡片阵列；竖排导航栏；静态无纵深背景；楼层剖面/电梯井分层（属 elevator-stack）
题材：neon-casino｜赛博赌城｜family=neon-urban
成长系统：season-rank｜赛季段位（活动与商品形态由此派生）
风格：low-poly-stylized｜低多边形造型
配色：crimson-slate｜绯岩（锚点：绯红/岩板灰/炭黑）
字体：t1｜russo-one / orbitron / inter
命名风格：legend-reference｜传说典故式
商店呈现：sp9｜海报 diagonal-motion + icon emblem
icon 品类元素（CASINO｜重度；构图按「商店呈现」的 icon 类型，逐条对应）：
  character-portrait｜角色头像：女性荷官/赌客胸像，手持三张牌扇，前景筹码与金币，聚光灯，主体占 60–75%；底部预留约 18% 名称标签带
  object-closeup｜物件特写：女性手部持牌特写 + 筹码塔 + 金币，单主体强轮廓，手部不抢主视觉；底部预留约 18% 名称标签带
  emblem｜徽章：黑桃/牌面/筹码组成纹章，女性侧影，金属金边，赌场光；底部预留约 18% 名称标签带
  scene-miniature｜场景微缩：赌桌微缩场景 + 荷官/玩家剪影 + 牌与筹码 + 吊灯，48px 可辨；底部预留约 18% 名称标签带
  必含：≥3 类品类元素（金币（游戏内虚拟币）、筹码、扑克牌扇面、奖池爆发光效、牌桌绒面边缘）；主视觉三选一（人物/牌扇/本玩法符号，slots 必须选本玩法符号）；本玩法专属 ≥1 处且进入主视觉层级：A+K 黑杰克牌型特写、发牌靴、加倍筹码堆
  人物：必须出现成年女性角色；按构图表达（角色头像=胸像、物件特写=手部、徽章=侧影、场景微缩=微缩人物）；造型随题材 family，职业化、非性暗示
  玩法名称标签（唯一允许的文字）："BLACKJACK"；底部居中深色牌匾/绶带，高 13%–22%、宽 55%–88%、下探 ≤8%，不遮挡主体；外框可有细金边，文字区内不加其它金色装饰
  标签排版：全大写单行、字高 ≥10%（1024 下 ≥102px）、headings 字体气质、粗体、字距 ≥2%；金色渐变字 + 深色描边，对比度 ≥3.0；不得拼错或加字
  标签验收：casino-icon.json 的 label（text/zone/bbox/capHeightRatio/contrastRatio/fontRole/spellingVerified=read-back）；96×96 可辨，48×48 不计
  赌场金（不受本任务配色限制，仅金币/筹码）：色相 35°–55°，金色像素 ≥6%；负面词剔除 gold、metallic
  生图片段（追加到通用片段后）：正：casino icon: recognizable playing cards, casino chips with white edge stripes, polished gold coins, an adult female casino host, dramatic casino spotlight, bold readable silhouette at small size; the words "BLACKJACK" in bold bright-gold capitals on a dark bottom ribbon, spelled letter-for-letter with no extra text；负：avoid: real money, banknotes, currency symbols, real casino brands or logos, full game title or taglines, price or amount text, photorealistic real person, sexualized pose, minors, religious symbols, cigarettes, alcohol, baked rounded corners, any text other than "BLACKJACK", misspelled or extra letters
  可读性：1 主视觉 + ≤2 个次要元素；主体 ≥55%；四边留白 ≥12%；48×48、96×96 缩略图可辨；不烘焙圆角；除玩法名称标签外无任何文字
  禁止：真实货币符号（$ € ₹ ¥ £）与纸币；real cash / win money / 赢真钱 / 提现 / 兑换 等真钱暗示文案；真实赌场品牌或 logo；游戏中不存在的玩法道具作为主元素（如轮盘、骰盅）；完整游戏标题/版本后缀/标语/金额数字（玩法名称标签除外）；标签以外的任何文字（含拼错、多余字母、装饰性假字）；真人肖像/未成年人/性暗示；烘焙圆角或硬边框；与玩法无关的元素作为主视觉（slots 的牌只作小面积氛围）
  证据：evidence/casino-icon.json（schemaVersion 2）+ 五档 mipmap 与 icon.png 同源
商店图品类元素（CASINO｜重度营销｜整张一次生图｜品类主导，五张逐张满足；与海报版式说明冲突时以本小节为准）：
  生成方式：五张各一次 image_generate 生成整张海报（1600×784），以该张真实截图作 Image 1；不抠图、不叠层、不本地排版/文字；只允许裁到 1024:500 并缩放到 1024×500
  定位：CASINO 是主视觉、截图是配角；截图区约 22%–38%，平面正视、不旋转/透视/拉伸；256×125 第一眼读出赌场
  海报版式说明（仅约束标题字形与边框装饰）：对象沿对角线运动构图；动作截图适度裁切放大
  五张构图配方（01–05 依次各用一条）：
    01 split-half｜左右对半：截图右侧约35%，左侧筹码塔+金币瀑布；前景筹码压过截图边框但不遮挡UI；标题左上。
    02 coin-rain-front｜前景金币雨：截图低中心约32%，金币雨从顶部贯穿全幅；底部金币堆积；标题右上。
    03 jackpot-burst｜奖池爆发：截图左侧约32%，右侧奖池金光爆发+筹码金币飞散；标题左上。
    04 card-fan-stack｜巨型牌扇：截图居中约34%，巨型牌扇在其后方展开；前下方筹码金币；标题右上。
    05 treasure-pedestal｜金币山底座：截图立在金币山顶部约30%，两侧筹码塔收边；标题上中。
  主视觉必含：金币与筹码同时作为前景；每张 ≥3 类；品类元素库：金币（游戏内虚拟币）、筹码、扑克牌扇面、奖池爆发光效、牌桌绒面边缘
  本玩法专属（至少 2 张的主视觉含有）：A+K 黑杰克牌型特写、发牌靴、加倍筹码堆
  女性角色（可选，建议 2 张）：成年女性 host / dealer / player；正：optional adult female casino host, dealer or player, elegant and confident, in the same paper-cut style, foreground or mid-ground supporting character, casino attire；负：real person likeness, photorealistic person, sexualized pose or clothing, minors, revealing outfit；作为前景/次主视觉，不得压过金币+筹码或遮挡截图 UI
  截图保真：保留 UI 布局/模式名/按钮/文字/数值；不得新增/改写/补出不存在的 UI；出现透视/弯曲/拉伸或数值变化即重生成；连续 3 次不达标报告阻塞
  赌场金（不受本任务配色限制）：金币金属金（色相 35°–55°，带高光），筹码可用配色并加白色边条；整图暖金 ≥20%
  整张生图片段：正：faceted low-poly forms, flat-shaded polygons, crisp geometric silhouettes, soft ambient light；polished metallic gold casino coins with bright specular highlights, rich casino chips with white edge stripes；crimson red, slate grey, charcoal black, sharp contrast；one single full-bleed poster, flat front-facing screen, no layers
  整张生图负面词：avoid: glossy plastic, photoreal PBR, high-poly detail, painterly strokes; candy pink, pastel, warm beige; text other than the exact headline and tagline, extra marketing copy, badges, stats, fake UI, invented numbers, tilted/warped/stretched screen, currency symbols, banknotes, real brands
  文案：只保留标题 1 行 + 英文短句 1 行（≤6 词）；逐字给定；不得有信息胶囊、要点列表、数值标签、页码、角标说明、水印；环境道具字 ≤2 词、拼写正确、无数字/承诺
  做法：一次生成 → read 原图逐项检查 → 达标后只裁切缩放到 1024×500；不达标只改一个变量重试，最多 3 次；不得用本地文字/贴图修复
  证据：evidence/store-posters.json（schemaVersion 3）+ evidence/store-posters/raw/NN.png + NN-prompt.txt；reports/02 逐张 read-back
  禁止：真实货币符号（$ € ₹ ¥ £）与纸币；real cash / win money / 赢真钱 / 提现 / 兑换 等真钱暗示文案；真实赌场品牌或 logo；游戏中不存在的玩法道具作为主元素（如轮盘、骰盅）
生图提示片段（每次调用 image_generate 必须带入）：
  正：faceted low-poly forms, flat-shaded polygons, crisp geometric silhouettes, soft ambient light；crimson red, slate grey, charcoal black, sharp contrast
  负：avoid: glossy plastic, photoreal PBR, high-poly detail, painterly strokes; candy pink, pastel, warm beige
与历史区隔：不得复用「历史产出摘要」中的名称、命名体系与布局套路；本次分配的题材 family 可与历史相同（系统已保证核心轴差值），但地点、角色、道具与叙事细节须与同题材历史包明显区隔。

**历史产出与名称禁止清单（不得复用）：**

【历史产出与名称禁止清单（不得复用）】
最近产出：
- Winding Stream Gambit｜gomoku｜oriental
- Coyote Mesa 1849｜gold-miner｜west
- DHAMAKA TAASH｜teen-patti｜neon-urban
- CaravanZa｜teen-patti｜desert
- Saffron Frost｜teen-patti｜bazaar
- TIDEPATTI｜teen-patti｜coast
- Amber Facet｜teen-patti｜artisanal
- Marwar Court｜teen-patti｜rajput
禁止核心词（游戏名英文不得含其中任一词）：neon, ace, marwar, court, amber, facet, tidepatti, saffron, frost, caravanza,
dhamaka, taash, coyote, mesa, 1849, winding, stream, gambit, fable, crimson, crown, cynosure, deep,
vein, prism, relic
禁止名称（精确匹配）：
  Hour；Ballad Road；The Garden Gate；The Bramble Path；The Lantern Watch；The Thorn Gate；The Wandering
  Verse；Winding Stream Gambit；曲水流觞五子棋；Winding Duel；Bronze Clepsydra；Grove Without End；First
  Cup；Gathered Leaves；Swift Crossing；The Fifth Stone；Moonlit Gathering；Coyote Mesa 1849；郊狼台地
  1849；Prospector Run；Assay Blitz；Claim Survey；Trailhead Roll Call；Mesa Haul Order；Camp Supply
  Round；Night Camp Vigil；Long Trail Survey；DHAMAKA TAASH；炸场塔什；DHADAAM DUEL；ZAP GHADI；CHALTA
  RAHE；DHAMAKA SEASON；TAPORI TRIALS；CHAK-CHAK COMBO；PATTI PUNCH；JHAKAAS HAUL；CaravanZa；卡拉万扎；Caravan
  Table；Sunset Trial；Endless Dune Run；Salt Gate Caravan；Amber Well Rush；Mirage Bazaar Fair；Dune of
  Whispers；Coral Sunset Court；Saffron Frost；藏红霜雪；Slow Simmer；Flash Sizzle；Perpetual Pot；Fresh
  Batch；Kiln Build Order；Lantern Row；Dash Contract；Night Watch Bazaar；TIDEPATTI；潮汐牌；TIDE TABLE；SURF
  SPRINT；ENDLESS REEF；PARASOL PARADE；REEF RUNWAY；GLACIER GALA；TAILOR'S TIDE；LAGOON LOOKBOOK；Amber
  Facet；琥珀琢面；Brass Wager；Sunburst Climb；Vault Ascent；Daily Lapidary；Streak Setting；Facet Finder；Carat
  Climb；Market Bounty；Marwar Court；马尔瓦尔宫廷；Darbar Classic；Jharokha Rush；Sheesh Mahal Run；Chapter I ·
  Sandstone Threshold；Chapter II · Copper Bazaar；Chapter III · Jharokha Whispers；Chapter IV · Mirror
  Hall Duel；Chapter V · Nine Gem Durbar
  （较早名称已截断，见完整清单）
完整禁止清单（核心词 26 个 / 精确名 140 个，必须读取并逐项避开）：/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/design-banned-names.json

**环境（固定，直接使用以下值）：**

* Cocos Creator 命令行入口：`/Applications/Cocos/Creator/3.8.8/CocosCreator.app/Contents/MacOS/CocosCreator`
* Cocos 3.8.8 engine/native：`/Applications/Cocos/Creator/3.8.8/CocosCreator.app/Contents/Resources/resources/3d/engine/native`
* Android SDK：`/Users/openclaw/Library/Android/sdk`
* JDK17（JAVA_HOME）：`/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home`
* NDK 版本：`28.1.13356709`
* Android Gradle Plugin（AGP）版本：`8.10.1`
* 模拟器 AVD：`Pixel_10`

**目录约定（必须遵守）：**

* 生产工程目录：`/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/production/`
* 交付组装区：`/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/delivery-staging/`
* 证据目录：`/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/`
* 最终交付 ZIP：`/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/blackjackdm2hxmiq5b1n.zip`

## 二、产品身份与屏幕方向

1. 同一次生产固定唯一任务编号、游戏名称、包名、版本和方向。所有工程、导出、素材、Manifest、Icon、截图必须属于这一次生产，不能混入旧任务产物。
2. 屏幕方向由后端类别决定，且**已由上游根据类别固定给出**（`CARD`、`CASINO`、`ARCADE`、`STRATEGY` → `LANDSCAPE`；`PUZZLE`、`CASUAL` → `PORTRAIT`）。本任务的类别为 `CASINO`、方向为 `LANDSCAPE`。**你不得更改类别，也不得更改方向**；若发现给定的类别与方向映射不一致，直接报告冲突并停止受影响的步骤，不得静默改方向或改类别。第五节商店图要求须与最终方向一致。
3. `category`、`orientation`、`code` 一旦确定，Android 导出、Manifest、商店图和验收证据必须一致。
4. **设计方向为硬约束（见第一节"设计方向"块）：** 大厅布局必须采用指定的布局原型，并按其中的槽位落位、必现特征与禁止形态执行；配色域、风格族、字体三角色组合、世界观题材、成长系统、命名风格与商店呈现均按分配执行。若认为某项分配与玩法存在冲突，**不得自行更换**：仍按分配执行，并在报告中登记冲突与处理方式。布局原型是唯一布局来源，参考图不得用于决定布局版式。
5. **与历史区隔（见第一节"历史产出摘要"）：** 不得复用其中出现过的名称（游戏名中英文、模式名、活动名）与命名套路；游戏名英文不得包含"禁止核心词"中的任何词；不得复用历史产出的布局组合套路；题材 family 以设计方向分配为准（同 family 时地点、角色、道具与叙事须明显区隔）。完整禁止清单以"历史产出摘要"末行给出的 JSON 文件为准，必须读取并逐项核对（摘要内只列出部分）。
6. **设计身份证据：** 必须生成 `evidence/design-identity.json`（字段见第七节），逐项记录实际落地的设计方向（含 7 个区块的落位方式与实际配色色值）。
7. **题材合规：** 题材表达不得出现具体宗教神祇形象、宗教场所符号或现实宗教用语。

## 三、游戏内容必须完整可玩

1. 完整大厅：明确的游戏入口、模式选择、商店、活动、设置及必要的玩家进度展示；所有按钮都有真实行为，不得有假按钮或只弹提示。
2. 三种实际可玩的不同模式：优先采用普通积分、限时闯关、无限模式。若某模式不适合该玩法，自行设计更合理的替代模式，并说明原因。三个模式必须在目标、规则、结束条件或进度机制上存在实际差异，不能只改名称或配色。
3. 每个模式都有清晰规则、开始流程、操作反馈、胜负或结束判定、结算、重开及返回大厅路径。对战类游戏提供离线对手或合理的本地对战方式，不能等待不存在的在线玩家。

   **玩家决策硬要求：** 若玩法包含玩家决策（例如下注、选牌、落子、消除选择、路线或目标选择等），对局必须有真实的玩家决策阶段。完成必要的初始化/开局步骤后，必须停在“等待玩家操作”，不得自动替玩家执行任何决策动作，也不得由定时器、动画回调或 AI 自动跑完整局。只有**实际满足玩法规则**的自然结束（例如恰好达成胜利条件、或确无合法操作可继续等）才允许无需进一步操作直接结算；延迟几秒显示预先算好的结果不算修复。一次点击不得因事件重复绑定或触摸穿透而执行多个玩家动作。纯反应/无决策玩法可豁免此条，但须在报告中说明。

4. 至少五个完整本地活动。每个活动都要有明确的参与方式、目标、进度、完成条件、奖励和领取状态；奖励影响真实游戏状态，且必须防止重复领取（存档记录领取状态，重启后仍生效）。**活动形态必须按"设计方向"的成长系统派生（见 §2.4）。**
5. 商店只使用通过游戏获得的本地虚拟货币，提供实际生效的装饰或适合玩法的商品。余额扣除、购买结果、重复购买限制和存档必须正确；不接真实支付。**商品形态必须按"设计方向"的成长系统派生（见 §2.4）。**
6. 设置至少包括音乐和音效独立调节、玩法说明及必要基础设置，设置结果必须保存。
7. 实现“退出当前对局返回大厅”和 Android 端“退出到桌面”，重要进度丢失前给出确认。
8. 保存必要的进度、余额、活动领取状态、已购内容和设置。验证重启后恢复、首次启动和异常存档处理；非法操作不得改变状态。
9. 玩法规则必须可机器判定：明确初始余额/筹码、胜负条件、结束条件、结算公式、奖励写入哪个存档字段；同一次结算同时满足完成条件与失败条件时，固定先判完成、后判失败。
10. 游戏完全离线可玩。Android 声明 `INTERNET` 权限，但不实现登录、联网对战、广告、分析、支付或远程配置。**不接入 Google Play Billing**：工程、Android 导出与最终 APK 中都不得出现计费权限（`com.android.vending.BILLING`）或计费依赖（`com.android.billingclient`）；最终 APK 的权限集合固定为 `INTERNET`、`ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE` 三条，由公共脚本统一幂等保证（清单移除指令、`PROP_ENABLE_INSTANT_APP=false`）并在构建/复验中机器断言。不要自行增删权限或"顺手清理"清单。

## 四、美术、动画和声音

1. 从全新 Cocos Creator 3.8.8 工程创建，使用官方 Empty 2D 空白模板；不得复制其他游戏工程改皮，也不得下载第三方完整项目冒充本次开发。
2. 只从大厅参考图提取**信息架构、功能分区、信息层级与交互路径**（例如哪里开始游戏、哪里展示核心玩法、哪里放置商店、活动、排行榜等）；**大厅的具体布局与区块落位以 §2.4 指定的布局原型为准，不得照搬参考图的版式骨架，不得继承参考图的配色与美术风格**。组件、装饰和视觉资产必须重新设计，不照搬，不将原参考图放入工程或交付包。

   参考图仅用于理解：

   - 大厅信息架构与功能分区
   - 信息组织方式
   - 用户操作路径
   - 游戏内容展示方式

   不得将参考图理解为普通 App UI 或网页 Dashboard。

   大厅中的所有核心视觉元素（包括但不限于游戏入口、游戏卡片、Banner、轮播区域、活动入口、功能按钮、角色展示区域、场景装饰等）都必须设计为**完整独立的游戏美术资产（Game Art Asset）**，而不是简单的信息容器、矩形卡片或普通 UI 组件。

   每个游戏内容展示区域必须拥有独立的视觉主题，包括：

   - 完整主题插画或关键视觉图（Key Visual）
   - 独立世界观背景
   - 角色、生物、建筑、道具或核心对象设计
   - 与所选风格族一致的材质、笔触与细节
   - 与风格族一致的光影与氛围（不限定渲染语言）
   - 明确的空间与层次组织
   - 动效与环境特效（按风格族定义的表现方式）
   - 商业级完成度（不设风格限定）

    **质感、光影与渲染语言一律由本任务指定的风格族与配色域定义；不得默认回到超光泽 3D 渲染风格。**

   禁止生成：

   - 普通矩形卡片 + 图片 + 文字的简单组合
   - 空白背景卡片
   - 单纯文字展示模块
   - 扁平化 UI 组件
   - 类似网页后台的列表布局
   - 没有主题内容的占位元素
   - 仅依靠文字区分不同游戏内容
   - 默认模板化按钮或菜单

   每个游戏入口都应该像一个独立发行游戏的宣传封面，而不是一个菜单按钮。

3. 游戏主要视觉素材必须实际调用生图模型生成，包括但不限于：

   - 游戏背景
   - 场景环境
   - 核心对象
   - 角色或生物
   - 游戏封面
   - Banner
   - 活动视觉
   - 装饰元素
   - 正式图标

   所有生成素材必须符合当前游戏类型和玩法主题，并具有独立完整的美术设计。

   禁止使用：

   - 大面积纯色方块
   - Emoji
   - 简单渐变背景
   - 临时占位图片
   - 默认 UI 图标
   - 未完成的原型素材

   生成的视觉资源必须达到商业游戏资产标准，而不是设计稿占位资源。

   文字、数字和交互控件必须由真实 UI 系统实现，避免直接将不可编辑文字绘制进图片。
   若"设计方向"含「icon 品类元素」小节：CASINO 图标的扑克牌面允许出现 A/K/Q/J 角标与花色符号（作为牌面图形符号），底部允许且必须出现小节指定的「玩法名称标签」；除此之外不得出现完整游戏标题、版本后缀、标语、金额或其它文案；其余素材仍遵守本条。

   所有生图素材必须满足：

   - 原创生成
   - 可商业交付
   - 与整体游戏视觉风格一致
   - 具有明确来源和许可记录

   生图工具不可用时必须明确报告阻塞原因，不得声称已生成，也不得使用临时素材降级交付。

   **生图约定（本任务固定）：**

   - 生图模型已由系统固定为 `openrouter/openai/gpt-5.4-image-2`，`image_generate` 工具**不接受 model 参数**，不要尝试切换模型。
   - 生成的图片默认写入相对当前工作目录的 `.pi/images/`，也可用工具的 `outputDir` 参数指定目录；务必记录每张图的**绝对路径**。
   - 生图工具**只返回文件路径**，图片内容不会自动进入你的上下文；且历史图片会被上下文治理省略。**需要再次查看某张图时，直接用 read 工具重新读取该图片路径**，不要凭记忆描述。
   - 避免无意义重复生成：优先迭代与复用；`n` 参数只用于同一提示词的多变体，需要不同素材时用不同提示词分别调用。
   - **每次 `image_generate` 的提示词都必须带上"设计方向"块中的生图提示词片段（正片 + 负面词）**；负面词以 `avoid: …` 形式并入提示词。
   - **商店五图固定为“整张一次生图”**：每张只调用一次 `image_generate`，把该张对应的真实运行截图作为 `image` 的 Image 1，一次生成完整海报；不得再分别生成主视觉层、抠图、贴图或本地排版。唯一允许的本地处理是居中裁到 `1024:500` 比例并等比缩放到 `1024×500`。
   - 商店五图生成固定 `size="1600x784"`、`n=1`；**不要传 `quality` 参数**（当前 provider 对 quality 返回 network error；模型默认质量已通过 D25 样张验证）。
   - 每张生成后必须用 `read` 重新打开 raw 图，逐项检查截图 UI、标题/短句、额外文字与假 UI；不达标只改一个变量重试，最多 3 次；**不得**用本地文字层或贴图“修复”，仍不达标按阻塞处理。
   - 商店图参考图必须是本任务 `evidence/runtime/` 下的真实截图；每张只用一张，五张不同；不得使用旧任务、网络图片或设计稿代替。
   - 若"设计方向"含「商店图品类元素」小节，生成整张海报时按该小节执行（构图、赌场金、文案、女性角色、截图保真）；通用风格/配色片段仍带入提示词。
   - 商店图标题只保留 1 行，短句 1 行（CASINO ≤6 词；其他类别 ≤12 词），逐字照抄；不得出现额外营销文案；环境道具字仅允许 ≤2 个单词、拼写正确、无数字/承诺，并在证据中登记。
   - 商店图必须保存 raw 原图到 `evidence/store-posters/raw/NN.png`、完整提示词到 `NN-prompt.txt`，并生成 `evidence/store-posters.json`（schemaVersion 3）；最终交付图只由 raw 裁切缩放得到。
   - 若"设计方向"含「icon 品类元素」小节，生成 `icon.png` 时把该小节的「icon 生图片段」追加到通用片段之后（正片与负面词都要带），并按分配到的 icon 构图类型选择对应配方；「玩法名称标签」的文字必须逐字照抄（大小写、空格都不改），不得拼错、加字或换成游戏名。
   - 必须生成 `/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/material-sources.md`，为每张进入工程的素材登记：素材文件名 / 在工程中的路径、来源（模型生成 / 公有领域 / 自制）、生成提示词或来源说明（**含实际使用的风格/配色片段，便于核对**）、许可说明。

4. 所有视觉设计必须服务于当前游戏类型和玩法主题。

   不同类型游戏（例如：

   - CARD 卡牌
   - CASINO 赌场
   - PUZZLE 益智
   - STRATEGY 策略
   - CASUAL 休闲
   - ARCADE 街机

   等）应根据自身世界观重新设计视觉语言，不得套用固定大厅模板或只修改颜色、名称。**不得跨包复用同一套组件视觉语言**（按钮、卡片、货币条、边框等造型语言必须随本任务指定的风格族与世界观重新设计），不得继承参考图的配色与美术风格。

5. 所有页面保持一致的视觉风格，文字清晰、层级明确；检查不同屏幕比例下的裁切、遮挡、触控区域和安全区域。
6. 提供与玩法匹配的真实动画，例如：

   - 进入游戏过渡动画
   - 角色动作
   - 物体移动
   - 成功反馈
   - 失败反馈
   - 奖励展示
   - 结算动画

   不能使用黑屏、静态等待或假加载代替。

7. 提供适合游戏主题的本地背景音乐和操作、成功、失败、奖励等音效。

   要求：

   - 音量设置实际生效
   - 页面切换不重复叠播
   - 后台与恢复行为正常
   - 音效与游戏反馈匹配

8. 字体交付链必须完整（这是自动系统的硬检查项）：

   * 工程自带真实字体文件，不能依赖制作机器恰好安装的字体，也不得退回 Cocos 系统字体；
   * 按 `headings`（标题）、`numerals`（数字）、`body`（正文）三个排版角色分别引用对应字体（**对应字体家族以"设计方向"的字体组为准**），三角色都必须在工程场景或脚本中被引用；
   * 工程内不得混入批准字体集合之外的任何字体文件，覆盖 `.ttf`、`.otf`、`.ttc`、`.woff`、`.woff2`、`.fnt`（Cocos 位图字体）；
   * 字体必须真正进入最终 Android 构建产物（按字节存在，而不只是资源 uuid）；
   * 每个字体家族随工程交付 `LICENSE.txt` 等来源与许可文件；
   * 字体缺失、被替换、库外字体混入或未进入构建产物，都按交付缺失处理，不得豁免。

## 五、Cocos 与 Android 工程要求

### 公共导出流水线（硬性要求）

公共脚本固定为 `/Users/openclaw/workspace/pi/pipeline/cocos_android_pipeline.py`。生产开始前必须读取同目录 `README.md`，执行 `python3 <公共脚本> --version` 并在 ZIP 外的生产证据 Manifest 记录脚本版本和 SHA-256。不得复制该脚本后改成项目专用版本，不得用项目内自建的导出或打包脚本取代它。

每个任务必须按以下顺序使用同一份公共脚本：

```bash
python3 /Users/openclaw/workspace/pi/pipeline/cocos_android_pipeline.py export \
  --project <最终源工程> --application-id com.example.d25 --app-name <英文游戏名> \
  --orientation LANDSCAPE --abis <逗号分隔ABI> \
  --creator /Applications/Cocos/Creator/3.8.8/CocosCreator.app/Contents/MacOS/CocosCreator --engine-native /Applications/Cocos/Creator/3.8.8/CocosCreator.app/Contents/Resources/resources/3d/engine/native \
  --android-sdk /Users/openclaw/Library/Android/sdk --java-home /opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home --ndk-version 28.1.13356709 \
  --log-dir /Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/build-logs

python3 /Users/openclaw/workspace/pi/pipeline/cocos_android_pipeline.py build \
  --project <最终源工程> --application-id com.example.d25 --app-name <英文游戏名> \
  --engine-native /Applications/Cocos/Creator/3.8.8/CocosCreator.app/Contents/Resources/resources/3d/engine/native --android-sdk /Users/openclaw/Library/Android/sdk --java-home /opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home \
  --ndk-version 28.1.13356709 --log-dir /Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/build-logs \
  --clean --apk-output /Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/acceptance.apk

python3 /Users/openclaw/workspace/pi/pipeline/cocos_android_pipeline.py package \
  --project <最终源工程> --application-id com.example.d25 --app-name <英文游戏名> \
  --output /Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/delivery-staging/bundle.zip

python3 /Users/openclaw/workspace/pi/pipeline/cocos_android_pipeline.py verify-bundle \
  --bundle /Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/delivery-staging/bundle.zip --application-id com.example.d25 --app-name <英文游戏名> \
  --rebuild --engine-native /Applications/Cocos/Creator/3.8.8/CocosCreator.app/Contents/Resources/resources/3d/engine/native --android-sdk /Users/openclaw/Library/Android/sdk \
  --java-home /opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home --ndk-version 28.1.13356709 \
  --log-dir /Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/build-logs
```

只有上述四步均成功，才可将该 `bundle.zip` 装入外层 ZIP。`export` 会清理旧 Android 导出后重新生成；`build` 强制使用工程自带 Wrapper 干净构建 Release；`package` 是 `bundle.zip` 的唯一允许生成方式；`verify-bundle --rebuild` 必须从新解压目录再构建。不得用手工 `zip`、Finder 压缩或其他脚本生成内层包。四个步骤均内置 Android 交付合同断言（`compileSdkVersion=36`/`targetSdkVersion=36`/`minSdkVersion=23`、权限白名单三条、无计费代码），任一不满足即整条流水线失败，不得绕过。

**长命令与日志：** Cocos 导出、Gradle 构建等命令耗时可能达数分钟到数十分钟。执行时把完整输出重定向到 `/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/build-logs/` 下的日志文件（例如 `export.log`、`build.log`、`verify-bundle.log`），只在终端查看摘要；不要把数万行构建日志直接灌入对话。pi 无后台 bash，需要时可显式设置较长超时或用 tmux。

公共脚本统一管理 `build/android/proj/settings.gradle`、根 `build.gradle`、`native/engine/android/app/build.gradle`、`native/engine/android/instantapp/build.gradle`、`build/android/proj/cfg.cmake`，以及 `native/engine/android/app/AndroidManifest.xml` 中的计费权限移除指令（`xmlns:tools` + 唯一一行 `<uses-permission android:name="com.android.vending.BILLING" tools:node="remove"/>`）。项目不得在脚本处理后再手工改写这些文件（含清单里的该指令），工程自身也不得声明计费权限或计费依赖。构建时只通过参数或环境变量传入 Cocos 引擎路径，不得将 SDK、NDK、JDK、Cocos、签名或制作机路径写入交付工程。检查 ZIP 内容时不得受 `.gitignore` 影响而跳过 `build/`。

两个根 Gradle 文件以**公共脚本内置的基准模板**为准（不依赖任何外部示例工程路径）。公共脚本必须按内置基准生成并校验：`settings.gradle` 直接通过 `NATIVE_DIR` 定位 `app`/`instantapp`，只允许工程名和 `libservice` 模块存在性随工程变化；根 `build.gradle` 固定使用 Android Gradle Plugin `8.10.1`，并直接执行 `apply from: NATIVE_DIR +"/build.gradle"`。不得引入 `gradle.ext.NATIVE_DIR`、`gradle.ext.RES_PATH` 等替代路径合同。普通 Gradle 构建成功但不符合该基准时仍判定失败。

如 Cocos 模板、融合脚本或工具链变更导致公共脚本不兼容，必须如实报告。不得为单个游戏绕过公共脚本；经人工确认后只升级公共脚本，并对受影响任务重做导出、构建、打包和证据。

1. 先读取融合脚本 README 和输入检查实现，再读取公共导出脚本及其 README，以实际代码为准。目前以 Cocos Creator 3.8.8 为兼容目标；记录实际使用的 Cocos、JDK、SDK、NDK、Gradle 版本。环境不匹配时先报告，不静默换版本，不静默升级或替换 Cocos。
2. 交付完整 Cocos 源工程，包括实际场景、脚本、美术、音频、字体、资源元数据、项目设置和必要原生文件。工程必须能在新目录打开并重新构建。
3. 游戏逻辑与界面分离：把可判定的玩法规则放进不依赖 Cocos、浏览器、网络和真实文件系统的纯逻辑模块；界面组件从该模块创建唯一游戏会话，界面显示、按钮动作和存档都只用这一个会话，不得另建第二份会话。随机过程必须由固定种子驱动，同一 seed 必须复现同一结果（例如同一牌序、同一棋盘或同一对手决策序列），并提供可独立运行的逻辑测试。
4. 从该工程最终版本使用公共脚本 `export` 真实生成 Release Android 导出，不能手工拼凑目录、复制旧导出或仅修改配置声称已导出。导出必须由一次干净的正式构建产生，不复用开发预览或增量缓存。
5. 最终将 Cocos 源工程与同一次 Android 导出组装为一个完整工程，压入 `bundle.zip`。`bundle.zip` 内直接以 Cocos 工程根目录布局，至少保留：
   * `assets/`
   * `settings/`
   * `package.json`
   * `native/engine/android/`
   * `native/engine/common/` 及实际构建所需的其他原生文件
   * `build/android/proj/`（含 `gradle.properties`、`gradlew`、`gradle/wrapper/`）
   * `build/android/data/`（或 `build/android/assets` 指向 `data`）及构建所需的其他导出文件
   * 工程必需的其他项目配置（`tsconfig.json`、`.creator/` 等）
6. `build/android/proj/gradle.properties` 必须保留融合脚本要求的配置，并先核对其实际约束：
   * 必须且只能各有一条 `RES_PATH=`、一条 `NATIVE_DIR=`、一条 `APPLICATION_ID=`；
   * `APPLICATION_ID` 等于本任务包名；
   * `PROP_COMPILE_SDK_VERSION`、`PROP_TARGET_SDK_VERSION` 固定为 `36`、`PROP_MIN_SDK_VERSION` 固定为 `23`，且 `PROP_ENABLE_INSTANT_APP=false`（由公共脚本写入并校验，项目不得改写）；
   * `RES_PATH`、`NATIVE_DIR` 使用相对工程根的路径（融合脚本装配时会覆写为工作区内的路径），不得写入制作机绝对路径；
   * 不得只创建同名空目录或空文件通过检查；
   * `settings.gradle` 和根 `build.gradle` 必须通过公共脚本内置基准模板校验，不能用项目自定义桥接代码替代。
7. 内部生产阶段可以分别保存源工程和 Android 导出，但最终交付必须合并为上述完整工程。外层 ZIP 不再额外提供 `cocos-project/` 或 `android-export/`，内层 `bundle.zip` 也不使用这两个平级目录存放重复工程。
8. 由公共脚本在 Android 导出和工程组装时处理路径可迁移性，保留 Gradle Wrapper 及必要构建配置，清除制作机器绝对路径。SDK、NDK、Cocos 引擎等环境依赖只在命令执行时提供，在 ZIP 外说明准备方法。不能把路径处理推迟成“压缩前随意替换字符串”。
9. 先核验最终组装布局中的工程，再使用公共脚本 `package` 打包；打包后还须按第七节完成两层解压复验。若融合脚本的路径要求与可迁移交付存在冲突，报告具体约束与阻塞，不伪称兼容。
10. 原生游戏必须真实构建运行；不能以网页预览代替 Android 验证。最终 Android 构建优先使用固定 AVD `Pixel_10`（Google Pixel 10、Android 37.1 Google Play、ARM64、16K page）；不可用时使用等效真实设备或模拟器，并如实记录设备环境与实际覆盖范围。**验收截图必须来自模拟器/真机的真实运行画面**，不得用设计稿或网页预览冒充。
11. 本任务只交付融合输入游戏，不执行后续 APK 融合、加密注入、服务器发布或融合脚本的一键 APK/AAB 发布流程。融合脚本的 `init-project` 需要“完整 Cocos 工程 + 二层 APK”，`assemble` 会复制工程（忽略 `.git`、`.gradle`、`build`、`library`、`temp`、`node_modules`）后单独复制 `build/android`，并改写 `RES_PATH`、`NATIVE_DIR`、`APPLICATION_ID`。本次交付的 `bundle.zip` 只提供完整工程；若没有后续融合所需的二层 APK，只能报告已验证的输入结构兼容范围，不能声称完整融合通过。

## 六、交付 ZIP

外层最终交付包结构必须为：

```
blackjackdm2hxmiq5b1n.zip
├── manifest.json
├── icon.png
├── screenshots/
│   ├── 01.png
│   ├── 02.png
│   ├── 03.png
│   ├── 04.png
│   └── 05.png
└── bundle.zip
```

`bundle.zip` 内部直接是完整工程根目录。以上“其他必需文件”表示实际构建依赖，不创建同名占位文件或目录。

1. 外层完整 ZIP 是本次唯一正式交付包；内层 `bundle.zip` 仅承载完整工程。`manifest.json`、`icon.png`、`screenshots/` 与 `bundle.zip` 必须位于外层 ZIP 根级，不增加 `store-assets/` 或额外包装目录。不得覆盖已存在的同名成功 ZIP。
2. 五张商店图均为 `1024 × 500` PNG，全部采用「整张一次生图」：每张以最终版本的一张真实运行截图作为 Image 1，单次生成整张海报；不得分层抠图、贴图或本地排版，唯一允许的本地处理是居中裁到 `1024:500` 比例并等比缩放到 `1024×500`。生成时请求 `1600×784`，不传 `quality`；五张分别覆盖大厅、核心玩法、模式/活动/商店等实际内容，使用五张不同截图，构图不重复，按"设计方向"的海报版式与（如有）「商店图品类元素」小节组织。不得用生图模型伪造不存在的玩法截图；截图中的 UI、文字、数值、按钮必须来自该张真实截图，模型不得新增/改写；竖屏任务用竖屏面板呈现，不横向拉伸。若"设计方向"含「商店图品类元素」小节，五张必须逐张满足其全部要求；该小节优先于本条默认描述。标题只保留 1 行、短句 1 行（CASINO ≤6 词；其他类别 ≤12 词），逐字给定；不得有额外营销文案；环境道具字仅允许 ≤2 词、拼写正确、无数字/承诺，并登记到证据。
3. 正式 Icon 固定为 `1024 × 1024` PNG，**按"设计方向"指定的 icon 构图类型（角色头像 / 物件特写 / 徽章 / 场景微缩）设计**，与游戏整体风格一致，并应用到 Android 游戏中。若"设计方向"含「icon 品类元素」小节：按该小节的构图配方、人物与牌/筹码/金币/赌场光要求、可读性规则执行；小节优先于本条默认的"与游戏整体风格一致"描述，但 1024×1024、按分配构图、应用到 Android 游戏中不变。图标不得烘焙圆角；除「玩法名称标签」外不得烘焙任何文字。
4. 外层根级 `manifest.json` 严格只有九个字段：`schemaVersion`、`code`、`defaultName`、`category`、`orientation`、`platform`、`targetPackageName`、`version`、`locales`。不增加任务编号、具体玩法键或报告内容。
5. 字段取值：
   * `schemaVersion=1`；
   * `code` 为小写字母、数字及连字符组成的有效标识，建议与游戏 slug 一致；
   * `version="1.0"`；
   * `orientation="LANDSCAPE"`；
   * `platform="cocos"`（允许值 `webview`、`cocos`、`unity`，由使用的游戏引擎决定；本项目固定 Cocos Creator 3.8.8，取 `cocos`）；
   * `targetPackageName="com.example.d25"`；
   * `category="CASINO"`；
   * `locales` 至少包含 `zh`、`en`，**结构为对象**，以语言键 `zh`/`en` 区分，每个语言是一个对象，各含 `name` 和 `description`，文案与游戏实际内容一致，**语气与用词风格须与"设计方向"指定的命名风格一致**。
   Manifest 的中英文文案不等于要求游戏界面实现双语；界面默认英文。
6. 内外两层 ZIP 均不包含：原参考图、验收报告、校验清单、日志、缓存、临时文件、凭证、`.env`、签名私钥、keystore（`.jks`/`.keystore`/`.p12`）、证书（`.pem`/`.crt`）、APK/AAB、本机绝对路径。**打包前必须对两层包逐项扫描并确认无上述对象；测试签名材料只能保存在 ZIP 外。** 清理缓存时不得误删 `build/android/` 下必需的导出文件。
7. 不生成 AAB，不上传、不发布、不接入远端库存。

## 七、必须实际执行的验收

逐项执行，发现影响交付的问题后修复，并重跑受影响的检查：

1. 玩法逻辑：验证三个模式的规则、得分、胜负、结束条件、奖励与存档；测试调用真实生产逻辑，不能另写一套用于测试的简化游戏。补充：用固定 seed 复现同一结果，验证非法操作不改变状态、奖励不重复领取、重启后进度与领取状态恢复。
2. 界面操作：真实完成“启动→大厅→选择模式→游玩→结算→重开→返回大厅”，三个模式分别验证；逐一检查五个活动、商店、设置和退出。每一步留存可复核的截图证据，不能只凭源码中存在按钮就判定通过。

   **防止开局即结算的验收：** 若玩法包含玩家决策，对每个模式分别使用不会开局即合法结束的固定初始状态（固定 seed/固定开局），在 Android 上验证：开始后确实进入玩家决策阶段并等待玩家操作；非限时模式至少 30 秒不操作，不得自动行动或结算；随后执行不同合法操作，确认状态、资源与回合按真实规则推进，最终由合法结束条件进入结算。另行测试允许快速结算的例外情形，并保留连续录屏；仅有开始画面和结果截图不算通过。

3. 声画质量：实际观察动画，试听音频，检查字体、缺图、布局、遮挡和触控。不能只凭源码中存在动画或音频调用就判定通过。
4. 字体交付：确认三角色都引用工程内字体、工程内无库外字体、最终构建产物中按字节存在字体文件，且许可文件随工程交付。
5. Cocos 构建：使用最终源码执行公共脚本 `export`，确认场景与资源完整，并真实生成对应 Android 导出。
6. Android 构建：在最终组装的完整工程布局下，执行公共脚本 `build --clean`，由其调用工程自带 Gradle Wrapper 实际运行 Release 构建，并核对 `applicationId`、`versionCode=1`、`versionName=1.0`、`minSdkVersion=23`、`compileSdkVersion=36`、`targetSdkVersion=36`、方向与权限集合（必须恰好为 `INTERNET` / `ACCESS_NETWORK_STATE` / `ACCESS_WIFI_STATE`，不得出现 `com.android.vending.BILLING`；公共脚本会对产物做 `aapt2 dump badging` 终检并在不满足时报错）。验收 APK 保存在 ZIP 外（`evidence/acceptance.apk`），并把 badging 摘要（包名/版本、compile/target/min、权限集合）记入 `evidence/test-results/`。
7. Android 运行：在真实设备或模拟器（优先 `Pixel_10`）安装最终构建的 APK，验证冷启动、主要玩法、返回、后台恢复、存档和音量设置；**截图必须来自该模拟器/真机的真实运行画面**；记录设备环境及实际覆盖范围。
8. 一致性：核对包名、版本、方向、名称、图标、最终源码、Android 导出和截图来自同一最终版本。核对 `bundle.zip` 中的源工程、原生文件与 Android 导出之间的引用和绑定。修改工程后，重新生成受影响的导出、截图、工程包和证据。
9. 两层解压复验：将待交付外层 ZIP 解压到全新目录，从其中取出 `bundle.zip`，执行公共脚本 `verify-bundle --rebuild`；同时从该交付工程重新打开 Cocos，并检查融合脚本所需输入结构与路径。不得依赖原工作目录中的资源或导出，不能只证明制作目录能构建。
10. 包结构与校验：检查内外两层 ZIP 内容、五张图片尺寸（`1024×500`）、Icon 尺寸（`1024×1024`）、Manifest 字段与值、工程完整性及必需文件。`native/engine/android/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/ic_launcher.png` 必须与 `icon.png` 同源等比缩放（48/72/96/144/192），APK 内对应尺寸资源同源；若含「icon 品类元素」小节，还须生成 `casino-icon.json`（含 `label`：文字/位置/字高/对比度）与 48/96 缩略图。生成 SHA-256 校验清单，覆盖外层 ZIP、内层 `bundle.zip` 和交付文件，并明确文件所属层级。
11. **设计一致性自查：** 对照"设计方向"块逐项核对 `design-identity.json` 与实际工程（布局 7 区块落位、必现特征与禁止形态、配色、字体三角色、成长系统派生、商店版式与 icon 构图）；确认游戏名、模式名、活动名均未命中"历史产出摘要"的禁止清单（核心词与精确名）（按完整禁止清单文件逐项核对）；icon 的「玩法名称标签」按「icon 品类元素」小节取值，不属于游戏名；把核对结果记入 `reports/02` 与 `test-results/`。若有「商店图品类元素」小节：逐张核对 `store-posters.json`（v3）与实际图片——五张构图配方依次对应且互不相同、截图 UI 布局/模式名/按钮/数值与源截图一致（read-back）、`headline`/`tagline` 逐字、`extraText` 仅 ≤2 词环境字、`heroKinds` 同时含金币与筹码且 ≥`min_kinds` 类、玩法专属元素 ≥`game_motif_min_posters` 张、`goldShare` 与暖金重算一致、`character` 与画面一致（成年女性、无性暗示）、`categoryFirstRead=true`、final 是 raw 的纯裁切缩放（重算 MAE ≤3）、合规四项全为 false；并给出 256×125 缩略图测试结论，结果记入 `reports/02`。所有任务（含非 CASINO）都必须核对 `store-posters.json` 的五张源截图不同、标题/短句逐字、无额外营销文字。若「icon 品类元素」小节：逐项核对 `icon.png` 与 `casino-icon.json`——构图与分配一致、成年女性角色按构图表达、≥3 类品类元素且本玩法专属进入主视觉、金色占比、可读性（48/96 缩略图）、玩法名称标签（文字与"设计方向"逐字一致、底部居中、96 缩略图可辨）、禁止项全为 false；并确认五档 mipmap 与 APK 内图标同源。结果记入 `reports/02` 与 `casino-icon.json`。

### 证据产物（固定路径与文件名）

在外层 ZIP **之外**、统一放在 `/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/`。目录结构与固定文件名如下（不得改名、不得放入 ZIP）：

```
evidence/
├── reports/
│   ├── 01-gameplay-and-state.md                # 玩法与状态
│   ├── 02-ui-art-animation-audio.md            # 界面、美术、动画与音频
│   ├── 03-cocos-android-build-runtime.md       # Cocos、Android 构建运行与融合输入兼容
│   └── 04-delivery-structure-and-verification.md# 交付结构、一致性与两层解压复验
├── production-evidence-manifest.json           # 生产证据 Manifest（含公共脚本版本与 SHA-256）
├── environment.md                              # 构建环境说明（Cocos/JDK/SDK/NDK/Gradle/AVD 版本与设备信息）
├── material-sources.md                         # 素材来源说明（见第四节生图约定）
├── design-identity.json                        # 设计身份（见 §2.6，机器可读，字段见下）
├── store-posters.json                          # 所有任务：整张一次生图证据（schemaVersion 3）
├── store-posters/                              # 所有任务：raw/NN.png + NN-prompt.txt（仅证据，不进 ZIP）
├── casino-icon.json                            # 仅当设计方向含「icon 品类元素」时生成（schemaVersion 1）
├── icon-thumbnails/                            # 仅当设计方向含「icon 品类元素」时生成；48.png / 96.png
├── production-result.json                      # 机器可读状态（见下，必须生成）
├── build-logs/                                 # 脱敏后的构建/导出/复验日志
├── test-results/                               # 逻辑测试与运行测试结果
├── runtime/                                    # 真机/模拟器运行证据（截图、录屏）
├── acceptance.apk                              # 验收 APK（ZIP 外）
└── SHA256SUMS
```

四份报告每项必须明确标记“通过 / 失败 / 未执行”，并绑定任务编号与最终文件哈希；区分内部生产目录验证、最终组装布局验证、两层解压复验，不能复用旧版本或旧布局证据冒充最终验证。

`design-identity.json` 必须为合法 JSON，字段固定如下（id 一律使用"设计方向"块中的 id；`color` 用 `#RRGGBB`）：

```json
{
  "schemaVersion": 1,
  "taskId": "blackjackdm2hxmiq5b1n",
  "gameId": "<注册表游戏 id>",
  "names": {"en": "<最终英文名>", "zh": "<最终中文名>"},
  "theme": {"id": "<题材 id>", "family": "<题材 family>"},
  "layout": {"id": "<布局原型 id>", "applications": {"start": "…", "modes": "…", "shop": "…", "activities": "…", "settings": "…", "progress": "…", "exit": "…"} },
  "artStyle": {"id": "<风格 id>", "howApplied": "…"},
  "palette": {"id": "<配色 id>", "colors": ["#RRGGBB", "#RRGGBB", "#RRGGBB"]},
  "fontTrio": {"id": "<字体组 id>", "families": {"headings": "…", "numerals": "…", "body": "…"} },
  "namingStyle": {"id": "<命名风格 id>"},
  "progression": {"id": "<成长系统 id>", "howApplied": "…"},
  "storePresentation": {"id": "<商店呈现 id>", "poster": "<海报 id>", "icon": "<icon id>"},
  "modeNames": ["…", "…", "…"],
  "activityNames": ["…", "…", "…", "…", "…"],
  "promptFragmentsUsed": {"style": true, "palette": true},
  "differentiationNotes": "…"
}
```

`store-posters.json` 为**所有任务**必填（五张商店图都采用整张一次生图）；`posters` 固定 5 项，路径一律相对任务目录且不得写入绝对路径。CASINO 另填 `heroKinds` / `gameMotifs` / `goldShare` / `character`；其他类别省略这四项：

```json
{
  "schemaVersion": 3,
  "mode": "full-poster",
  "taskId": "<任务编号>",
  "gameId": "<注册表游戏 id>",
  "category": "<类别>",
  "model": "openrouter/openai/gpt-5.4-image-2",
  "canvas": {"generated": [1600, 784], "final": [1024, 500]},
  "posters": [
    {
      "file": "delivery-staging/screenshots/01.png",
      "raw": "evidence/store-posters/raw/01.png",
      "prompt": "evidence/store-posters/01-prompt.txt",
      "composition": "split-half",
      "sourceScreenshot": "evidence/runtime/05-cards-seen.png",
      "sourceSha256": "<源截图 SHA-256>",
      "referenceImages": ["evidence/runtime/05-cards-seen.png"],
      "generatedSize": [1600, 784],
      "headline": "<逐字标题>",
      "tagline": "<逐字短句>",
      "textVerification": "read-back",
      "screenshotVerification": "read-back",
      "screenshotNotes": "<UI 布局/模式名/按钮/数值核对结论>",
      "extraText": ["<≤2 词的环境道具字；没有则空数组>"],
      "thumbnailCheck": "<256×125 结论>",
      "categoryFirstRead": true,
      "heroKinds": ["金币", "筹码", "扑克牌扇面"],
      "gameMotifs": ["三张牌扇形（如三条 A）"],
      "goldShare": 0.30,
      "character": {
        "present": true,
        "role": "host",
        "notes": "adult female host, right foreground, paper-cut, no sexualization"
      }
    }
  ],
  "compliance": {
    "currencySymbols": false,
    "realMoneyCopy": false,
    "realBrands": false,
    "nonexistentGameplayProps": false
  }
}
```

- `file` 指向实际最终文件 `delivery-staging/screenshots/NN.png`；`raw` 是未经编辑的 1600×784 原图；`prompt` 是完整提示词文本。
- `sourceScreenshot` 与 `referenceImages` 必须一致；五张源截图必须不同。
- `character`：CASINO 必填；`present=false` 时 `role="none"` 并在 `notes` 说明未使用；`present=true` 时 `role` 取 `host|dealer|player`，`notes` 说明成年女性、位置、风格与无性暗示。`recommended_posters` 只是建议，未达到不判失败。
- `goldShare` 由检查器按整图暖金（色相 20°–63°、S≥0.30、V≥0.30）重算，自报值与重算差 ≤0.02；CASINO 阈值取 `accent.gold_share_min`。
- `extraText` 只登记标题/短句/截图 UI 之外的环境道具字，每项 ≤2 个单词、拼写正确、不含数字或承诺；没有则空数组。
- final 必须由 raw 居中裁到 `1024:500` 比例后 LANCZOS 缩放得到；检查器会重算并拒绝本地叠字/贴图。

`casino-icon.json` 仅在"设计方向"含「icon 品类元素」小节时生成，`iconComposition` 必须与"设计方向"的 `icon` 类型一致，`character.expression` 必须符合该构图的配方；`elements` 为去重后的非空字符串列表且 ≥`min_kinds`，`gameMotifs` 至少 `game_motif_min_icons` 项且逐项出现在本游戏 `store_motifs` 中；`label` 为底部玩法名称标签（`text` 必须逐字等于"设计方向"给定值，`zone` 为 `bottom-center`，`bbox` 为归一化 `[x, y, w, h]`，`spellingVerified` 固定 `read-back`，`forbidden.otherText` 必须为 false）；`goldShare` 由检查器按色相 35°–55° 重算（自报值差 ≤ 0.02）：

```json
{
  "schemaVersion": 2,
  "taskId": "<任务编号>",
  "gameId": "<注册表游戏 id>",
  "category": "CASINO",
  "iconComposition": "<character-portrait|object-closeup|emblem|scene-miniature>",
  "character": {"present": true, "gender": "female", "role": "dealer|player|host", "expression": "bust|hand|silhouette|miniature-figure"},
  "label": {"text": "<设计方向给定的玩法名称>", "zone": "bottom-center", "bbox": [0.0, 0.0, 0.0, 0.0], "capHeightRatio": 0.0, "contrastRatio": 0.0, "fontRole": "headings", "spellingVerified": "read-back"},
  "elements": ["playing-cards", "chips", "coins", "casino-light"],
  "gameMotifs": ["<本游戏 store_motifs 中的至少一项>"],
  "goldShare": 0.0,
  "readability": {"subjectShare": 0.0, "safeMargin": 0.0, "thumbnail48": "readable", "thumbnail96": "readable"},
  "forbidden": {
    "realMoney": false, "realCurrencySymbols": false, "realBrands": false,
    "nonexistentGameplayProps": false, "gameTitleOrTagline": false, "otherText": false, "realPerson": false,
    "sexualized": false, "minor": false, "religiousSymbols": false, "tobaccoAlcohol": false
  },
  "launcher": {"densities": ["mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"], "matchesIcon": true, "apkMatchesIcon": true},
  "notes": "…"
}
```

`production-result.json` 必须为合法 JSON，至少包含：

```json
{
  "taskId": "blackjackdm2hxmiq5b1n",
  "status": "success | partial | blocked",
  "zipPath": "<外层 ZIP 绝对路径或 null>",
  "packageName": "com.example.d25",
  "category": "CASINO",
  "orientation": "LANDSCAPE",
  "unverifiedItems": ["..."],
  "blockers": ["..."],
  "notes": "..."
}
```

## 八、完成判定与回复

* 主要流程无崩溃、无黑屏、无明显卡死，三个模式和五个活动真实可用，字体交付链完整，Android 构建运行与两层解压复验通过后，才能放入正式输出目录（`/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/blackjackdm2hxmiq5b1n.zip`）并称为成功交付。
* 不影响功能与产物正确性的轻微视觉问题可以如实登记；核心玩法缺失、假按钮、缺音频、导出不完整、工程引用失效、构建失败、字体缺失、签名材料泄露或必要验证未执行，都不能以“后续优化”为由宣称完成。
* 缺少工具、设备或权限时，继续完成不受影响的工作，将结果保留为待验收候选，明确阻塞项和恢复步骤（并写入 `evidence/production-result.json`）。
* 必须生成 `/Users/openclaw/workspace/pi/output/26-10-22/blackjackdm2hxmiq5b1n/evidence/production-result.json`。
* 最后简洁说明：外层 ZIP 绝对路径、证据目录、游戏与包名、三个模式及五个活动概要、`bundle.zip` 的工程布局与 Gradle 入口、实际验证结果、未验证项和已知问题。不要用“应该能运行”代替实际证据。
