#!/usr/bin/env python3
"""D25：把 1600x784 整张生图裁到 1024:500 并缩放到 1024x500（唯一允许的本地处理）。

读取同目录已提交的 manifest.json；输出 prep/scratch/d25/fit.json，供 measure.py 使用。
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[3]
SCRATCH = REPO / "prep/scratch/d25"
MANIFEST = Path(__file__).resolve().with_name("manifest.json")
W, H = 1024, 500
RAW_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def resolve_raw(path: Path) -> Path | None:
    """provider 按 MIME 决定扩展名；manifest 固定写 .png，因此按候选后缀解析。"""
    if path.is_file():
        return path
    for suffix in RAW_SUFFIXES:
        candidate = path.with_name(f"{path.stem}{suffix}")
        if candidate.is_file():
            return candidate
    return None


def fit(raw: Path, out: Path) -> dict:
    im = Image.open(raw).convert("RGB")
    rw, rh = im.size
    target = W / H
    if rw / rh > target:
        cw = max(1, round(rh * target))
        ch = rh
    else:
        cw = rw
        ch = max(1, round(rw / target))
    left = (rw - cw) // 2
    top = (rh - ch) // 2
    cropped = im.crop((left, top, left + cw, top + ch))
    final = cropped.resize((W, H), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    final.save(out, "PNG", optimize=True)
    return {
        "raw": str(raw.relative_to(REPO)),
        "final": str(out.relative_to(REPO)),
        "rawSize": [rw, rh],
        "rawRatio": round(rw / rh, 6),
        "cropBox": [left, top, left + cw, top + ch],
        "cropSize": [cw, ch],
        "finalSize": list(final.size),
    }


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    SCRATCH.mkdir(parents=True, exist_ok=True)
    results = {}
    for game, data in manifest["games"].items():
        results[game] = []
        for entry in data["posters"]:
            raw = resolve_raw(REPO / entry["raw"])
            out = REPO / entry["final"]
            if raw is None:
                results[game].append({"index": entry["index"], "missing": entry["raw"]})
                continue
            results[game].append({"index": entry["index"], **fit(raw, out)})
        print(f"{game}: {sum(1 for x in results[game] if 'missing' not in x)} fitted")
    (SCRATCH / "fit.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
