# D20 池审阅表（P3.4 检查点）

生成命令：`pi_factory.design.audit_pools(...)`（历史 = seeds + state，字体 = 池内全部已安装家族）。

每玩法 20 题材；每题材 8 风格 + 8 配色 + 3 字体组 + 2 成长系统 + 3 商店呈现。
覆盖目标：常规 8–12（竖屏 9–12 提示更严），小众 4–7 且每轴 ≤3 个——这两项由 `audit` 硬校验。
成长系统 5–9、商店呈现 4–6：**目标，未达成，见 D20-C**（`audit` 不检查这两轴；实测分布见
`reports/D20-evidence/non-core-distribution.json`：每个玩法成长系统最大占比 20–34%，
商店呈现用到 11–12 个、最大占比 14–20%）。

## 总览

| 玩法 | 方向 | L | 题材数 | 风格覆盖 | 配色覆盖 | 上界 | 实测 | 警告 |
|---|---|---|---|---|---|---|---|---|
| blackjack | landscape | 10 | 20 | 5–12 | 5–12 | 146 | 120 | 0 |
| slots | landscape | 10 | 20 | 4–11 | 5–11 | 147 | 125 | 0 |
| teen-patti | landscape | 10 | 20 | 5–12 | 5–12 | 145 | 119 | 0 |
| gold-miner | landscape | 10 | 20 | 5–11 | 5–12 | 145 | 118 | 0 |
| ludo | landscape | 10 | 20 | 5–12 | 5–12 | 145 | 120 | 0 |
| gomoku | landscape | 10 | 20 | 6–11 | 5–12 | 146 | 121 | 0 |
| puzzle | portrait | 9 | 20 | 5–11 | 10–10 | 134 | 117 | 0 |

## blackjack（landscape，L=10）

| 题材 id | label | family | art_styles（按贴合度排序） | palettes | font_trios | progressions | store_presentations |
|---|---|---|---|---|---|---|---|
| `neon-casino` | 赛博赌城 | `neon-urban` | glass-neon, silhouette-duotone, painterly-cinematic, low-poly-stylized, pixel-craft, blueprint-line, comic-halftone, art-deco-print | neon-violet-cyan, aurora-teal-violet, dark-wine, crimson-slate, cobalt-peach, cold-silver, midnight-marigold, plum-sand | t1, t9, t18 | season-rank, collection-album | sp1, sp3, sp9 |
| `cruise-casino` | 海上赌船 | `ocean` | retro-print-poster, painterly-cinematic, clay-toy, art-deco-print, watercolor-wash, glass-neon, paper-cut-layers, storybook-handdrawn | dark-wine, warm-amber, sunset-coral, cobalt-peach, glacier-white-cyan, copper-teal, emerald-ink, moss-ivory | t13, t14, t2 | collection-album, expedition-map | sp5, sp6, sp2 |
| `oriental-gate` | 东方牌楼 | `oriental` | oriental-ink, painterly-cinematic, silhouette-duotone, art-deco-print, stained-glass, watercolor-wash, paper-cut-layers, comic-halftone | dark-wine, warm-amber, emerald-ink, crimson-slate, plum-sand, moss-ivory, cobalt-peach, sunset-coral | t19, t13, t7 | collection-album, story-chapters | sp12, sp5, sp8 |
| `west-saloon` | 西部酒馆 | `west` | retro-print-poster, painterly-cinematic, silhouette-duotone, comic-halftone, watercolor-wash, paper-cut-layers, steampunk-clockwork, art-deco-print | dune-ochre, sunset-coral, dark-wine, copper-teal, moss-ivory, crimson-slate, midnight-marigold, plum-sand | t15, t2, t10 | season-rank, collection-album | sp3, sp10, sp2 |
| `deco-nightclub` | 装饰艺术夜总会 | `deco` | retro-print-poster, glass-neon, silhouette-duotone, art-deco-print, low-poly-stylized, stained-glass, blueprint-line, steampunk-clockwork | dark-wine, warm-amber, aurora-teal-violet, neon-violet-cyan, rose-rouge, cold-silver, sunset-coral, glacier-white-cyan | t18, t20, t13 | collection-album, wardrobe | sp5, sp2, sp6 |
| `gothic-manor` | 古堡庄园赌场 | `gothic` | painterly-cinematic, silhouette-duotone, steampunk-clockwork, stained-glass, comic-halftone, blueprint-line, paper-cut-layers, oriental-ink | dark-wine, cold-silver, emerald-ink, plum-sand, copper-teal, crimson-slate, dune-ochre, glacier-white-cyan | t13, t20, t7 | story-chapters, collection-album | sp6, sp4, sp11 |
| `riviera-yacht-club` | 蔚蓝游艇俱乐部 | `riviera` | painterly-cinematic, art-deco-print, retro-print-poster, low-poly-stylized, watercolor-wash, clay-toy, storybook-handdrawn, stained-glass | cobalt-peach, glacier-white-cyan, midnight-marigold, copper-teal, plum-sand, aurora-teal-violet, sunset-coral, moss-ivory | t14, t13, t2 | collection-album, wardrobe | sp5, sp1, sp8 |
| `speakeasy-jazz` | 禁酒令爵士地下酒吧 | `speakeasy` | art-deco-print, comic-halftone, retro-print-poster, glass-neon, watercolor-wash, paper-cut-layers, steampunk-clockwork, blueprint-line | dark-wine, plum-sand, copper-teal, midnight-marigold, warm-amber, crimson-slate, cold-silver, dune-ochre | t18, t13, t14 | story-chapters, wardrobe | sp6, sp5, sp11 |
| `monte-carlo-grand` | 蒙特卡洛大赌场 | `belle-epoque` | art-deco-print, retro-print-poster, stained-glass, watercolor-wash, comic-halftone, clay-toy, steampunk-clockwork, blueprint-line | warm-amber, plum-sand, midnight-marigold, rose-rouge, glacier-white-cyan, emerald-ink, sunset-coral, dune-ochre | t13, t18, t20 | collection-album, season-rank | sp5, sp2, sp8 |
| `macau-dragon-hall` | 澳门金龙厅 | `macau-lux` | oriental-ink, glass-neon, retro-print-poster, low-poly-stylized, pixel-craft, stained-glass, steampunk-clockwork, blueprint-line | warm-amber, crimson-slate, emerald-ink, rose-rouge, cobalt-peach, cold-silver, glacier-white-cyan, dune-ochre | t19, t13, t18 | season-rank, collection-album | sp12, sp5, sp3 |
| `cyber-arcology` | 赛博穹顶赌城 | `cyber-arcology` | glass-neon, low-poly-stylized, blueprint-line, pixel-craft, silhouette-duotone, comic-halftone, steampunk-clockwork, clay-toy | neon-violet-cyan, aurora-teal-violet, cold-silver, midnight-marigold, cobalt-peach, crimson-slate, glacier-white-cyan, dark-wine | t1, t9, t3 | season-rank, city-builder | sp1, sp3, sp9 |
| `orient-express-car` | 东方快车牌桌车厢 | `rail-luxe` | art-deco-print, painterly-cinematic, steampunk-clockwork, retro-print-poster, stained-glass, watercolor-wash, glass-neon, blueprint-line | dark-wine, copper-teal, midnight-marigold, plum-sand, emerald-ink, cold-silver, dune-ochre, glacier-white-cyan | t13, t18, t20 | story-chapters, expedition-map | sp6, sp10, sp5 |
| `havana-cigar-lounge` | 哈瓦那雪茄廊 | `caribbean-retro` | retro-print-poster, silhouette-duotone, comic-halftone, watercolor-wash, clay-toy, paper-cut-layers, glass-neon, steampunk-clockwork | warm-amber, copper-teal, sunset-coral, moss-ivory, dune-ochre, cobalt-peach, rose-rouge, cold-silver | t14, t2, t18 | collection-album, story-chapters | sp6, sp3, sp7 |
| `vegas-atomic-strip` | 原子时代拉斯维加斯 | `atomic-vegas` | retro-print-poster, low-poly-stylized, comic-halftone, glass-neon, clay-toy, pixel-craft, steampunk-clockwork, blueprint-line | sunset-coral, cobalt-peach, midnight-marigold, warm-amber, crimson-slate, neon-violet-cyan, dune-ochre, rose-rouge | t2, t10, t18 | season-rank, story-chapters | sp10, sp1, sp3 |
| `alpine-chalet-casino` | 阿尔卑斯雪山牌屋 | `alpine` | painterly-cinematic, watercolor-wash, storybook-handdrawn, low-poly-stylized, paper-cut-layers, clay-toy, silhouette-duotone, stained-glass | glacier-white-cyan, cold-silver, moss-ivory, warm-amber, emerald-ink, plum-sand, cobalt-peach, copper-teal | t13, t5, t14 | collection-album, city-builder | sp6, sp4, sp8 |
| `moonbase-casino` | 月面赌场 | `lunar` | glass-neon, low-poly-stylized, blueprint-line, pixel-craft, silhouette-duotone, painterly-cinematic, comic-halftone, clay-toy | midnight-marigold, cold-silver, aurora-teal-violet, glacier-white-cyan, neon-violet-cyan, cobalt-peach, crimson-slate, moss-ivory | t3, t12, t1 | season-rank, city-builder | sp1, sp10, sp9 |
| `mayan-gold-temple` | 玛雅黄金神殿 | `mesoamerican` | painterly-cinematic, paper-cut-layers, stained-glass, low-poly-stylized, clay-toy, comic-halftone, storybook-handdrawn, oriental-ink | emerald-ink, warm-amber, moss-ivory, dune-ochre, copper-teal, crimson-slate, dark-wine, sunset-coral | t13, t10, t2 | expedition-map, collection-album | sp6, sp4, sp10 |
| `safari-lodge` | 草原狩猎小屋 | `savanna` | painterly-cinematic, watercolor-wash, paper-cut-layers, retro-print-poster, storybook-handdrawn, silhouette-duotone, clay-toy, low-poly-stylized | dune-ochre, moss-ivory, sunset-coral, copper-teal, warm-amber, emerald-ink, plum-sand, crimson-slate | t15, t14, t2 | expedition-map, collection-album | sp10, sp6, sp4 |
| `venice-masquerade` | 威尼斯假面舞会 | `venetian` | art-deco-print, watercolor-wash, stained-glass, clay-toy, paper-cut-layers, storybook-handdrawn, oriental-ink, glass-neon | plum-sand, midnight-marigold, rose-rouge, cobalt-peach, emerald-ink, glacier-white-cyan, moss-ivory, sunset-coral | t14, t18, t13 | wardrobe, story-chapters | sp5, sp8, sp1 |
| `clockwork-parlor` | 发条机械牌室 | `clockwork` | steampunk-clockwork, blueprint-line, painterly-cinematic, low-poly-stylized, art-deco-print, silhouette-duotone, stained-glass, paper-cut-layers | copper-teal, warm-amber, cold-silver, midnight-marigold, moss-ivory, dark-wine, dune-ochre, emerald-ink | t20, t7, t18 | story-chapters, collection-album | sp6, sp12, sp11 |

