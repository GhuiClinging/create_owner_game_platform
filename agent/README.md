# agent

本目录保存创游共用的 pi 运行时和维护扩展。由 `bin/pi` 调用。创游运行时默认禁用扩展发现，正式开发只注册专用项目工具。旧原生订单的命令与上下文扩展已退役。

| 路径 | 内容 |
|---|---|
| `runtime/` | pi 0.86.1 全量去 `node_modules` + chord / typebox / jiti / photon-node |
| `extensions/web-search/` | `@tian.zuo/pi-web-search` 0.8.1 + 依赖闭包 |
| `MANIFEST.sha256` | `runtime/` 与 `extensions/` 的逐文件 SHA-256（`agent/` 相对路径） |
| `VENDOR.lock.json` | 源 npm `package-lock.json` 快照，用于闭包版本/完整性复核 |
| `LICENSE` | pi 上游 MIT 全文 |
| `THIRD-PARTY-NOTICES.md` | web-search 闭包依赖声明（由同步脚本生成） |
| `VENDOR.md` | 上游、裁剪规则、许可证、完整性、升级流程 |

不要手工修改 vendor 文件；需要更新时使用：

```bash
python3 tools/sync_agent_runtime.py runtime --source <pi-package> --dest agent/runtime
python3 tools/sync_agent_runtime.py extension --source <web-search-package> \
  --dest agent/extensions/web-search --with-deps
```

D32 总方案：`docs/D32-仓库内agent运行时.md`；阶段 1 设计：
`docs/D32-阶段1-vendor运行时实施方案.md`。
