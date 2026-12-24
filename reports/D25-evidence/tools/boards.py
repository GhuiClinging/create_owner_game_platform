#!/usr/bin/env python3
"""D25：生成 before/after 对比图与 256x125 缩略图（读取同目录已提交的 manifest.json）。"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[3]
SAMPLES = REPO / "reports/D25-evidence/samples"
MANIFEST = Path(__file__).resolve().with_name("manifest.json")
BG = (18, 20, 28)
PANEL = (32, 35, 46)
BORDER = (78, 84, 102)
TEXT = (235, 238, 245)
MUTED = (160, 168, 184)
ACCENT = (232, 184, 96)


def font(size: int) -> ImageFont.FreeTypeFont:
    for path in (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def fit_panel(im: Image.Image, box: tuple[int, int]) -> Image.Image:
    w, h = box
    im = im.copy()
    im.thumbnail((w, h), Image.LANCZOS)
    panel = Image.new("RGB", (w, h), PANEL)
    panel.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return panel


def draw_panel(canvas: Image.Image, draw: ImageDraw.ImageDraw, path: Path, xy: tuple[int, int], box: tuple[int, int], label: str) -> None:
    x, y = xy
    w, h = box
    if path.is_file():
        panel = fit_panel(Image.open(path).convert("RGB"), box)
    else:
        panel = Image.new("RGB", box, (70, 30, 30))
        ImageDraw.Draw(panel).text((10, 10), "MISSING", fill=TEXT, font=font(18))
    canvas.paste(panel, (x, y))
    draw.rectangle((x - 1, y - 1, x + w, y + h), outline=BORDER, width=1)
    draw.text((x, y - 24), label, fill=MUTED, font=font(15))


def compare_game(game: str, data: dict) -> None:
    rows = data["posters"]
    margin = 24
    gap = 24
    src_w, cur_w, new_w = 350, 460, 460
    panel_h = 250
    header_h = 100
    row_h = 330
    width = margin * 2 + src_w + cur_w + new_w + gap * 2
    height = header_h + margin + len(rows) * row_h
    canvas = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(canvas)
    draw.text((margin, 16), f"{data['category']} / {data['game']} — before vs one-shot", fill=TEXT, font=font(24))
    draw.text((margin, 46), "same title/tagline; CASINO uses the exact same 5 source screenshots", fill=MUTED, font=font(15))
    for i, row in enumerate(rows):
        y = header_h + i * row_h
        draw.text((margin, y), f"{row['index']:02d}  {row['headline']}", fill=ACCENT, font=font(19))
        draw.text((margin + 42, y + 24), row["tagline"], fill=MUTED, font=font(14))
        top = y + 70
        x = margin
        draw_panel(canvas, draw, REPO / row["source"], (x, top), (src_w, panel_h), "SOURCE SCREENSHOT")
        x += src_w + gap
        draw_panel(canvas, draw, REPO / row["current"], (x, top), (cur_w, panel_h), "CURRENT (LAYERED)")
        x += cur_w + gap
        draw_panel(canvas, draw, REPO / row["final"], (x, top), (new_w, panel_h), "V1 (ONE-SHOT)")
    out = SAMPLES / f"compare-{game}.png"
    canvas.save(out, "PNG", optimize=True)
    print(f"wrote {out} {canvas.size}")


def overview(games: dict) -> None:
    margin = 24
    gap = 8
    tw, th = 256, 125
    label_h = 26
    section_h = 2 * (th + label_h) + 48
    width = margin * 2 + 5 * tw + 4 * gap
    height = margin * 2 + len(games) * section_h
    canvas = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(canvas)
    for gi, (game, data) in enumerate(games.items()):
        y0 = margin + gi * section_h
        draw.text((margin, y0), f"{data['category']} / {data['game']}", fill=ACCENT, font=font(20))
        for ri, key in enumerate(("current", "final")):
            label = "CURRENT" if key == "current" else "V1 ONE-SHOT"
            y = y0 + 30 + ri * (th + label_h)
            draw.text((margin, y), label, fill=MUTED, font=font(14))
            for pi, row in enumerate(data["posters"]):
                x = margin + pi * (tw + gap)
                path = REPO / row[key]
                if path.is_file():
                    panel = fit_panel(Image.open(path).convert("RGB"), (tw, th))
                else:
                    panel = Image.new("RGB", (tw, th), (70, 30, 30))
                canvas.paste(panel, (x, y + label_h))
                draw.rectangle((x - 1, y + label_h - 1, x + tw, y + label_h + th), outline=BORDER)
    out = SAMPLES / "compare-overview.png"
    canvas.save(out, "PNG", optimize=True)
    print(f"wrote {out} {canvas.size}")


def thumb_strip(games: dict) -> None:
    margin = 24
    gap = 6
    tw, th = 256, 125
    label_h = 24
    width = margin * 2 + 5 * tw + 4 * gap
    height = margin * 2 + len(games) * 2 * (th + label_h + 18)
    canvas = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(canvas)
    y = margin
    for game, data in games.items():
        for key, label in (("current", f"{data['category']} — CURRENT"), ("final", f"{data['category']} — V1")):
            draw.text((margin, y), label, fill=ACCENT, font=font(15))
            for pi, row in enumerate(data["posters"]):
                x = margin + pi * (tw + gap)
                path = REPO / row[key]
                panel = fit_panel(Image.open(path).convert("RGB"), (tw, th)) if path.is_file() else Image.new("RGB", (tw, th), (70, 30, 30))
                canvas.paste(panel, (x, y + label_h))
                draw.rectangle((x - 1, y + label_h - 1, x + tw, y + label_h + th), outline=BORDER)
            y += th + label_h + 18
    out = SAMPLES / "thumbnails-256x125.png"
    canvas.save(out, "PNG", optimize=True)
    print(f"wrote {out} {canvas.size}")


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    games = manifest["games"]
    for game, data in games.items():
        compare_game(game, data)
    overview(games)
    thumb_strip(games)


if __name__ == "__main__":
    main()