**容量**：theme=160 / style=146 / palette=146 → remaining=146，upper_bound（空历史）=146，measured=120，pair_union=248，warnings=0。

**风格覆盖**（n = 该风格出现在多少题材的兼容列表里）：

| 风格 | n | ｜ | 配色 | n |
|---|---|---|---|---|
| `painterly-cinematic` | 12 | ｜ | `warm-amber` | 12 |
| `storybook-handdrawn` | 6 | ｜ | `cold-silver` | 11 |
| `steampunk-clockwork` | 11 | ｜ | `neon-violet-cyan` | 5 |
| `oriental-ink` | 5 | ｜ | `emerald-ink` | 11 |
| `retro-print-poster` | 11 | ｜ | `sunset-coral` | 11 |
| `clay-toy` | 11 | ｜ | `glacier-white-cyan` | 11 |
| `silhouette-duotone` | 11 | ｜ | `rose-rouge` | 6 |
| `glass-neon` | 11 | ｜ | `dark-wine` | 11 |
| `low-poly-stylized` | 11 | ｜ | `dune-ochre` | 11 |
| `pixel-craft` | 5 | ｜ | `aurora-teal-violet` | 5 |
| `art-deco-print` | 11 | ｜ | `copper-teal` | 11 |
| `watercolor-wash` | 11 | ｜ | `plum-sand` | 11 |
| `stained-glass` | 11 | ｜ | `midnight-marigold` | 11 |
| `paper-cut-layers` | 11 | ｜ | `moss-ivory` | 11 |
| `comic-halftone` | 11 | ｜ | `crimson-slate` | 11 |
| `blueprint-line` | 11 | ｜ | `cobalt-peach` | 11 |

**成长系统覆盖**：`city-builder`=3，`collection-album`=14，`expedition-map`=4，`season-rank`=7，`story-chapters`=8，`wardrobe`=4

**商店呈现覆盖**：`sp1`=6，`sp2`=4，`sp3`=6，`sp4`=4，`sp5`=9，`sp6`=10，`sp7`=1，`sp8`=5，`sp9`=3，`sp10`=6，`sp11`=3，`sp12`=3

## slots（landscape，L=10）

| 题材 id | label | family | art_styles（按贴合度排序） | palettes | font_trios | progressions | store_presentations |
|---|---|---|---|---|---|---|---|
| `star-colony` | 星际殖民 | `space` | glass-neon, painterly-cinematic, silhouette-duotone, low-poly-stylized, blueprint-line, pixel-craft, comic-halftone, steampunk-clockwork | aurora-teal-violet, neon-violet-cyan, cold-silver, midnight-marigold, cobalt-peach, crimson-slate, glacier-white-cyan, dune-ochre | t3, t12, t20 | city-builder, expedition-map | sp3, sp10, sp1 |
| `deep-treasure` | 深海秘宝 | `ocean` | painterly-cinematic, glass-neon, clay-toy, low-poly-stylized, stained-glass, watercolor-wash, blueprint-line, steampunk-clockwork | glacier-white-cyan, emerald-ink, aurora-teal-violet, cobalt-peach, copper-teal, moss-ivory, sunset-coral, dune-ochre | t4, t3, t20 | collection-album, expedition-map | sp6, sp12, sp8 |
| `candy-factory` | 糖果工厂 | `candy` | clay-toy, storybook-handdrawn, painterly-cinematic, pixel-craft, comic-halftone, watercolor-wash, retro-print-poster, steampunk-clockwork | sunset-coral, rose-rouge, warm-amber, cobalt-peach, plum-sand, moss-ivory, midnight-marigold, dune-ochre | t5, t17, t8 | collection-album, city-builder | sp7, sp2, sp4 |
| `jungle-ruins` | 雨林遗迹 | `jungle` | painterly-cinematic, storybook-handdrawn, silhouette-duotone, paper-cut-layers, watercolor-wash, stained-glass, pixel-craft, retro-print-poster | emerald-ink, dune-ochre, warm-amber, moss-ivory, copper-teal, plum-sand, sunset-coral, crimson-slate | t6, t4, t13 | expedition-map, story-chapters | sp6, sp3, sp10 |
| `steam-airship` | 蒸汽飞艇 | `steam` | steampunk-clockwork, painterly-cinematic, retro-print-poster, blueprint-line, art-deco-print, low-poly-stylized, comic-halftone, silhouette-duotone | warm-amber, dune-ochre, cold-silver, copper-teal, midnight-marigold, plum-sand, moss-ivory, crimson-slate | t20, t2, t13 | city-builder, expedition-map | sp10, sp5, sp2 |
| `volcano-treasure` | 火山宝藏 | `volcanic` | painterly-cinematic, silhouette-duotone, glass-neon, comic-halftone, pixel-craft, paper-cut-layers, steampunk-clockwork, retro-print-poster | sunset-coral, dark-wine, warm-amber, crimson-slate, midnight-marigold, copper-teal, cobalt-peach, dune-ochre | t1, t7, t11 | expedition-map, collection-album | sp3, sp6, sp9 |
| `pharaoh-pyramid` | 法老金字塔 | `pharaonic` | painterly-cinematic, paper-cut-layers, low-poly-stylized, art-deco-print, comic-halftone, clay-toy, stained-glass, retro-print-poster | warm-amber, dune-ochre, midnight-marigold, copper-teal, crimson-slate, emerald-ink, sunset-coral, cold-silver | t13, t10, t2 | collection-album, expedition-map | sp6, sp5, sp4 |
| `norse-valhalla` | 北欧英灵殿 | `norse` | painterly-cinematic, silhouette-duotone, comic-halftone, low-poly-stylized, stained-glass, steampunk-clockwork, art-deco-print, retro-print-poster | cold-silver, glacier-white-cyan, crimson-slate, midnight-marigold, copper-teal, dark-wine, aurora-teal-violet, moss-ivory | t13, t7, t10 | season-rank, expedition-map | sp10, sp6, sp4 |
| `olympus-temple` | 奥林匹斯神殿 | `olympian` | art-deco-print, stained-glass, low-poly-stylized, watercolor-wash, clay-toy, blueprint-line, retro-print-poster, glass-neon | glacier-white-cyan, warm-amber, cobalt-peach, midnight-marigold, plum-sand, cold-silver, aurora-teal-violet, dune-ochre | t13, t20, t18 | collection-album, story-chapters | sp5, sp8, sp2 |
| `celtic-faerie-ring` | 凯尔特仙环 | `celtic` | watercolor-wash, storybook-handdrawn, paper-cut-layers, stained-glass, silhouette-duotone, clay-toy, steampunk-clockwork, pixel-craft | moss-ivory, emerald-ink, plum-sand, aurora-teal-violet, glacier-white-cyan, warm-amber, cobalt-peach, sunset-coral | t17, t14, t5 | collection-album, story-chapters | sp6, sp8, sp4 |
| `lucky-koi-pond` | 锦鲤福池 | `koi-fortune` | oriental-ink, painterly-cinematic, watercolor-wash, paper-cut-layers, clay-toy, stained-glass, art-deco-print, storybook-handdrawn | rose-rouge, crimson-slate, sunset-coral, warm-amber, emerald-ink, plum-sand, cobalt-peach, glacier-white-cyan | t19, t13, t5 | collection-album, wardrobe | sp12, sp5, sp8 |
| `retro-fruit-stand` | 复古水果摊 | `retro-fruit` | retro-print-poster, clay-toy, comic-halftone, pixel-craft, storybook-handdrawn, art-deco-print, paper-cut-layers, low-poly-stylized | sunset-coral, warm-amber, cobalt-peach, rose-rouge, crimson-slate, moss-ivory, dune-ochre, emerald-ink | t2, t5, t8 | collection-album, season-rank | sp7, sp2, sp3 |
| `dragon-pearl-sea` | 龙珠东海 | `dragon-sea` | oriental-ink, painterly-cinematic, stained-glass, glass-neon, watercolor-wash, silhouette-duotone, paper-cut-layers, art-deco-print | emerald-ink, cobalt-peach, midnight-marigold, copper-teal, aurora-teal-violet, crimson-slate, glacier-white-cyan, cold-silver | t19, t13, t10 | expedition-map, collection-album | sp6, sp12, sp10 |
| `buffalo-plains` | 野牛大平原 | `prairie` | painterly-cinematic, retro-print-poster, watercolor-wash, paper-cut-layers, silhouette-duotone, storybook-handdrawn, low-poly-stylized, clay-toy | dune-ochre, moss-ivory, sunset-coral, copper-teal, warm-amber, crimson-slate, plum-sand, emerald-ink | t15, t2, t14 | expedition-map, collection-album | sp10, sp4, sp6 |
| `midnight-carnival` | 暗夜马戏团 | `carnival` | art-deco-print, silhouette-duotone, comic-halftone, glass-neon, clay-toy, steampunk-clockwork, retro-print-poster, pixel-craft | dark-wine, plum-sand, midnight-marigold, neon-violet-cyan, rose-rouge, cold-silver, copper-teal, sunset-coral | t18, t14, t2 | season-rank, wardrobe | sp1, sp3, sp9 |
| `samurai-castle` | 武士天守阁 | `samurai` | oriental-ink, stained-glass, paper-cut-layers, art-deco-print, comic-halftone, watercolor-wash, glass-neon, pixel-craft | dark-wine, cold-silver, emerald-ink, neon-violet-cyan, rose-rouge, aurora-teal-violet, copper-teal, glacier-white-cyan | t19, t7, t13 | season-rank, story-chapters | sp3, sp12, sp10 |
| `alchemy-lab` | 炼金术工坊 | `alchemy` | steampunk-clockwork, blueprint-line, stained-glass, art-deco-print, silhouette-duotone, low-poly-stylized, comic-halftone, glass-neon | copper-teal, emerald-ink, plum-sand, moss-ivory, cold-silver, dark-wine, glacier-white-cyan, aurora-teal-violet | t20, t7, t18 | story-chapters, collection-album | sp6, sp11, sp2 |
| `mushroom-grove` | 蘑菇仙林 | `mushroom-forest` | storybook-handdrawn, watercolor-wash, clay-toy, paper-cut-layers, stained-glass, pixel-craft, oriental-ink, glass-neon | moss-ivory, plum-sand, emerald-ink, rose-rouge, cobalt-peach, aurora-teal-violet, sunset-coral, dune-ochre | t17, t5, t14 | collection-album, story-chapters | sp7, sp8, sp4 |
| `neon-heist` | 霓虹劫案 | `heist` | glass-neon, blueprint-line, silhouette-duotone, low-poly-stylized, comic-halftone, pixel-craft, art-deco-print, steampunk-clockwork | neon-violet-cyan, cold-silver, aurora-teal-violet, crimson-slate, midnight-marigold, dark-wine, cobalt-peach, glacier-white-cyan | t9, t1, t3 | season-rank, city-builder | sp1, sp9, sp3 |
| `aurora-tundra-lodge` | 极光雪原小屋 | `aurora-tundra` | watercolor-wash, glass-neon, low-poly-stylized, paper-cut-layers, clay-toy, steampunk-clockwork, pixel-craft, retro-print-poster | aurora-teal-violet, glacier-white-cyan, cold-silver, midnight-marigold, moss-ivory, plum-sand, warm-amber, neon-violet-cyan | t14, t5, t20 | expedition-map, collection-album | sp6, sp8, sp10 |

