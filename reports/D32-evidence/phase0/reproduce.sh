#!/bin/sh
# D32 阶段 0 复现脚本：构建最小 pi 运行时并跑 RPC 冒烟（不调用模型）。
# 用法：sh reproduce.sh [证据输出目录]
set -eu

PI_SRC=${PI_SRC:-/opt/homebrew/lib/node_modules/@earendil-works/pi-coding-agent}
REPO=$(cd -P "$(dirname "$0")/../../.." && pwd -P)
GATE=${GATE_DIR:-${TMPDIR:-/tmp}/d32/gate}
OUT=${1:-$GATE/evidence}
PY=${PYTHON:-/opt/homebrew/Caskroom/miniconda/base/bin/python3}

rm -rf "$GATE"
mkdir -p "$GATE/bin" "$GATE/cwd" "$GATE/agent-home" "$GATE/runtime/node_modules/@earendil-works"

# 最小集 = 全量去 node_modules + chord + typebox + jiti（阶段 0 实测必需）
rsync -a --exclude 'node_modules' "$PI_SRC/" "$GATE/runtime/"
cp -R "$PI_SRC/node_modules/@earendil-works/chord" "$GATE/runtime/node_modules/@earendil-works/"
cp -R "$PI_SRC/node_modules/typebox" "$GATE/runtime/node_modules/"
cp -R "$PI_SRC/node_modules/jiti" "$GATE/runtime/node_modules/"
chmod +x "$GATE/runtime/dist/bundle/cli.js"

cat > "$GATE/bin/pi" <<'SH'
#!/bin/sh
set -eu
repo=$(cd -P "$(dirname "$0")/.." && pwd -P)
exec "${PI_FACTORY_NODE:-node}" "${repo}/runtime/dist/bundle/cli.js" "$@"
SH
chmod +x "$GATE/bin/pi"

"$PY" -I "$(dirname "$0")/run_gate.py" \
  --pi-bin "$GATE/bin/pi" \
  --agent-dir "$GATE/agent-home" \
  --cwd "$GATE/cwd" \
  --out-dir "$OUT" \
  --ext "$HOME/.pi/agent/npm/node_modules/@tian.zuo/pi-web-search/index.ts" \
  --ext "$REPO/pi-extensions/pi-image-gen/dist/index.js" \
  --ext "$REPO/pi-extensions/context-guard/index.ts"
