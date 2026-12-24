#!/usr/bin/env python3
"""D25：把样张构造成 v3 任务目录，用于检查器正反样例（读取同目录已提交的 manifest.json）。"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[3]
SAMPLES = REPO / "reports/D25-evidence/samples"
OUT = REPO / "reports/D25-evidence/check-fixtures"
MANIFEST = Path(__file__).resolve().with_name("manifest.json")

GAMES = {
    "casino": {
        "dir": "casino-d25fixture",
        "gameId": "teen-patti",
        "category": "CASINO",
        "comps": ["split-half", "coin-rain-front", "jackpot-burst", "card-fan-stack", "treasure-pedestal"],
        "extra": {},
        "character_present": [1, 3],
    },
    "arcade": {
        "dir": "arcade-d25fixture",
        "gameId": "gold-miner",
        "category": "ARCADE",
        "comps": ["scene-01", "scene-02", "scene-03", "scene-04", "scene-05"],
        "extra": {2: ["KEEP OUT"], 4: ["DOUBLE PAY"], 5: ["HAUL ORDERS"]},
        "character_present": [],
    },
    "puzzle": {
        "dir": "puzzle-d25fixture",
        "gameId": "puzzle",
        "category": "PUZZLE",
        "comps": ["portrait-01", "portrait-02", "portrait-03", "portrait-04", "portrait-05"],
        "extra": {},
        "character_present": [],
    },
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    metrics = json.loads((SAMPLES / "metrics.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    for game, cfg in GAMES.items():
        task = OUT / cfg["dir"]
        if task.exists():
            shutil.rmtree(task)
        (task / "delivery-staging/screenshots").mkdir(parents=True)
        (task / "evidence/store-posters/raw").mkdir(parents=True)
        (task / "evidence/runtime").mkdir(parents=True)
        entries = []
        for idx, item in enumerate(manifest["games"][game]["posters"], start=1):
            name = f"{idx:02d}"
            row = next(
                (p for p in metrics["games"][game]["posters"] if p["index"] == idx),
                None,
            )
            if row is None:
                raise SystemExit(f"metrics.json missing {game} #{idx}; rerun fit.py and measure.py")
            fitted = row.get("fit") or {}
            raw_rel = fitted.get("raw")
            if not raw_rel:
                raise SystemExit(
                    f"metrics.json has no fitted raw for {game} #{idx}; rerun fit.py and measure.py"
                )
            raw = REPO / raw_rel
            if not raw.is_file():
                raise SystemExit(f"raw image not found: {raw}; rerun fit.py")
            raw_name = f"{name}{raw.suffix.lower() or '.png'}"
            shutil.copyfile(REPO / item["final"], task / "delivery-staging/screenshots" / f"{name}.png")
            shutil.copyfile(raw, task / "evidence/store-posters/raw" / raw_name)
            shutil.copyfile(REPO / item["prompt"], task / "evidence/store-posters" / f"{name}-prompt.txt")
            shutil.copyfile(REPO / item["source"], task / "evidence/runtime" / f"{name}.png")
            source = task / "evidence/runtime" / f"{name}.png"
            entry = {
                "file": f"delivery-staging/screenshots/{name}.png",
                "raw": f"evidence/store-posters/raw/{raw_name}",
                "prompt": f"evidence/store-posters/{name}-prompt.txt",
                "composition": cfg["comps"][idx - 1],
                "sourceScreenshot": f"evidence/runtime/{name}.png",
                "sourceSha256": sha(source),
                "referenceImages": [f"evidence/runtime/{name}.png"],
                "generatedSize": [1600, 784],
                "headline": item["headline"],
                "tagline": item["tagline"],
                "textVerification": "read-back",
                "screenshotVerification": "read-back",
                "screenshotNotes": "人工 read-back：UI 布局/模式名/按钮/关键数值已核对；允许重绘但不接受错数值/假 UI。",
                "extraText": cfg["extra"].get(idx, []),
                "thumbnailCheck": "256×125 可读，标题可辨，截图可辨。",
                "categoryFirstRead": True,
            }
            if game == "casino":
                entry["heroKinds"] = ["金币", "筹码", "扑克牌扇面"]
                entry["gameMotifs"] = ["三张牌扇形（如三条 A）"]
                if "goldShare" not in row:
                    raise SystemExit(
                        f"metrics.json lacks goldShare for {game} #{idx}; rerun fit.py and measure.py"
                    )
                entry["goldShare"] = row["goldShare"]
                present = idx in cfg["character_present"]
                entry["character"] = {
                    "present": present,
                    "role": ("host" if idx == 1 else "player") if present else "none",
                    "notes": "adult female host, foreground right, paper-cut, no sexualization" if present else "not used in this poster",
                }
            entries.append(entry)
        evidence = {
            "schemaVersion": 3,
            "mode": "full-poster",
            "taskId": cfg["dir"],
            "gameId": cfg["gameId"],
            "category": cfg["category"],
            "model": "openrouter/openai/gpt-5.4-image-2",
            "canvas": {"generated": [1600, 784], "final": [1024, 500]},
            "posters": entries,
            "compliance": {
                "currencySymbols": False,
                "realMoneyCopy": False,
                "realBrands": False,
                "nonexistentGameplayProps": False,
            },
        }
        (task / "evidence/store-posters.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"built {task}")

    # 反例：在 CASINO 01 的 final 上叠一块大字，raw 不变。
    bad = OUT / "casino-d25fixture-bad"
    if bad.exists():
        shutil.rmtree(bad)
    shutil.copytree(OUT / "casino-d25fixture", bad)
    final = bad / "delivery-staging/screenshots/01.png"
    im = Image.open(final).convert("RGB")
    draw = ImageDraw.Draw(im)
    draw.rectangle((80, 80, 700, 360), fill=(255, 255, 255))
    draw.text((100, 100), "THIS IS A LOCAL OVERLAY", fill=(0, 0, 0))
    im.save(final)
    ev_path = bad / "evidence/store-posters.json"
    ev = json.loads(ev_path.read_text(encoding="utf-8"))
    ev["taskId"] = bad.name
    ev_path.write_text(json.dumps(ev, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"built {bad}")


if __name__ == "__main__":
    main()