**容量**：theme=159 / style=146 / palette=146 → remaining=146，upper_bound（空历史）=147，measured=125，pair_union=252，warnings=0。

**风格覆盖**（n = 该风格出现在多少题材的兼容列表里）：

| 风格 | n | ｜ | 配色 | n |
|---|---|---|---|---|
| `painterly-cinematic` | 11 | ｜ | `warm-amber` | 11 |
| `storybook-handdrawn` | 7 | ｜ | `cold-silver` | 11 |
| `steampunk-clockwork` | 11 | ｜ | `neon-violet-cyan` | 5 |
| `oriental-ink` | 4 | ｜ | `emerald-ink` | 11 |
| `retro-print-poster` | 11 | ｜ | `sunset-coral` | 11 |
| `clay-toy` | 11 | ｜ | `glacier-white-cyan` | 11 |
| `silhouette-duotone` | 11 | ｜ | `rose-rouge` | 6 |
| `glass-neon` | 11 | ｜ | `dark-wine` | 6 |
| `low-poly-stylized` | 11 | ｜ | `dune-ochre` | 11 |
| `pixel-craft` | 11 | ｜ | `aurora-teal-violet` | 11 |
| `art-deco-print` | 11 | ｜ | `copper-teal` | 11 |
| `watercolor-wash` | 11 | ｜ | `plum-sand` | 11 |
| `stained-glass` | 11 | ｜ | `midnight-marigold` | 11 |
| `paper-cut-layers` | 11 | ｜ | `moss-ivory` | 11 |
| `comic-halftone` | 11 | ｜ | `crimson-slate` | 11 |
| `blueprint-line` | 6 | ｜ | `cobalt-peach` | 11 |

**成长系统覆盖**：`city-builder`=4，`collection-album`=13，`expedition-map`=10，`season-rank`=5，`story-chapters`=6，`wardrobe`=2

**商店呈现覆盖**：`sp1`=3，`sp2`=5，`sp3`=7，`sp4`=6，`sp5`=4，`sp6`=10，`sp7`=3，`sp8`=6，`sp9`=3，`sp10`=8，`sp11`=1，`sp12`=4

## teen-patti（landscape，L=10）

| 题材 id | label | family | art_styles（按贴合度排序） | palettes | font_trios | progressions | store_presentations |
|---|---|---|---|---|---|---|---|
| `royal-chamber` | 宫廷内室 | `royal` | retro-print-poster, painterly-cinematic, storybook-handdrawn, art-deco-print, stained-glass, clay-toy, steampunk-clockwork, glass-neon | dark-wine, warm-amber, rose-rouge, emerald-ink, cold-silver, glacier-white-cyan, aurora-teal-violet, moss-ivory | t13, t14, t18 | collection-album, story-chapters | sp5, sp8, sp2 |
| `mumbai-neon` | 孟买霓虹 | `neon-urban` | glass-neon, painterly-cinematic, silhouette-duotone, comic-halftone, low-poly-stylized, pixel-craft, blueprint-line, retro-print-poster | neon-violet-cyan, sunset-coral, aurora-teal-violet, crimson-slate, cobalt-peach, midnight-marigold, plum-sand, cold-silver | t18, t1, t9 | season-rank, wardrobe | sp1, sp3, sp9 |
| `desert-caravan` | 沙漠商队 | `desert` | painterly-cinematic, silhouette-duotone, storybook-handdrawn, paper-cut-layers, watercolor-wash, comic-halftone, art-deco-print, retro-print-poster | dune-ochre, sunset-coral, warm-amber, copper-teal, moss-ivory, crimson-slate, plum-sand, midnight-marigold | t15, t13, t2 | expedition-map, story-chapters | sp10, sp6, sp4 |
| `spice-bazaar` | 香料集市 | `bazaar` | storybook-handdrawn, painterly-cinematic, clay-toy, paper-cut-layers, watercolor-wash, glass-neon, stained-glass, pixel-craft | sunset-coral, dune-ochre, rose-rouge, cobalt-peach, crimson-slate, midnight-marigold, emerald-ink, neon-violet-cyan | t8, t5, t17 | collection-album, city-builder | sp7, sp2, sp12 |
| `coast-resort` | 海岸度假 | `coast` | clay-toy, storybook-handdrawn, painterly-cinematic, paper-cut-layers, low-poly-stylized, watercolor-wash, comic-halftone, retro-print-poster | glacier-white-cyan, sunset-coral, aurora-teal-violet, cobalt-peach, moss-ivory, copper-teal, midnight-marigold, neon-violet-cyan | t5, t8, t14 | wardrobe, collection-album | sp7, sp2, sp6 |
| `gem-atelier` | 宝石工坊 | `artisanal` | painterly-cinematic, glass-neon, retro-print-poster, art-deco-print, stained-glass, blueprint-line, steampunk-clockwork, pixel-craft | emerald-ink, rose-rouge, warm-amber, copper-teal, dark-wine, aurora-teal-violet, neon-violet-cyan, moss-ivory | t14, t13, t18 | collection-album, wardrobe | sp11, sp8, sp5 |
| `rajasthan-palace` | 拉贾斯坦宫殿 | `rajput` | painterly-cinematic, art-deco-print, paper-cut-layers, stained-glass, low-poly-stylized, storybook-handdrawn, oriental-ink, pixel-craft | warm-amber, rose-rouge, copper-teal, dune-ochre, glacier-white-cyan, moss-ivory, dark-wine, neon-violet-cyan | t13, t18, t14 | collection-album, story-chapters | sp5, sp8, sp2 |
| `bollywood-studio` | 宝莱坞片场 | `bollywood` | art-deco-print, comic-halftone, retro-print-poster, low-poly-stylized, glass-neon, clay-toy, pixel-craft, steampunk-clockwork | sunset-coral, rose-rouge, neon-violet-cyan, crimson-slate, cobalt-peach, plum-sand, midnight-marigold, warm-amber | t18, t2, t10 | wardrobe, season-rank | sp1, sp9, sp3 |
| `diwali-night` | 排灯节之夜 | `diwali` | paper-cut-layers, low-poly-stylized, stained-glass, silhouette-duotone, glass-neon, pixel-craft, retro-print-poster, oriental-ink | midnight-marigold, warm-amber, crimson-slate, copper-teal, rose-rouge, dark-wine, neon-violet-cyan, aurora-teal-violet | t13, t18, t10 | collection-album, season-rank | sp5, sp10, sp4 |
| `holi-colors` | 洒红节广场 | `holi` | comic-halftone, watercolor-wash, clay-toy, storybook-handdrawn, pixel-craft, silhouette-duotone, glass-neon, retro-print-poster | rose-rouge, cobalt-peach, sunset-coral, crimson-slate, plum-sand, aurora-teal-violet, warm-amber, neon-violet-cyan | t2, t5, t8 | collection-album, season-rank | sp3, sp7, sp2 |
| `kerala-houseboat` | 喀拉拉水上船屋 | `backwater` | watercolor-wash, storybook-handdrawn, paper-cut-layers, clay-toy, low-poly-stylized, silhouette-duotone, stained-glass, oriental-ink | moss-ivory, emerald-ink, glacier-white-cyan, cobalt-peach, plum-sand, sunset-coral, copper-teal, warm-amber | t14, t5, t13 | collection-album, expedition-map | sp6, sp8, sp4 |
| `maharaja-express` | 王公列车 | `maharaja-rail` | art-deco-print, painterly-cinematic, retro-print-poster, steampunk-clockwork, silhouette-duotone, stained-glass, comic-halftone, blueprint-line | dark-wine, plum-sand, warm-amber, copper-teal, midnight-marigold, rose-rouge, emerald-ink, crimson-slate | t13, t18, t20 | story-chapters, expedition-map | sp6, sp10, sp5 |
| `bengal-tiger-reserve` | 孟加拉虎保护区 | `tiger-jungle` | painterly-cinematic, watercolor-wash, silhouette-duotone, paper-cut-layers, storybook-handdrawn, low-poly-stylized, comic-halftone, clay-toy | emerald-ink, moss-ivory, dune-ochre, copper-teal, sunset-coral, crimson-slate, warm-amber, plum-sand | t14, t15, t5 | expedition-map, collection-album | sp10, sp6, sp4 |
| `lotus-temple-court` | 莲花神庙 | `lotus-temple` | art-deco-print, stained-glass, watercolor-wash, low-poly-stylized, silhouette-duotone, clay-toy, oriental-ink, storybook-handdrawn | glacier-white-cyan, moss-ivory, warm-amber, plum-sand, rose-rouge, cobalt-peach, emerald-ink, midnight-marigold | t13, t18, t20 | collection-album, story-chapters | sp5, sp8, sp2 |
| `himalaya-monastery` | 喜马拉雅山寺 | `himalayan` | watercolor-wash, painterly-cinematic, paper-cut-layers, art-deco-print, stained-glass, silhouette-duotone, storybook-handdrawn, oriental-ink | glacier-white-cyan, cold-silver, crimson-slate, moss-ivory, copper-teal, midnight-marigold, plum-sand, emerald-ink | t19, t13, t20 | story-chapters, expedition-map | sp6, sp4, sp12 |
| `mughal-garden` | 莫卧儿花园 | `mughal` | art-deco-print, painterly-cinematic, paper-cut-layers, watercolor-wash, stained-glass, low-poly-stylized, clay-toy, comic-halftone | emerald-ink, moss-ivory, rose-rouge, warm-amber, glacier-white-cyan, dune-ochre, copper-teal, aurora-teal-violet | t13, t18, t14 | collection-album, story-chapters | sp5, sp2, sp8 |
| `cricket-night` | 板球之夜 | `cricket` | comic-halftone, low-poly-stylized, glass-neon, retro-print-poster, silhouette-duotone, painterly-cinematic, pixel-craft, blueprint-line | cobalt-peach, midnight-marigold, crimson-slate, neon-violet-cyan, cold-silver, aurora-teal-violet, sunset-coral, glacier-white-cyan | t10, t2, t6 | season-rank, collection-album | sp1, sp3, sp9 |
| `kite-rooftop` | 风筝节天台 | `kite-sky` | paper-cut-layers, watercolor-wash, comic-halftone, storybook-handdrawn, clay-toy, pixel-craft, glass-neon, retro-print-poster | cobalt-peach, sunset-coral, aurora-teal-violet, glacier-white-cyan, rose-rouge, plum-sand, emerald-ink, neon-violet-cyan | t5, t8, t2 | wardrobe, collection-album | sp7, sp2, sp3 |
| `future-bengaluru` | 未来班加罗尔 | `tech-city` | glass-neon, blueprint-line, low-poly-stylized, pixel-craft, comic-halftone, art-deco-print, silhouette-duotone, steampunk-clockwork | neon-violet-cyan, cobalt-peach, cold-silver, aurora-teal-violet, midnight-marigold, crimson-slate, plum-sand, glacier-white-cyan | t1, t3, t9 | season-rank, city-builder | sp1, sp3, sp9 |
| `peacock-court` | 孔雀庭院 | `peacock` | art-deco-print, stained-glass, watercolor-wash, paper-cut-layers, clay-toy, storybook-handdrawn, glass-neon, pixel-craft | cobalt-peach, emerald-ink, aurora-teal-violet, glacier-white-cyan, sunset-coral, neon-violet-cyan, copper-teal, moss-ivory | t18, t13, t14 | wardrobe, collection-album | sp5, sp8, sp2 |

