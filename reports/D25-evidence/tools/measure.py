#!/usr/bin/env python3
"""D25：计算对比用指标（纯本地，不发请求）。

读取同目录已提交的 manifest.json 与 prep/scratch/d25/fit.json；后者由 fit.py 生成，
因此执行顺序为 make_jobs.py -> fit.py -> measure.py。
"""

from __future__ import annotations

import json
import re
import subprocess
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[3]
SAMPLES = REPO / "reports/D25-evidence/samples"
SCRATCH = REPO / "prep/scratch/d25"
MANIFEST = Path(__file__).resolve().with_name("manifest.json")
LOGS = SAMPLES / "logs/generations.jsonl"


def norm(text: str) -> str:
    text = text.upper().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9]+", " ", text)).strip()


def ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


def best_line_ratio(text: str, expected: str) -> float:
    """整页 OCR 与单行文案的匹配度：逐行取最佳，另用最长公共子串覆盖率兜底。

    直接对整个 OCR 文本做 SequenceMatcher 会因分母包含大量无关文字而系统性偏低；
    OCR 也可能把标题与相邻文字合并成一行，因此再按覆盖率兜底。
    """
    expected_norm = norm(expected)
    if not expected_norm:
        return 0.0
    best_line = max(
        (ratio(line, expected) for line in text.splitlines() if line.strip()),
        default=0.0,
    )
    actual_norm = norm(text)
    match = SequenceMatcher(None, actual_norm, expected_norm).find_longest_match(
        0, len(actual_norm), 0, len(expected_norm)
    )
    return max(best_line, match.size / len(expected_norm))


def ocr(path: Path) -> tuple[str | None, str | None]:
    """返回 (OCR 文本, 错误信息)；失败时文本为 None，错误信息不参与相似度比对。"""
    try:
        scaled = Image.open(path).convert("RGB")
        scaled = scaled.resize((scaled.width * 2, scaled.height * 2), Image.LANCZOS)
        SCRATCH.mkdir(parents=True, exist_ok=True)
        tmp = SCRATCH / "_ocr.png"
        scaled.save(tmp)
        out = subprocess.run(
            ["tesseract", str(tmp), "stdout", "--psm", "6"],
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if out.returncode != 0:
            return None, f"tesseract exit {out.returncode}: {out.stderr.strip()[:200]}"
        return out.stdout.strip(), None
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def gold_share(path: Path) -> dict:
    im = Image.open(path).convert("RGB")
    hsv = np.asarray(im.convert("HSV"), dtype=np.uint8).astype(np.float32)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    # Warm-gold proxy for "casino gold dominance" on the final poster:
    # hue 20°–63° (PIL 0..255), sat/value >= 0.30. The strict D21-B mask is kept
    # as a secondary number because it only counts bright, highly saturated gold.
    warm = (h >= 14.0) & (h <= 45.0) & (s >= 76.5) & (v >= 76.5)
    strict = (h >= 24.8) & (h <= 39.0) & (s >= 114.75) & (v >= 127.5)
    return {"warm": round(float(warm.mean()), 4), "strict": round(float(strict.mean()), 4)}


def image_stats(path: Path) -> dict:
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / 255.0
    y = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    gray = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.float32)
    p = np.pad(gray, 1, mode="edge")
    lap = p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] - 4 * p[1:-1, 1:-1]
    return {
        "lumaMean": round(float(y.mean()), 4),
        "lumaStd": round(float(y.std()), 4),
        "sharpness": round(float(lap.var()), 4),
    }


