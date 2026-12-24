# D20 dry-run 分配实测（2026-10-20）

命令：`python3 -m pi_factory.dispatcher run --dry-run --game <id> --allow-repeat-today`（只读，不记账、不建目录）。
历史 = `design-seeds.json` + `state/design-usage.json`（当前 12 条）。

> LRU 是**全局**的：新 id（`diorama-room` / `bottom-sheet-hub` / `swipe-card-deck`、8 个新风格、6 个新配色）从未使用过，
> 因此上线后前十几包会优先使用它们——这些首批生产就是新取值的试点。

| 玩法 | 布局 | 题材（family） | 风格 | 配色 | 字体组 | 命名风格 | 成长系统 | 商店呈现 |
|---|---|---|---|---|---|---|---|---|
| blackjack | `diorama-room` | `neon-casino`（neon-urban） | `low-poly-stylized` | `crimson-slate` | `t1` | `two-word` | `collection-album` | `sp9` |
| slots | `diorama-room` | `deep-treasure`（ocean） | `low-poly-stylized` | `cobalt-peach` | `t4` | `two-word` | `collection-album` | `sp8` |
| teen-patti | `diorama-room` | `gem-atelier`（artisanal） | `art-deco-print` | `warm-amber` | `t14` | `two-word` | `collection-album` | `sp11` |
| gold-miner | `diorama-room` | `steam-mine-city`（steam） | `steampunk-clockwork` | `warm-amber` | `t20` | `two-word` | `collection-album` | `sp5` |
| ludo | `diorama-room` | `pirate-route`（pirate） | `paper-cut-layers` | `warm-amber` | `t16` | `two-word` | `collection-album` | `sp3` |
| gomoku | `diorama-room` | `ink-wuxia`（wuxia） | `watercolor-wash` | `cold-silver` | `t20` | `two-word` | `season-rank` | `sp3` |
| puzzle | `elevator-stack` | `relic-vault`（relic） | `paper-cut-layers` | `copper-teal` | `t14` | `two-word` | `collection-album` | `sp8` |

## 竖屏 puzzle 的布局走向（影子连续分配，不写 state）

当前历史里 `elevator-stack` **从未使用**；竖屏布局的全局 LRU 顺序为：

`elevator-stack` → `bottom-sheet-hub` → `swipe-card-deck` → `central-altar` → `scrolling-journey` → `carousel-ring` → `theater-stage` → `catalog-grid` → `split-roster`

池序（新原型按规则追加在末尾）决定了 `elevator-stack`（旧竖屏布局，未使用）排在两个新竖屏布局之前，
因此**首个** puzzle dry-run 拿到 `elevator-stack`。继续影子分配（不落盘）可见新/补竖屏布局在紧随其后的包里被启用：

| 第 n 包 | 布局 | 题材 | 风格 | 配色 |
|---|---|---|---|---|
| 1 | `elevator-stack` | `relic-vault` | `paper-cut-layers` | `copper-teal` |
| 2 | `bottom-sheet-hub` | `crystal-cavern` | `stained-glass` | `cold-silver` |
| 3 | `swipe-card-deck` | `pirate-hoard` | `comic-halftone` | `warm-amber` |
| 4 | `central-altar` | `biome-mystery` | `watercolor-wash` | `moss-ivory` |
| 5 | `scrolling-journey` | `music-box` | `art-deco-print` | `plum-sand` |

结论：第 2、3 包分别进入新增的 `bottom-sheet-hub` / `swipe-card-deck`，第 5 包进入补竖屏的 `scrolling-journey`；
`theater-stage` 的竖屏 slot_map 同样已就绪（9 个竖屏布局全部可用）。