**容量**：theme=155 / style=140 / palette=140 → remaining=140，upper_bound（空历史）=145，measured=119，pair_union=253，warnings=0。

**风格覆盖**（n = 该风格出现在多少题材的兼容列表里）：

| 风格 | n | ｜ | 配色 | n |
|---|---|---|---|---|
| `painterly-cinematic` | 12 | ｜ | `warm-amber` | 12 |
| `storybook-handdrawn` | 12 | ｜ | `cold-silver` | 5 |
| `steampunk-clockwork` | 5 | ｜ | `neon-violet-cyan` | 12 |
| `oriental-ink` | 5 | ｜ | `emerald-ink` | 11 |
| `retro-print-poster` | 11 | ｜ | `sunset-coral` | 11 |
| `clay-toy` | 11 | ｜ | `glacier-white-cyan` | 11 |
| `silhouette-duotone` | 11 | ｜ | `rose-rouge` | 11 |
| `glass-neon` | 11 | ｜ | `dark-wine` | 5 |
| `low-poly-stylized` | 11 | ｜ | `dune-ochre` | 5 |
| `pixel-craft` | 11 | ｜ | `aurora-teal-violet` | 11 |
| `art-deco-print` | 11 | ｜ | `copper-teal` | 11 |
| `watercolor-wash` | 11 | ｜ | `plum-sand` | 11 |
| `stained-glass` | 11 | ｜ | `midnight-marigold` | 11 |
| `paper-cut-layers` | 11 | ｜ | `moss-ivory` | 11 |
| `comic-halftone` | 11 | ｜ | `crimson-slate` | 11 |
| `blueprint-line` | 5 | ｜ | `cobalt-peach` | 11 |

**成长系统覆盖**：`city-builder`=2，`collection-album`=14，`expedition-map`=5，`season-rank`=6，`story-chapters`=7，`wardrobe`=6

**商店呈现覆盖**：`sp1`=4，`sp2`=9，`sp3`=6，`sp4`=5，`sp5`=8，`sp6`=6，`sp7`=4，`sp8`=7，`sp9`=4，`sp10`=4，`sp11`=1，`sp12`=2

## gold-miner（landscape，L=10）

| 题材 id | label | family | art_styles（按贴合度排序） | palettes | font_trios | progressions | store_presentations |
|---|---|---|---|---|---|---|---|
| `west-goldrush` | 西部淘金 | `west` | retro-print-poster, painterly-cinematic, silhouette-duotone, comic-halftone, watercolor-wash, paper-cut-layers, clay-toy, art-deco-print | dune-ochre, warm-amber, sunset-coral, copper-teal, moss-ivory, crimson-slate, midnight-marigold, plum-sand | t15, t2, t10 | expedition-map, city-builder | sp10, sp6, sp3 |
| `steam-mine-city` | 蒸汽矿城 | `steam` | steampunk-clockwork, painterly-cinematic, retro-print-poster, blueprint-line, low-poly-stylized, comic-halftone, art-deco-print, silhouette-duotone | warm-amber, cold-silver, dune-ochre, copper-teal, crimson-slate, midnight-marigold, plum-sand, dark-wine | t20, t2, t13 | city-builder, collection-album | sp10, sp12, sp5 |
| `core-expedition` | 地心探险 | `subterranean` | painterly-cinematic, glass-neon, silhouette-duotone, comic-halftone, blueprint-line, low-poly-stylized, stained-glass, pixel-craft | dark-wine, sunset-coral, neon-violet-cyan, crimson-slate, copper-teal, midnight-marigold, cold-silver, plum-sand | t7, t1, t12 | expedition-map, collection-album | sp6, sp3, sp1 |
| `polar-drilling` | 极地钻探 | `polar` | painterly-cinematic, glass-neon, silhouette-duotone, watercolor-wash, blueprint-line, stained-glass, retro-print-poster, art-deco-print | glacier-white-cyan, cold-silver, aurora-teal-violet, moss-ivory, cobalt-peach, copper-teal, plum-sand, warm-amber | t3, t12, t20 | expedition-map, city-builder | sp10, sp3, sp12 |
| `space-mining` | 太空采掘 | `space` | glass-neon, painterly-cinematic, steampunk-clockwork, blueprint-line, pixel-craft, low-poly-stylized, retro-print-poster, art-deco-print | aurora-teal-violet, cold-silver, neon-violet-cyan, crimson-slate, cobalt-peach, midnight-marigold, glacier-white-cyan, plum-sand | t3, t12, t1 | city-builder, expedition-map | sp3, sp9, sp10 |
| `jurassic-vein` | 侏罗纪矿脉 | `prehistoric` | painterly-cinematic, storybook-handdrawn, clay-toy, paper-cut-layers, low-poly-stylized, watercolor-wash, stained-glass, pixel-craft | emerald-ink, dune-ochre, warm-amber, moss-ivory, crimson-slate, copper-teal, cobalt-peach, dark-wine | t6, t8, t15 | collection-album, expedition-map | sp6, sp4, sp10 |
| `klondike-river` | 克朗代克淘金河 | `klondike` | retro-print-poster, silhouette-duotone, watercolor-wash, paper-cut-layers, storybook-handdrawn, pixel-craft, steampunk-clockwork, art-deco-print | cold-silver, dune-ochre, glacier-white-cyan, warm-amber, moss-ivory, plum-sand, sunset-coral, cobalt-peach | t15, t2, t14 | expedition-map, city-builder | sp10, sp6, sp4 |
| `dwarven-forge` | 矮人熔炉矿 | `dwarven` | steampunk-clockwork, low-poly-stylized, comic-halftone, stained-glass, clay-toy, glass-neon, blueprint-line, pixel-craft | copper-teal, warm-amber, crimson-slate, dune-ochre, emerald-ink, midnight-marigold, cold-silver, dark-wine | t20, t13, t7 | city-builder, collection-album | sp6, sp4, sp12 |
| `atlantis-seabed` | 亚特兰蒂斯海底矿 | `atlantis` | stained-glass, glass-neon, painterly-cinematic, low-poly-stylized, blueprint-line, paper-cut-layers, watercolor-wash, steampunk-clockwork | emerald-ink, cobalt-peach, aurora-teal-violet, glacier-white-cyan, copper-teal, midnight-marigold, plum-sand, cold-silver | t13, t20, t12 | collection-album, expedition-map | sp6, sp8, sp3 |
| `outback-opal` | 澳洲内陆蛋白石矿 | `outback` | painterly-cinematic, retro-print-poster, paper-cut-layers, silhouette-duotone, low-poly-stylized, watercolor-wash, comic-halftone, clay-toy | dune-ochre, sunset-coral, crimson-slate, aurora-teal-violet, warm-amber, emerald-ink, cobalt-peach, dark-wine | t15, t2, t10 | expedition-map, collection-album | sp10, sp4, sp3 |
| `sky-island-mine` | 浮空岛矿场 | `sky-isle` | glass-neon, paper-cut-layers, watercolor-wash, clay-toy, storybook-handdrawn, blueprint-line, oriental-ink, pixel-craft | glacier-white-cyan, aurora-teal-violet, cobalt-peach, cold-silver, plum-sand, moss-ivory, midnight-marigold, emerald-ink | t12, t3, t5 | city-builder, collection-album | sp8, sp10, sp4 |
| `inca-summit-vault` | 印加山巅金库 | `inca` | painterly-cinematic, paper-cut-layers, stained-glass, low-poly-stylized, clay-toy, watercolor-wash, oriental-ink, art-deco-print | warm-amber, moss-ivory, dune-ochre, copper-teal, emerald-ink, glacier-white-cyan, dark-wine, aurora-teal-violet | t13, t10, t2 | expedition-map, collection-album | sp6, sp4, sp10 |
| `haunted-shaft` | 幽灵废矿 | `haunted` | silhouette-duotone, glass-neon, comic-halftone, stained-glass, clay-toy, steampunk-clockwork, oriental-ink, pixel-craft | dark-wine, midnight-marigold, cold-silver, moss-ivory, plum-sand, emerald-ink, neon-violet-cyan, rose-rouge | t7, t18, t13 | story-chapters, collection-album | sp6, sp11, sp1 |
| `robot-excavation` | 机器人挖掘场 | `mecha-dig` | blueprint-line, low-poly-stylized, glass-neon, pixel-craft, comic-halftone, steampunk-clockwork, silhouette-duotone, art-deco-print | cold-silver, cobalt-peach, crimson-slate, midnight-marigold, aurora-teal-violet, neon-violet-cyan, copper-teal, glacier-white-cyan | t4, t1, t3 | city-builder, season-rank | sp1, sp3, sp9 |
| `toybox-treasure` | 玩具箱寻宝 | `toybox` | clay-toy, storybook-handdrawn, paper-cut-layers, pixel-craft, comic-halftone, watercolor-wash, glass-neon, steampunk-clockwork | cobalt-peach, sunset-coral, rose-rouge, warm-amber, plum-sand, moss-ivory, glacier-white-cyan, dune-ochre | t5, t17, t8 | collection-album, wardrobe | sp7, sp4, sp2 |
| `fae-gem-hollow` | 仙灵宝石洞 | `fae-gems` | stained-glass, watercolor-wash, paper-cut-layers, painterly-cinematic, storybook-handdrawn, clay-toy, glass-neon, oriental-ink | plum-sand, emerald-ink, aurora-teal-violet, moss-ivory, rose-rouge, cobalt-peach, warm-amber, glacier-white-cyan | t17, t14, t13 | collection-album, wardrobe | sp8, sp6, sp4 |
| `roman-quarry` | 罗马采石场 | `roman` | painterly-cinematic, art-deco-print, blueprint-line, low-poly-stylized, paper-cut-layers, stained-glass, comic-halftone, silhouette-duotone | moss-ivory, dune-ochre, warm-amber, cold-silver, crimson-slate, copper-teal, emerald-ink, dark-wine | t13, t20, t10 | city-builder, story-chapters | sp6, sp4, sp2 |
| `jinshan-cavern` | 金山宝窟 | `jinshan` | oriental-ink, paper-cut-layers, stained-glass, comic-halftone, clay-toy, watercolor-wash, art-deco-print, steampunk-clockwork | crimson-slate, warm-amber, dark-wine, emerald-ink, copper-teal, rose-rouge, dune-ochre, aurora-teal-violet | t19, t13, t10 | expedition-map, collection-album | sp12, sp5, sp6 |
| `cyber-datamine` | 赛博数据矿 | `cyber-datamine` | glass-neon, blueprint-line, pixel-craft, low-poly-stylized, comic-halftone, silhouette-duotone, art-deco-print, steampunk-clockwork | neon-violet-cyan, aurora-teal-violet, cold-silver, cobalt-peach, crimson-slate, midnight-marigold, glacier-white-cyan, dark-wine | t1, t3, t9 | city-builder, season-rank | sp1, sp9, sp3 |
| `castle-dungeon-vault` | 城堡地牢宝库 | `dungeon` | stained-glass, silhouette-duotone, steampunk-clockwork, blueprint-line, storybook-handdrawn, clay-toy, art-deco-print, pixel-craft | dark-wine, midnight-marigold, moss-ivory, emerald-ink, aurora-teal-violet, glacier-white-cyan, rose-rouge, dune-ochre | t13, t20, t18 | story-chapters, collection-album | sp6, sp4, sp11 |

