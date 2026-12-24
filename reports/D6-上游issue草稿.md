# 上游 issue 草稿（**已于 2026-10-13 提交**）

> **历史归档（2026-11-17）**：上游 issue 已提交，本文仅留档；根因报告见
> [`D6-参考图400根因与vendor固化.md`](D6-参考图400根因与vendor固化.md)。

- 状态：**已提交**至 `TGYD-helige/pi`（链接不跟踪）；本文件保留为提交留档。
- 目标仓库：`TGYD-helige/pi`
- 纯正文文件：`reports/D6-上游issue正文.md`（`--body-file` 用这个，勿用本文件）
- 提交命令（历史记录；当时本机 `gh` 未登录，实际由用户在浏览器/登录后提交）：

```bash
gh issue create -R TGYD-helige/pi \
  --title 'image_generate: OpenRouter image-to-image always 400 — input_references entries miss required "type": "image_url"' \
  --body-file reports/D6-上游issue正文.md
```

- 去重检查（2026-10-13）：现有 issue #69 与 PR #70 讲的是"路由到错误端点"，
  **均未覆盖**本问题；#70 的单元测试反而断言了被拒的错误形状（修复时须一并更新测试）。
- 也可直接提 PR：改动即一行 `type: 'image_url'`（见 `reports/D6-参考图400根因与vendor固化.md` §2），
  外加更新 #70 引入的那个单测断言。
