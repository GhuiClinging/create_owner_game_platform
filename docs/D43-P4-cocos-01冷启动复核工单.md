# D43 P4 · cocos-01 冷启动复核工单

**历史工单，已回传。** 以下操作对应白屏修订版 `5fada599…` 和当时发给 dsh 的附件。该版在 cocos-01 取得过改前图，重开工程取改后图时仍发生导入失败。后续修复了启动顺序，两机日常仓库验收时的模块摘要均为 `9dd28ebe…`。日常复核使用仓库里的预览命令。[当次回传](../reports/D43-P4-evidence/cocos-01/d43-worker-cold-swdMi3-report.zip) · [日常命令](D43-批量生产链路重构方案.md#p4-使用与证据) · [修复后双机记录](../reports/D43-P4-Creator场景导入根因.md#日常预览修复与双机验收)

原工单要求 dsh 在 `openclaw` 的常规桌面会话中，使用 worker 的 conda、默认 Creator 及随包小工程，验证自然首图、同屏改后图和两种受控白屏。以下保留当时的四次预览和回传步骤。

## 1. 核对机器、附件和工具

把附件 `D43-P4-cocos01-coldstart.zip` 存到下载目录，在**同一终端**逐段执行。从日常仓库启动，附件里只有修订后的预览模块、测试夹具、工单和逐文件校验清单。

```bash
set -e
P4_REPO=/Users/openclaw/workspace/pi
P4_PY=/opt/homebrew/Caskroom/miniconda/base/bin/python3
cd "$P4_REPO"
test "$(id -un)" = openclaw
P4_ROOT=$(mktemp -d "$P4_REPO/prep/scratch/d43-worker-cold-XXXXXX")
P4_KIT="$P4_ROOT/kit"
mkdir "$P4_KIT"
unzip -q "$HOME/Downloads/D43-P4-cocos01-coldstart.zip" -d "$P4_KIT"
(cd "$P4_KIT" && shasum -a 256 -c SHA256SUMS)
P4_MODULE="$P4_REPO/pi_factory/cocos_preview.py"
P4_NEW=5fada599a67d2b2da78b0e0e6ab01d9f6e4b11324fc68c1c83c952a56a03d560
P4_OLD=623f4047b3a3ce37adac14ab02b89fd864861339f1711cb97e6bae2ee100f964
```

在机队只读状态页确认该机空闲后，核对**实际仓库**中模块的摘要。已有新版直接使用。仅当文件缺失或等于上一份已核对的版本时，才安装附件中的单个模块。旧版备份保存在本轮目录。遇到其他本地版本，保留现场并回报其摘要，待合并后复核。

```bash
test ! -L "$P4_MODULE"
if [ -f "$P4_MODULE" ]; then
  P4_CURRENT=$(shasum -a 256 "$P4_MODULE" | cut -d ' ' -f 1)
else
  P4_CURRENT=missing
fi
echo "$P4_CURRENT" > "$P4_ROOT/previous-module.txt"
case "$P4_CURRENT" in
  "$P4_NEW") ;;
  missing|"$P4_OLD")
    if [ -f "$P4_MODULE" ]; then cp -p "$P4_MODULE" "$P4_ROOT/previous-cocos_preview.py"; fi
    P4_STAGE=$(mktemp "$P4_REPO/pi_factory/.p4-preview-XXXXXX")
    install -m 644 "$P4_KIT/pi_factory/cocos_preview.py" "$P4_STAGE"
    mv "$P4_STAGE" "$P4_MODULE"
    ;;
  *) echo "实际模块与已核对版本不同，见 previous-module.txt"; exit 1 ;;
esac
test "$(shasum -a 256 "$P4_MODULE" | cut -d ' ' -f 1)" = "$P4_NEW"
```

确认 Playwright、Pillow 和浏览器在日常运行环境可用。上一轮的 Playwright 和 Chromium 装在解压目录，此次从实际仓库进入。清掉测试终端中临时的路径覆盖，再记录下列特定信息。

```bash
unset PYTHONPATH PLAYWRIGHT_BROWSERS_PATH
P4_TOOLS="$P4_REPO/state/tools/cocos-preview"
"$P4_PY" - <<'PY' > "$P4_ROOT/environment.txt"
import hashlib, platform, socket, sys
from importlib.metadata import version
from pathlib import Path
from pi_factory import cocos_preview, config
repo = config.repo_root()
assert repo == Path.cwd().resolve()
print("host", socket.gethostname(), "python", sys.executable, platform.python_version())
creator = Path(config.load_environment()["cocos"]["cli"])
print("repo", repo, "module", cocos_preview.__file__, "Creator", creator)
print("Creator SHA-256", hashlib.sha256(creator.read_bytes()).hexdigest())
deps = repo / "state/tools/cocos-preview"
if (deps / "python").is_dir():
    sys.path.insert(0, str(deps / "python"))
import PIL, playwright
print("Pillow", PIL.__version__, PIL.__file__)
print("Playwright", version("playwright"), playwright.__file__)
print("workspace browsers", deps / "browsers", (deps / "browsers").is_dir())
print("system Chrome", Path("/Applications/Google Chrome.app").is_dir())
PY
```

若依赖缺失，可在实际仓库的 `$P4_TOOLS/python` 用 `"$P4_PY" -m pip install --target "$P4_TOOLS/python" playwright==1.60.0 Pillow==12.1.1` 补缺项。没有系统 Chrome 且缺 Chromium 时，用 `PYTHONPATH="$P4_TOOLS/python" PLAYWRIGHT_BROWSERS_PATH="$P4_TOOLS/browsers" "$P4_PY" -m playwright install chromium --only-shell`。记下实际补过的项，重新核对环境。保留原有 Creator 安装、用户缓存和生产配置。

## 2. 从日常仓库跑一次

```bash
cd "$P4_REPO"
"$P4_PY" "$P4_KIT/tests/fixtures/d43-preview/cold_check.py" "$P4_ROOT/review"
```

夹具生成一个没有 `library/` 和 `temp/` 的新工程。四次截图都从当前仓库执行 `"$P4_PY" -m pi_factory.cocos_preview capture`，由 worker 配置选择 Creator。场景固定为 `Lobby`，视口为 960 × 540。请保留第一次运行的结果；任何一步出现意外都把第一次失败带回。环境修正后的复测另起新目录。

| 步骤 | 验收条件 |
|---|---|
| A. 自然冷启动，改前 | 命令返回 0，得到有效大厅图。首张采样已正常或先白后正常都可通过。读图应看到紫色船拱挡住标题、牌匾和 PLAY 按钮相接。记录采样次数。 |
| B. 同屏批量修改，改后 | 船拱横坐标 0 → 170、牌匾纵坐标 14 → 46 后，命令返回 0。标题和按钮文字完整，两块之间有可见间隙。两次的场景、状态、视口与脚本摘要一致，改后记录的 `beforeSha256` 等于改前图实算值。 |
| C. 受控先白后正常 | 测试脚本在按钮节点就绪后把画布显示成白色，1.8 秒后恢复。单次命令返回 0，`frameSamples ≥ 2`、`firstRejectedReason` 含“全白”，有效图中的蓝色按钮可见。 |
| D. 受控持续白屏 | 测试脚本保持白屏，画面等待上限为 25 秒。单次命令返回 1，`persistent/before/` 不存在。诊断目录只有这次的失败记录与最后一张白图，记录的 SHA 与实图一致。 |

夹具会核对上述截图的尺寸、来源、摘要、按钮参照点和诊断结果。请 dsh 打开自然冷启动的两张原图，把**实际看到**的标题遮挡和按钮间隙写进 `$P4_ROOT/review.md`。C、D 为专门构造的白屏，和 A 的自然首帧分开记录。无需人工删除白图、重启编辑器或补跑 Android。

## 3. 回传

报告写明 A–D 各项通过、失败或未运行，首次实际退出码、耗时、采样数、图像结论及期间做过的环境调整。若 `.scene.meta` 的导入器变为 `*`，记为“场景导入失败，未进入截图”，同时摘录本次工程 `temp/logs/project.log` 的首条相关错误。持续白屏只有出现白色诊断原图才算验证。只打包以下本轮材料，测试工程、浏览器缓存和用户配置留在机器上。

```bash
cd "$P4_ROOT"
"$P4_PY" - <<'PY'
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
root = Path.cwd()
files = [root / name for name in ("review.md", "environment.txt", "previous-module.txt")]
files += [root / "review/Lobby/assets" / name for name in ("Lobby.scene.meta", "LayoutProbe.ts.meta")]
for pattern in ("*.json", "*.log", "evidence/preview/**/*"):
    files.extend((root / "review").glob(pattern))
bundle = root / (root.name + "-report.zip")
with ZipFile(bundle, "x", ZIP_DEFLATED) as archive:
    for path in sorted(set(files)):
        if path.is_file():
            archive.write(path, path.relative_to(root))
print(bundle)
PY
```

把生成的 `*-report.zip` 发回。通过条件是日常仓库入口和首次自然前后图均可复核，且两种受控白屏的行为各自符合预期。