**容量**：theme=159 / style=146 / palette=144 → remaining=144，upper_bound（空历史）=145，measured=118，pair_union=250，warnings=0。

**风格覆盖**（n = 该风格出现在多少题材的兼容列表里）：

| 风格 | n | ｜ | 配色 | n |
|---|---|---|---|---|
| `painterly-cinematic` | 11 | ｜ | `warm-amber` | 12 |
| `storybook-handdrawn` | 6 | ｜ | `cold-silver` | 12 |
| `steampunk-clockwork` | 11 | ｜ | `neon-violet-cyan` | 5 |
| `oriental-ink` | 5 | ｜ | `emerald-ink` | 11 |
| `retro-print-poster` | 6 | ｜ | `sunset-coral` | 5 |
| `clay-toy` | 11 | ｜ | `glacier-white-cyan` | 11 |
| `silhouette-duotone` | 11 | ｜ | `rose-rouge` | 5 |
| `glass-neon` | 11 | ｜ | `dark-wine` | 11 |
| `low-poly-stylized` | 11 | ｜ | `dune-ochre` | 11 |
| `pixel-craft` | 11 | ｜ | `aurora-teal-violet` | 11 |
| `art-deco-print` | 11 | ｜ | `copper-teal` | 11 |
| `watercolor-wash` | 11 | ｜ | `plum-sand` | 11 |
| `stained-glass` | 11 | ｜ | `midnight-marigold` | 11 |
| `paper-cut-layers` | 11 | ｜ | `moss-ivory` | 11 |
| `comic-halftone` | 11 | ｜ | `crimson-slate` | 11 |
| `blueprint-line` | 11 | ｜ | `cobalt-peach` | 11 |

**成长系统覆盖**：`city-builder`=10，`collection-album`=13，`expedition-map`=10，`season-rank`=2，`story-chapters`=3，`wardrobe`=2

**商店呈现覆盖**：`sp1`=4，`sp2`=2，`sp3`=8，`sp4`=10，`sp5`=2，`sp6`=12，`sp7`=1，`sp8`=3，`sp9`=3，`sp10`=9，`sp11`=2，`sp12`=4

## ludo（landscape，L=10）

