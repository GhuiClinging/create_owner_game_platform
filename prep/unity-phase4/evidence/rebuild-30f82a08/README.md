# rebuild-30f82a08 证据说明

`verify-bundle-summary.json` 是 2026-10-27 复跑的原始 CLI 输出，其中 `badgingPaths` /
`log` 仍指向 `prep/scratch/unity-phase4/verify-final/`（该目录被 gitignore）。为避免改写原始
输出，本目录保留同名副本：

- `apk-badging.txt`
- `apk-badging.json`
- `apk-badging-raw.json`
- `verify-bundle-log.txt`
- `verify-bundle-summary.json`
- `SHA256SUMS`

`prep/unity-phase4/verify-bundle-outer.json` 是同一次 run 的整理版，路径已改为指向本目录。
`verify-bundle-outer-d1dace.json` 是更早一次 d1dace/471502fd 独立重建的原始证据。