def load_generation() -> dict:
    latest: dict[str, dict] = {}
    attempts: dict[str, int] = {}
    failures: dict[str, int] = {}
    if not LOGS.is_file():
        return {"latest": latest, "attempts": attempts, "failures": failures, "cost": 0.0}
    for line in LOGS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        ident = str(entry.get("id") or "")
        if not ident or ident.startswith("test-"):
            continue
        attempts[ident] = attempts.get(ident, 0) + 1
        if entry.get("paths"):
            latest[ident] = entry
        else:
            failures[ident] = failures.get(ident, 0) + 1
    cost = sum(float((entry.get("billing") or {}).get("cost") or 0) for entry in latest.values())
    return {"latest": latest, "attempts": attempts, "failures": failures, "cost": round(cost, 6)}


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    fit_path = SCRATCH / "fit.json"
    if not fit_path.is_file():
        raise SystemExit(f"missing {fit_path}; run fit.py first")
    fit = json.loads(fit_path.read_text(encoding="utf-8"))
    gen = load_generation()
    metrics = {"schemaVersion": 1, "games": {}, "generation": {"totalCostUsd": gen["cost"]}}

    if not isinstance(fit, dict):
        raise SystemExit(f"{fit_path} root must be an object; rerun fit.py")

    for game, data in manifest["games"].items():
        rows = []
        fit_rows = fit.get(game)
        if not isinstance(fit_rows, list):
            raise SystemExit(f"fit.json has no entries for {game}; rerun fit.py")
        if len(fit_rows) != len(data["posters"]):
            raise SystemExit(
                f"fit.json has {len(fit_rows)} entries for {game}, "
                f"manifest has {len(data['posters'])}; rerun fit.py"
            )
        fit_by_index = {}
        for item in fit_rows:
            index = item.get("index") if isinstance(item, dict) else None
            if not isinstance(index, int) or isinstance(index, bool):
                raise SystemExit(f"fit.json {game} entry lacks an integer index; rerun fit.py")
            if index in fit_by_index:
                raise SystemExit(f"fit.json has duplicate index {index} for {game}; rerun fit.py")
            fit_by_index[index] = item

        for entry in data["posters"]:
            idx = entry["index"]
            fitted = fit_by_index.get(idx)
            if fitted is None:
                raise SystemExit(f"fit.json missing {game} #{idx}; rerun fit.py")
            final = REPO / entry["final"]
            row = {
                "index": idx,
                "source": entry["source"],
                "current": entry["current"],
                "final": entry["final"],
                "headline": entry["headline"],
                "tagline": entry["tagline"],
                "fit": fitted,
            }
            # fit.py 对缺失 raw 记录 {"index": N, "missing": path}；此时不要测量可能残留的旧 final。
            if "missing" not in fitted and final.is_file():
                row["image"] = {"size": list(Image.open(final).size), **image_stats(final)}
                text, ocr_error = ocr(final)
                if text is None:
                    row["ocr"] = {"error": ocr_error or "ocr failed"}
                else:
                    row["ocr"] = {
                        "headlineRatio": round(best_line_ratio(text, entry["headline"]), 4),
                        "taglineRatio": round(best_line_ratio(text, entry["tagline"]), 4),
                        "headlineFound": norm(entry["headline"]) in norm(text),
                        "textHead": text[:260],
                    }
                if game == "casino":
                    gold = gold_share(final)
                    row["goldShare"] = gold["warm"]
                    row["goldStrict"] = gold["strict"]
            ident = f"{game}-{idx:02d}"
            latest = gen["latest"].get(ident, {})
            row["generation"] = {
                "seconds": latest.get("seconds"),
                "attempts": gen["attempts"].get(ident, 0),
                "failures": gen["failures"].get(ident, 0),
                "costUsd": round(float((latest.get("billing") or {}).get("cost") or 0), 6),
                "size": latest.get("size"),
                "model": latest.get("model"),
            }
            rows.append(row)
        metrics["games"][game] = {"game": data["game"], "category": data["category"], "posters": rows}

    for game, data in metrics["games"].items():
        rows = data["posters"]
        metrics["games"][game]["summary"] = {
            "generated": sum(1 for row in rows if "image" in row),
            "ocrAdvisoryOnly": True,
            "headlineOcrBest": max(
                [row.get("ocr", {}).get("headlineRatio") or 0 for row in rows], default=0
            ),
            "taglineOcrBest": max(
                [row.get("ocr", {}).get("taglineRatio") or 0 for row in rows], default=0
            ),
            "goldShareMin": round(min([row["goldShare"] for row in rows if "goldShare" in row]), 4)
            if any("goldShare" in row for row in rows)
            else None,
            "goldStrictMin": round(min([row["goldStrict"] for row in rows if "goldStrict" in row]), 4)
            if any("goldStrict" in row for row in rows)
            else None,
        }

    (SAMPLES / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"games": {g: d["summary"] for g, d in metrics["games"].items()}, "cost": gen["cost"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