| 题材 id | label | family | art_styles（按贴合度排序） | palettes | font_trios | progressions | store_presentations |
|---|---|---|---|---|---|---|---|
| `fairytale-kingdom` | 童话王国 | `fairytale` | storybook-handdrawn, clay-toy, painterly-cinematic, paper-cut-layers, watercolor-wash, stained-glass, comic-halftone, art-deco-print | rose-rouge, aurora-teal-violet, warm-amber, plum-sand, cobalt-peach, midnight-marigold, moss-ivory, crimson-slate | t17, t5, t8 | story-chapters, collection-album | sp4, sp8, sp6 |
| `pirate-route` | 海盗航路 | `pirate` | painterly-cinematic, retro-print-poster, silhouette-duotone, paper-cut-layers, glass-neon, steampunk-clockwork, art-deco-print, stained-glass | dark-wine, warm-amber, dune-ochre, copper-teal, crimson-slate, midnight-marigold, rose-rouge, aurora-teal-violet | t16, t2, t13 | expedition-map, collection-album | sp10, sp6, sp3 |
| `world-tour` | 环球旅行 | `travel` | storybook-handdrawn, clay-toy, painterly-cinematic, watercolor-wash, retro-print-poster, oriental-ink, art-deco-print, stained-glass | sunset-coral, glacier-white-cyan, aurora-teal-violet, moss-ivory, plum-sand, crimson-slate, dune-ochre, emerald-ink | t8, t5, t14 | collection-album, expedition-map | sp7, sp6, sp2 |
| `candy-board` | 糖果棋盘 | `candy` | clay-toy, storybook-handdrawn, painterly-cinematic, pixel-craft, comic-halftone, watercolor-wash, retro-print-poster, glass-neon | rose-rouge, sunset-coral, warm-amber, cobalt-peach, moss-ivory, plum-sand, midnight-marigold, crimson-slate | t5, t17, t8 | collection-album, wardrobe | sp2, sp7, sp4 |
| `zoo-tour` | 动物园环游 | `nature` | storybook-handdrawn, clay-toy, painterly-cinematic, paper-cut-layers, watercolor-wash, comic-halftone, pixel-craft, stained-glass | emerald-ink, warm-amber, glacier-white-cyan, moss-ivory, cobalt-peach, sunset-coral, plum-sand, midnight-marigold | t5, t17, t14 | collection-album, story-chapters | sp7, sp4, sp2 |
| `silk-road-post` | 丝路驿站 | `silkroad` | retro-print-poster, painterly-cinematic, storybook-handdrawn, art-deco-print, watercolor-wash, silhouette-duotone, pixel-craft, oriental-ink | dune-ochre, warm-amber, dark-wine, copper-teal, crimson-slate, midnight-marigold, rose-rouge, emerald-ink | t13, t15, t2 | expedition-map, city-builder | sp10, sp12, sp6 |
| `safari-rally` | 草原越野拉力 | `rally` | low-poly-stylized, painterly-cinematic, retro-print-poster, comic-halftone, paper-cut-layers, silhouette-duotone, glass-neon, steampunk-clockwork | sunset-coral, dune-ochre, crimson-slate, cobalt-peach, warm-amber, moss-ivory, copper-teal, emerald-ink | t6, t2, t10 | season-rank, collection-album | sp10, sp3, sp9 |
| `orbital-race` | 星际竞速 | `orbital-race` | glass-neon, low-poly-stylized, blueprint-line, pixel-craft, comic-halftone, silhouette-duotone, art-deco-print, stained-glass | aurora-teal-violet, neon-violet-cyan, cold-silver, cobalt-peach, midnight-marigold, crimson-slate, glacier-white-cyan, copper-teal | t1, t3, t12 | season-rank, city-builder | sp1, sp3, sp9 |
| `dino-park` | 恐龙乐园 | `dino-park` | clay-toy, storybook-handdrawn, low-poly-stylized, paper-cut-layers, comic-halftone, watercolor-wash, pixel-craft, retro-print-poster | emerald-ink, moss-ivory, sunset-coral, dune-ochre, warm-amber, midnight-marigold, glacier-white-cyan, aurora-teal-violet | t5, t8, t6 | collection-album, city-builder | sp7, sp4, sp2 |
| `coral-reef-trail` | 珊瑚礁冒险 | `reef` | glass-neon, watercolor-wash, low-poly-stylized, stained-glass, painterly-cinematic, clay-toy, paper-cut-layers, retro-print-poster | cobalt-peach, aurora-teal-violet, glacier-white-cyan, sunset-coral, emerald-ink, plum-sand, rose-rouge, moss-ivory | t5, t8, t14 | expedition-map, collection-album | sp6, sp8, sp3 |
| `sports-carnival` | 运动嘉年华 | `sports-day` | comic-halftone, low-poly-stylized, retro-print-poster, glass-neon, pixel-craft, silhouette-duotone, blueprint-line, art-deco-print | crimson-slate, sunset-coral, neon-violet-cyan, glacier-white-cyan, rose-rouge, copper-teal, dune-ochre, emerald-ink | t10, t2, t6 | season-rank, collection-album | sp1, sp3, sp9 |
| `farm-harvest` | 农场丰收 | `farmyard` | storybook-handdrawn, clay-toy, paper-cut-layers, watercolor-wash, painterly-cinematic, low-poly-stylized, retro-print-poster, pixel-craft | moss-ivory, dune-ochre, warm-amber, sunset-coral, emerald-ink, cobalt-peach, rose-rouge, plum-sand | t5, t17, t8 | city-builder, collection-album | sp7, sp4, sp2 |
| `toy-town` | 玩具小镇 | `toy-town` | clay-toy, storybook-handdrawn, pixel-craft, watercolor-wash, steampunk-clockwork, stained-glass, blueprint-line, retro-print-poster | cobalt-peach, rose-rouge, sunset-coral, warm-amber, plum-sand, glacier-white-cyan, copper-teal, dune-ochre | t5, t8, t17 | city-builder, wardrobe | sp7, sp2, sp4 |
| `ninja-dojo` | 忍者道场 | `ninja` | oriental-ink, silhouette-duotone, comic-halftone, storybook-handdrawn, painterly-cinematic, paper-cut-layers, low-poly-stylized, glass-neon | crimson-slate, midnight-marigold, moss-ivory, dark-wine, cold-silver, emerald-ink, plum-sand, warm-amber | t19, t7, t10 | season-rank, story-chapters | sp3, sp12, sp5 |
| `winter-wonderland` | 冬日仙境 | `winter-fest` | watercolor-wash, storybook-handdrawn, clay-toy, glass-neon, stained-glass, oriental-ink, silhouette-duotone, art-deco-print | glacier-white-cyan, cold-silver, aurora-teal-violet, cobalt-peach, plum-sand, moss-ivory, rose-rouge, copper-teal | t5, t8, t14 | collection-album, wardrobe | sp6, sp8, sp2 |
| `robot-factory` | 机器人工厂 | `robot-works` | blueprint-line, low-poly-stylized, glass-neon, pixel-craft, comic-halftone, steampunk-clockwork, silhouette-duotone, art-deco-print | cold-silver, cobalt-peach, crimson-slate, midnight-marigold, copper-teal, neon-violet-cyan, glacier-white-cyan, aurora-teal-violet | t4, t1, t3 | city-builder, season-rank | sp1, sp3, sp9 |
| `nile-senet` | 尼罗河塞尼特 | `senet-nile` | painterly-cinematic, paper-cut-layers, low-poly-stylized, art-deco-print, stained-glass, silhouette-duotone, pixel-craft, oriental-ink | warm-amber, dune-ochre, midnight-marigold, emerald-ink, moss-ivory, copper-teal, crimson-slate, aurora-teal-violet | t13, t10, t2 | expedition-map, story-chapters | sp5, sp6, sp4 |
| `monster-party` | 怪物派对 | `monster-party` | clay-toy, comic-halftone, storybook-handdrawn, silhouette-duotone, paper-cut-layers, glass-neon, stained-glass, art-deco-print | plum-sand, midnight-marigold, rose-rouge, dark-wine, aurora-teal-violet, neon-violet-cyan, dune-ochre, copper-teal | t5, t17, t18 | wardrobe, collection-album | sp7, sp8, sp2 |
| `vintage-airshow` | 复古飞行表演 | `airshow` | retro-print-poster, art-deco-print, painterly-cinematic, low-poly-stylized, silhouette-duotone, comic-halftone, steampunk-clockwork, blueprint-line | sunset-coral, warm-amber, copper-teal, glacier-white-cyan, cold-silver, dark-wine, dune-ochre, emerald-ink | t2, t18, t10 | season-rank, city-builder | sp10, sp1, sp3 |
| `rainbow-cloudway` | 彩虹云端 | `rainbow` | paper-cut-layers, storybook-handdrawn, clay-toy, glass-neon, watercolor-wash, low-poly-stylized, pixel-craft, stained-glass | aurora-teal-violet, rose-rouge, cobalt-peach, glacier-white-cyan, plum-sand, sunset-coral, neon-violet-cyan, emerald-ink | t5, t8, t14 | wardrobe, story-chapters | sp7, sp8, sp2 |

**容量**：theme=159 / style=144 / palette=144 → remaining=144，upper_bound（空历史）=145，measured=120，pair_union=253，warnings=0。

**风格覆盖**（n = 该风格出现在多少题材的兼容列表里）：

| 风格 | n | ｜ | 配色 | n |
|---|---|---|---|---|
| `painterly-cinematic` | 12 | ｜ | `warm-amber` | 12 |
| `storybook-handdrawn` | 12 | ｜ | `cold-silver` | 5 |
| `steampunk-clockwork` | 5 | ｜ | `neon-violet-cyan` | 5 |
| `oriental-ink` | 5 | ｜ | `emerald-ink` | 12 |
| `retro-print-poster` | 11 | ｜ | `sunset-coral` | 11 |
| `clay-toy` | 11 | ｜ | `glacier-white-cyan` | 11 |
| `silhouette-duotone` | 11 | ｜ | `rose-rouge` | 11 |
| `glass-neon` | 11 | ｜ | `dark-wine` | 5 |
| `low-poly-stylized` | 11 | ｜ | `dune-ochre` | 11 |
| `pixel-craft` | 11 | ｜ | `aurora-teal-violet` | 11 |
| `art-deco-print` | 11 | ｜ | `copper-teal` | 11 |
| `watercolor-wash` | 11 | ｜ | `plum-sand` | 11 |
| `stained-glass` | 11 | ｜ | `midnight-marigold` | 11 |
| `paper-cut-layers` | 11 | ｜ | `moss-ivory` | 11 |
| `comic-halftone` | 11 | ｜ | `crimson-slate` | 11 |
| `blueprint-line` | 5 | ｜ | `cobalt-peach` | 11 |

**成长系统覆盖**：`city-builder`=7，`collection-album`=12，`expedition-map`=5，`season-rank`=6，`story-chapters`=5，`wardrobe`=5

**商店呈现覆盖**：`sp1`=4，`sp2`=9，`sp3`=8，`sp4`=7，`sp5`=2，`sp6`=7，`sp7`=8，`sp8`=5，`sp9`=4，`sp10`=4，`sp12`=2

## gomoku（landscape，L=10）

