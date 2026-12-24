#!/usr/bin/env python3
"""用阶段一的 10 张样张重建验收目录，并跑 D21-B 检查器（A7 证据可复现）。

样张与源截图都在 ``reports/D21B-evidence/samples/``（已提交，源截图在 ``samples/sources/``）；
本脚本把它们复制成两个符合任务布局的临时目录（``screenshots/`` + ``evidence/store-posters/`` +
v2 证据），再调用 ``pi_factory.posters_v2.check()``（D25 起 v2 已冻结）。

用法::

    python3 reports/D21B-evidence/verify-samples.py [--task-root DIR]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from pi_factory import posters_v2 as posters  # noqa: E402

SAMPLES = REPO / "reports/D21B-evidence/samples"


def build(group: str, root: Path) -> Path:
    task = root / group
    (task / "screenshots").mkdir(parents=True, exist_ok=True)
    (task / "evidence/store-posters").mkdir(parents=True, exist_ok=True)
    layout = json.loads((SAMPLES / "layout.json").read_text(encoding="utf-8"))
    metrics = {
        item["file"]: item
        for item in json.loads((SAMPLES / "metrics.json").read_text(encoding="utf-8"))["posters"]
    }
    entries = []
    for index, item in enumerate([p for p in layout["posters"] if p["group"] == group], start=1):
        measured = metrics[item["file"]]
        source = Path(item["sourceScreenshot"])
        if not source.is_absolute():
            source = SAMPLES / source
        if not source.is_file():
            raise SystemExit(f"missing sample source screenshot: {source}")
        shutil.copyfile(SAMPLES / item["file"], task / f"screenshots/{index:02d}.png")
        shutil.copyfile(SAMPLES / item["heroMask"], task / f"evidence/store-posters/{index:02d}-hero-mask.png")
        entries.append(
            {
                "file": f"screenshots/{index:02d}.png",
                "composition": item["composition"],
                "sourceScreenshot": str(source),
                "screenshotRect": item["screenshotRect"],
                "coreRect": item["coreRect"],
                "textRects": item["textRects"],
                "heroMask": f"evidence/store-posters/{index:02d}-hero-mask.png",
                "heroKinds": item["heroKinds"],
                "gameMotifs": item["gameMotifs"],
                "heroCoverage": measured["heroCoverage"],
                "heroToScreenshotRatio": measured["heroToScreenshotRatio"],
                "screenshotCoverage": measured["screenshotCoverage"],
                "screenshotOcclusion": measured["screenshotOcclusion"],
                "coreAreaOccluded": measured["coreAreaOccluded"],
                "textCoverage": measured["textCoverage"],
                "heroLumaRatio": measured["heroLumaRatio"],
                "heroSharpnessRatio": measured["heroSharpnessRatio"],
                "goldShare": measured["goldShare"],
                "overlapsScreenshotFrame": measured["overlapsScreenshotFrame"],
                "titleText": item["titleText"],
                "tagline": item["tagline"],
                "generatedLayers": item["generatedLayers"],
                "thumbnailCheck": "256×125 可读出「赌场元素 + 游戏画面」",
            }
        )
    doc = {
        "schemaVersion": 2,
        "category": "CASINO",
        "intensity": "heavy",
        "positioning": "co-hero",
        "posters": entries,
        "compliance": {
            "currencySymbols": False,
            "realMoneyCopy": False,
            "realBrands": False,
            "nonexistentGameplayProps": False,
        },
    }
    (task / "evidence/store-poster-motifs.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return task


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", default=str(REPO / "prep/scratch/d21b/check-task"))
    parser.add_argument("--output-dir", default=str(REPO / "reports/D21B-evidence"))
    args = parser.parse_args()
    root = Path(args.task_root)
    out_dir = Path(args.output_dir)
    failed = 0
    for group in ("saffron-frost", "tidepatti"):
        task = build(group, root)
        result = posters.check(task, registry_path=REPO / "registry.json")
        (out_dir / f"posters-check-{group}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"{group}: ok={result['ok']} violations={len(result['violations'])}")
        failed += 0 if result["ok"] else 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