| 题材 id | label | family | art_styles（按贴合度排序） | palettes | font_trios | progressions | store_presentations |
|---|---|---|---|---|---|---|---|
| `bamboo-gathering` | 竹林雅集 | `oriental` | oriental-ink, painterly-cinematic, silhouette-duotone, watercolor-wash, art-deco-print, clay-toy, storybook-handdrawn, retro-print-poster | emerald-ink, glacier-white-cyan, dark-wine, moss-ivory, plum-sand, midnight-marigold, warm-amber, cold-silver | t19, t13, t7 | collection-album, story-chapters | sp12, sp5, sp8 |
| `ink-wuxia` | 水墨武侠 | `wuxia` | oriental-ink, silhouette-duotone, painterly-cinematic, watercolor-wash, paper-cut-layers, stained-glass, comic-halftone, retro-print-poster | cold-silver, dark-wine, glacier-white-cyan, crimson-slate, moss-ivory, midnight-marigold, emerald-ink, sunset-coral | t19, t20, t7 | story-chapters, season-rank | sp3, sp12, sp10 |
| `star-battlefield` | 星际战场 | `space` | glass-neon, silhouette-duotone, painterly-cinematic, blueprint-line, comic-halftone, pixel-craft, art-deco-print, steampunk-clockwork | aurora-teal-violet, neon-violet-cyan, cold-silver, midnight-marigold, cobalt-peach, crimson-slate, glacier-white-cyan, dune-ochre | t1, t3, t12 | season-rank, expedition-map | sp3, sp9, sp1 |
| `ancient-war` | 春秋古战场 | `ancient-war` | painterly-cinematic, oriental-ink, retro-print-poster, paper-cut-layers, comic-halftone, stained-glass, blueprint-line, glass-neon | dune-ochre, dark-wine, warm-amber, crimson-slate, copper-teal, moss-ivory, midnight-marigold, plum-sand | t19, t13, t6 | story-chapters, season-rank | sp6, sp10, sp4 |
| `minimalist-garden` | 极简庭院 | `minimalist` | silhouette-duotone, oriental-ink, clay-toy, watercolor-wash, low-poly-stylized, art-deco-print, blueprint-line, storybook-handdrawn | glacier-white-cyan, cold-silver, emerald-ink, moss-ivory, plum-sand, warm-amber, crimson-slate, dune-ochre | t19, t18, t20 | collection-album, story-chapters | sp11, sp12, sp5 |
| `cloud-terrace` | 云端棋台 | `sky` | painterly-cinematic, glass-neon, silhouette-duotone, watercolor-wash, stained-glass, steampunk-clockwork, blueprint-line, storybook-handdrawn | glacier-white-cyan, aurora-teal-violet, cold-silver, moss-ivory, cobalt-peach, neon-violet-cyan, dune-ochre, copper-teal | t3, t12, t14 | season-rank, collection-album | sp8, sp10, sp6 |
| `zen-temple-hall` | 禅寺棋院 | `zen` | oriental-ink, silhouette-duotone, watercolor-wash, paper-cut-layers, art-deco-print, low-poly-stylized, clay-toy, storybook-handdrawn | moss-ivory, emerald-ink, cold-silver, glacier-white-cyan, plum-sand, warm-amber, dune-ochre, sunset-coral | t19, t20, t13 | collection-album, story-chapters | sp12, sp5, sp11 |
| `cyber-go-arena` | 赛博棋战竞技场 | `cyber-arena` | glass-neon, blueprint-line, low-poly-stylized, comic-halftone, silhouette-duotone, pixel-craft, art-deco-print, steampunk-clockwork | neon-violet-cyan, aurora-teal-violet, cold-silver, midnight-marigold, cobalt-peach, crimson-slate, glacier-white-cyan, copper-teal | t1, t9, t3 | season-rank, city-builder | sp1, sp3, sp9 |
| `tang-palace` | 盛唐宫苑 | `tang-court` | oriental-ink, art-deco-print, stained-glass, glass-neon, blueprint-line, retro-print-poster, pixel-craft, storybook-handdrawn | warm-amber, crimson-slate, dark-wine, plum-sand, emerald-ink, copper-teal, rose-rouge, neon-violet-cyan | t19, t13, t20 | story-chapters, collection-album | sp5, sp12, sp8 |
| `steam-chess-hall` | 蒸汽机关棋院 | `steam-academy` | steampunk-clockwork, blueprint-line, painterly-cinematic, low-poly-stylized, silhouette-duotone, art-deco-print, comic-halftone, paper-cut-layers | copper-teal, warm-amber, cold-silver, midnight-marigold, moss-ivory, dune-ochre, cobalt-peach, neon-violet-cyan | t20, t7, t18 | city-builder, collection-album | sp6, sp11, sp12 |
| `mid-autumn-feast` | 中秋月宴 | `mid-autumn` | oriental-ink, watercolor-wash, paper-cut-layers, painterly-cinematic, stained-glass, clay-toy, low-poly-stylized, storybook-handdrawn | midnight-marigold, plum-sand, warm-amber, glacier-white-cyan, copper-teal, rose-rouge, sunset-coral, aurora-teal-violet | t19, t13, t5 | collection-album, story-chapters | sp5, sp12, sp2 |
| `lotus-pond-pavilion` | 荷塘清韵 | `lotus-pond` | watercolor-wash, oriental-ink, paper-cut-layers, silhouette-duotone, low-poly-stylized, glass-neon, clay-toy, storybook-handdrawn | emerald-ink, moss-ivory, glacier-white-cyan, rose-rouge, plum-sand, cobalt-peach, warm-amber, midnight-marigold | t19, t14, t20 | collection-album, story-chapters | sp12, sp8, sp5 |
| `celestial-dragon-steps` | 龙棋天阶 | `celestial-dragon` | oriental-ink, glass-neon, stained-glass, art-deco-print, comic-halftone, clay-toy, pixel-craft, retro-print-poster | midnight-marigold, cobalt-peach, aurora-teal-violet, crimson-slate, cold-silver, neon-violet-cyan, dune-ochre, copper-teal | t19, t13, t10 | season-rank, collection-album | sp6, sp3, sp12 |
| `renaissance-academy` | 文艺复兴学院 | `renaissance` | blueprint-line, art-deco-print, stained-glass, low-poly-stylized, watercolor-wash, comic-halftone, steampunk-clockwork, glass-neon | warm-amber, plum-sand, copper-teal, moss-ivory, dune-ochre, crimson-slate, cold-silver, cobalt-peach | t13, t20, t14 | story-chapters, city-builder | sp5, sp11, sp8 |
| `oasis-duel` | 沙海绿洲对弈 | `oasis` | painterly-cinematic, paper-cut-layers, low-poly-stylized, watercolor-wash, comic-halftone, oriental-ink, clay-toy, storybook-handdrawn | dune-ochre, copper-teal, moss-ivory, warm-amber, emerald-ink, sunset-coral, aurora-teal-violet, neon-violet-cyan | t13, t15, t10 | expedition-map, collection-album | sp6, sp10, sp4 |
| `pearl-sea-board` | 珍珠海棋局 | `pearl-sea` | stained-glass, glass-neon, watercolor-wash, painterly-cinematic, low-poly-stylized, paper-cut-layers, oriental-ink, storybook-handdrawn | cobalt-peach, glacier-white-cyan, emerald-ink, aurora-teal-violet, plum-sand, cold-silver, dune-ochre, neon-violet-cyan | t19, t20, t12 | collection-album, expedition-map | sp8, sp12, sp6 |
| `wizard-academy` | 魔法学院对决 | `wizard-academy` | painterly-cinematic, storybook-handdrawn, stained-glass, low-poly-stylized, paper-cut-layers, clay-toy, silhouette-duotone, comic-halftone | plum-sand, midnight-marigold, aurora-teal-violet, emerald-ink, cobalt-peach, crimson-slate, rose-rouge, neon-violet-cyan | t13, t17, t20 | story-chapters, collection-album | sp6, sp8, sp5 |
| `manga-duel` | 漫画对决 | `manga-duel` | comic-halftone, pixel-craft, glass-neon, art-deco-print, steampunk-clockwork, clay-toy, blueprint-line, retro-print-poster | crimson-slate, cobalt-peach, midnight-marigold, neon-violet-cyan, sunset-coral, dark-wine, aurora-teal-violet, copper-teal | t10, t2, t9 | season-rank, story-chapters | sp1, sp3, sp9 |
| `forest-spirit-glade` | 森林精灵 | `forest-spirit` | watercolor-wash, storybook-handdrawn, paper-cut-layers, painterly-cinematic, clay-toy, stained-glass, low-poly-stylized, silhouette-duotone | moss-ivory, emerald-ink, plum-sand, aurora-teal-violet, cobalt-peach, warm-amber, glacier-white-cyan, rose-rouge | t17, t14, t5 | collection-album, story-chapters | sp8, sp6, sp4 |
| `shadow-puppet-stage` | 皮影戏台 | `shadow-puppet` | paper-cut-layers, stained-glass, comic-halftone, art-deco-print, clay-toy, pixel-craft, glass-neon, blueprint-line | crimson-slate, warm-amber, dark-wine, emerald-ink, dune-ochre, copper-teal, neon-violet-cyan, aurora-teal-violet | t19, t13, t18 | story-chapters, collection-album | sp11, sp12, sp5 |

**容量**：theme=159 / style=147 / palette=145 → remaining=145，upper_bound（空历史）=146，measured=121，pair_union=252，warnings=0。

**风格覆盖**（n = 该风格出现在多少题材的兼容列表里）：

| 风格 | n | ｜ | 配色 | n |
|---|---|---|---|---|
| `painterly-cinematic` | 11 | ｜ | `warm-amber` | 12 |
| `storybook-handdrawn` | 11 | ｜ | `cold-silver` | 11 |
| `steampunk-clockwork` | 6 | ｜ | `neon-violet-cyan` | 11 |
| `oriental-ink` | 11 | ｜ | `emerald-ink` | 11 |
| `retro-print-poster` | 6 | ｜ | `sunset-coral` | 5 |
| `clay-toy` | 11 | ｜ | `glacier-white-cyan` | 11 |
| `silhouette-duotone` | 11 | ｜ | `rose-rouge` | 5 |
| `glass-neon` | 11 | ｜ | `dark-wine` | 6 |
| `low-poly-stylized` | 11 | ｜ | `dune-ochre` | 11 |
| `pixel-craft` | 6 | ｜ | `aurora-teal-violet` | 11 |
| `art-deco-print` | 11 | ｜ | `copper-teal` | 11 |
| `watercolor-wash` | 11 | ｜ | `plum-sand` | 11 |
| `stained-glass` | 11 | ｜ | `midnight-marigold` | 11 |
| `paper-cut-layers` | 11 | ｜ | `moss-ivory` | 11 |
| `comic-halftone` | 11 | ｜ | `crimson-slate` | 11 |
| `blueprint-line` | 10 | ｜ | `cobalt-peach` | 11 |

**成长系统覆盖**：`city-builder`=3，`collection-album`=14，`expedition-map`=3，`season-rank`=7，`story-chapters`=13

**商店呈现覆盖**：`sp1`=3，`sp2`=1，`sp3`=5，`sp4`=3，`sp5`=9，`sp6`=8，`sp8`=8，`sp9`=3，`sp10`=4，`sp11`=5，`sp12`=11

## puzzle（portrait，L=9）

| 题材 id | label | family | art_styles（按贴合度排序） | palettes | font_trios | progressions | store_presentations |
|---|---|---|---|---|---|---|---|
| `relic-vault` | 遗物秘境 | `relic` | painterly-cinematic, glass-neon, storybook-handdrawn, paper-cut-layers, stained-glass, art-deco-print, oriental-ink, retro-print-poster | aurora-teal-violet, dark-wine, emerald-ink, copper-teal, moss-ivory, midnight-marigold, plum-sand, dune-ochre | t14, t13, t18 | collection-album, story-chapters | sp12, sp6, sp8 |
| `crystal-cavern` | 水晶洞窟 | `crystal` | glass-neon, painterly-cinematic, silhouette-duotone, stained-glass, blueprint-line, clay-toy, oriental-ink, storybook-handdrawn | glacier-white-cyan, aurora-teal-violet, cold-silver, cobalt-peach, emerald-ink, plum-sand, moss-ivory, neon-violet-cyan | t3, t12, t20 | collection-album, expedition-map | sp11, sp12, sp3 |
| `pirate-hoard` | 海盗藏宝 | `pirate` | painterly-cinematic, retro-print-poster, silhouette-duotone, comic-halftone, paper-cut-layers, watercolor-wash, stained-glass, clay-toy | dark-wine, warm-amber, dune-ochre, copper-teal, crimson-slate, midnight-marigold, moss-ivory, cobalt-peach | t16, t2, t10 | expedition-map, collection-album | sp10, sp6, sp3 |
| `biome-mystery` | 生物秘境 | `nature` | storybook-handdrawn, clay-toy, painterly-cinematic, watercolor-wash, paper-cut-layers, low-poly-stylized, glass-neon, stained-glass | emerald-ink, rose-rouge, warm-amber, moss-ivory, cobalt-peach, sunset-coral, plum-sand, midnight-marigold | t5, t17, t8 | collection-album, story-chapters | sp7, sp4, sp2 |
| `music-box` | 音乐盒秘境 | `musical` | clay-toy, storybook-handdrawn, retro-print-poster, paper-cut-layers, watercolor-wash, art-deco-print, stained-glass, blueprint-line | rose-rouge, aurora-teal-violet, warm-amber, plum-sand, neon-violet-cyan, dark-wine, copper-teal, sunset-coral | t17, t14, t5 | collection-album, wardrobe | sp2, sp8, sp7 |
| `garden-paths` | 花园谜径 | `garden` | storybook-handdrawn, painterly-cinematic, clay-toy, watercolor-wash, low-poly-stylized, art-deco-print, stained-glass, oriental-ink | emerald-ink, rose-rouge, glacier-white-cyan, moss-ivory, plum-sand, cobalt-peach, midnight-marigold, sunset-coral | t17, t14, t8 | collection-album, story-chapters | sp7, sp2, sp6 |
| `clock-tower-riddle` | 钟楼齿轮谜题 | `clock-tower` | steampunk-clockwork, blueprint-line, painterly-cinematic, low-poly-stylized, art-deco-print, silhouette-duotone, stained-glass, retro-print-poster | copper-teal, warm-amber, cold-silver, midnight-marigold, moss-ivory, dune-ochre, neon-violet-cyan, dark-wine | t20, t7, t18 | story-chapters, city-builder | sp6, sp11, sp2 |
| `ancient-library` | 古代图书馆 | `library` | painterly-cinematic, blueprint-line, paper-cut-layers, stained-glass, art-deco-print, silhouette-duotone, storybook-handdrawn, oriental-ink | warm-amber, plum-sand, copper-teal, crimson-slate, dune-ochre, rose-rouge, dark-wine, sunset-coral | t13, t20, t14 | story-chapters, collection-album | sp11, sp5, sp8 |
| `stained-cathedral` | 彩窗大教堂 | `cathedral` | stained-glass, art-deco-print, silhouette-duotone, paper-cut-layers, watercolor-wash, comic-halftone, glass-neon, blueprint-line | plum-sand, crimson-slate, cold-silver, glacier-white-cyan, aurora-teal-violet, neon-violet-cyan, dark-wine, rose-rouge | t13, t20, t18 | story-chapters, collection-album | sp5, sp8, sp6 |
| `abyss-lab` | 深海实验室 | `abyss-lab` | blueprint-line, glass-neon, low-poly-stylized, silhouette-duotone, pixel-craft, comic-halftone, steampunk-clockwork, retro-print-poster | aurora-teal-violet, cobalt-peach, cold-silver, glacier-white-cyan, emerald-ink, midnight-marigold, neon-violet-cyan, copper-teal | t3, t12, t20 | collection-album, city-builder | sp6, sp3, sp11 |
| `origami-village` | 折纸村落 | `origami` | paper-cut-layers, low-poly-stylized, storybook-handdrawn, watercolor-wash, clay-toy, art-deco-print, comic-halftone, oriental-ink | cobalt-peach, rose-rouge, glacier-white-cyan, moss-ivory, warm-amber, plum-sand, sunset-coral, emerald-ink | t5, t14, t17 | city-builder, collection-album | sp7, sp8, sp4 |
| `star-observatory` | 星象天文台 | `observatory` | blueprint-line, glass-neon, low-poly-stylized, art-deco-print, silhouette-duotone, steampunk-clockwork, retro-print-poster, pixel-craft | midnight-marigold, aurora-teal-violet, cold-silver, cobalt-peach, glacier-white-cyan, crimson-slate, dune-ochre, neon-violet-cyan | t12, t3, t20 | collection-album, expedition-map | sp8, sp10, sp6 |
| `tea-house-riddle` | 茶馆谜局 | `tea-house` | oriental-ink, watercolor-wash, paper-cut-layers, painterly-cinematic, clay-toy, low-poly-stylized, storybook-handdrawn, art-deco-print | moss-ivory, emerald-ink, crimson-slate, copper-teal, dune-ochre, sunset-coral, rose-rouge, dark-wine | t19, t13, t20 | collection-album, story-chapters | sp12, sp5, sp8 |
| `pixel-dungeon` | 像素迷宫 | `pixel-dungeon` | pixel-craft, comic-halftone, low-poly-stylized, blueprint-line, glass-neon, silhouette-duotone, painterly-cinematic, paper-cut-layers | crimson-slate, midnight-marigold, cobalt-peach, neon-violet-cyan, cold-silver, emerald-ink, dark-wine, glacier-white-cyan | t9, t1, t2 | season-rank, collection-album | sp1, sp3, sp9 |
| `inventor-blueprint` | 发明家图纸室 | `inventor` | blueprint-line, steampunk-clockwork, low-poly-stylized, painterly-cinematic, art-deco-print, comic-halftone, glass-neon, pixel-craft | copper-teal, cold-silver, warm-amber, cobalt-peach, moss-ivory, glacier-white-cyan, dune-ochre, neon-violet-cyan | t20, t7, t3 | city-builder, story-chapters | sp6, sp11, sp2 |
| `floating-kingdom` | 云中王国 | `floating-kingdom` | low-poly-stylized, storybook-handdrawn, watercolor-wash, glass-neon, clay-toy, art-deco-print, comic-halftone, oriental-ink | glacier-white-cyan, cobalt-peach, aurora-teal-violet, plum-sand, cold-silver, rose-rouge, dune-ochre, neon-violet-cyan | t12, t14, t5 | city-builder, expedition-map | sp8, sp6, sp4 |
| `desert-mirage` | 沙漠蜃楼 | `mirage` | painterly-cinematic, silhouette-duotone, watercolor-wash, paper-cut-layers, comic-halftone, oriental-ink, blueprint-line, pixel-craft | dune-ochre, sunset-coral, copper-teal, warm-amber, midnight-marigold, crimson-slate, cold-silver, aurora-teal-violet | t13, t15, t10 | expedition-map, story-chapters | sp10, sp4, sp6 |
| `ice-palace` | 冰雪宫殿 | `ice-palace` | stained-glass, watercolor-wash, glass-neon, silhouette-duotone, storybook-handdrawn, clay-toy, comic-halftone, oriental-ink | glacier-white-cyan, cold-silver, aurora-teal-violet, plum-sand, crimson-slate, sunset-coral, rose-rouge, dark-wine | t13, t14, t20 | story-chapters, collection-album | sp6, sp8, sp4 |
| `ghost-lantern-night` | 幽灵灯笼夜 | `lantern-night` | oriental-ink, silhouette-duotone, glass-neon, comic-halftone, clay-toy, steampunk-clockwork, pixel-craft, blueprint-line | crimson-slate, dark-wine, warm-amber, emerald-ink, neon-violet-cyan, aurora-teal-violet, sunset-coral, rose-rouge | t19, t18, t7 | collection-album, story-chapters | sp5, sp12, sp1 |
| `honeycomb-kingdom` | 蜂巢王国 | `hive` | low-poly-stylized, paper-cut-layers, clay-toy, watercolor-wash, storybook-handdrawn, comic-halftone, stained-glass, oriental-ink | warm-amber, midnight-marigold, moss-ivory, dune-ochre, copper-teal, emerald-ink, crimson-slate, sunset-coral | t5, t8, t14 | city-builder, collection-album | sp7, sp4, sp2 |

**容量**：theme=160 / style=134 / palette=144 → remaining=134，upper_bound（空历史）=134，measured=117，pair_union=254，warnings=0。

**风格覆盖**（n = 该风格出现在多少题材的兼容列表里）：

| 风格 | n | ｜ | 配色 | n |
|---|---|---|---|---|
| `painterly-cinematic` | 11 | ｜ | `warm-amber` | 10 |
| `storybook-handdrawn` | 11 | ｜ | `cold-silver` | 10 |
| `steampunk-clockwork` | 5 | ｜ | `neon-violet-cyan` | 10 |
| `oriental-ink` | 11 | ｜ | `emerald-ink` | 10 |
| `retro-print-poster` | 6 | ｜ | `sunset-coral` | 10 |
| `clay-toy` | 11 | ｜ | `glacier-white-cyan` | 10 |
| `silhouette-duotone` | 11 | ｜ | `rose-rouge` | 10 |
| `glass-neon` | 11 | ｜ | `dark-wine` | 10 |
| `low-poly-stylized` | 11 | ｜ | `dune-ochre` | 10 |
| `pixel-craft` | 6 | ｜ | `aurora-teal-violet` | 10 |
| `art-deco-print` | 11 | ｜ | `copper-teal` | 10 |
| `watercolor-wash` | 11 | ｜ | `plum-sand` | 10 |
| `stained-glass` | 11 | ｜ | `midnight-marigold` | 10 |
| `paper-cut-layers` | 11 | ｜ | `moss-ivory` | 10 |
| `comic-halftone` | 11 | ｜ | `crimson-slate` | 10 |
| `blueprint-line` | 11 | ｜ | `cobalt-peach` | 10 |

**成长系统覆盖**：`city-builder`=6，`collection-album`=16，`expedition-map`=5，`season-rank`=1，`story-chapters`=11，`wardrobe`=1

**商店呈现覆盖**：`sp1`=2，`sp2`=6，`sp3`=4，`sp4`=6，`sp5`=4，`sp6`=11，`sp7`=5，`sp8`=9，`sp9`=1，`sp10`=3，`sp11`=5，`sp12`=4

