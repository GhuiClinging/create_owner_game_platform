#!/usr/bin/env python3
"""D25 验证阶段：生成 15 个 V1「整张一次生图」任务与提示词。

只写 reports/D25-evidence/tools/{jobs,manifest.json} 与 samples/prompts/，不碰生产代码。
tools/manifest.json 是后续 fit/measure/boards/build_check_fixtures 的输入。
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "reports/D25-evidence/tools"
JOBS = TOOLS / "jobs"
SAMPLES = REPO / "reports/D25-evidence/samples"

COMMON_TAIL = """Constraints:
- One poster, full bleed, no border, no letterbox, no frame around the whole canvas.
- No fake UI, no extra screens, no duplicated screen, no collage of multiple screenshots.
- No real currency symbols or banknotes; no real casino brands/logos; no real person likeness.
- No watermark, signature, logo, or artist mark.
- High-end commercial mobile-game store art, sharp, coherent lighting, no cutout halos.
- Avoid: {negatives}.
"""

PROMPT = """Use case: mobile game store marketing poster.
Asset type: {category} store listing poster, {index}/5 for "{game}".
Final output: 1024x500. Generate the full canvas at 1600x784; it will be center-cropped to 1024:500 and scaled afterward. Do not letterbox or add borders.

Input images:
- Image 1: the exact final-game screenshot for this poster. It is the only source of the game UI. Treat it as an edit target for the screen area, not as a style reference.

Primary request:
Create ONE single full-bleed marketing poster. The screen from Image 1 must be integrated into the poster as a flat, front-facing rectangle; do not build a separate layer, cutout, or collage.

Screen handling (must hold):
- Preserve the UI in Image 1 exactly: same layout, mode name, buttons, labels, numbers, icons, and visible text.
- Do not redraw, restyle, translate, crop, rotate, warp, curve, tilt, mirror, or stretch the UI.
- Do not add, remove, or rewrite any UI element; do not change any number; do not invent UI screens.
- Keep the screen axis-aligned and flat, with clean straight edges. No perspective, no rounded screen corners unless present in Image 1.
- If you cannot preserve the UI, leave the screen area flat and unadorned rather than inventing UI.
- Place the screen as {share}; keep UI text legible.

Composition:
{composition}

Art direction:
{style}; {palette}.
{category_direction}

Lighting/mood:
{lighting}

Text (verbatim, baked into this same image):
- Headline: "{headline}" — {headline_placement}, large, readable, commercial game key art.
- Tagline: "{tagline}" — directly below the headline, smaller, one line.
- Use exactly these words, capitalization and punctuation. No other text, letters, or numbers anywhere in the poster. Do not add labels, badges, stats, version numbers, or watermarks.

""" + COMMON_TAIL


CASINO_DIRECTION = (
    "CASINO direction: make the casino fantasy the dominant subject, not a background texture. "
    "The screen is the supporting second read. Gold coins and stacked casino chips must be prominent "
    "in the foreground; include at least three kinds of casino motifs; include the game-specific motif "
    "\"three-card fan / central pot chip stack\". Metallic gold is allowed and required for coins and "
    "chips (hue 35-55 degrees, bright specular highlights, white chip edge stripes). At 256x125 the "
    "first read must be \"casino\"; the screen is second."
)
ARCADE_DIRECTION = (
    "ARCADE direction: the painted gold-rush world is the main subject; the screen is a clean flat "
    "panel inside it. Include mining motifs: timber mine shaft, ore cart, iron hook/crane, lantern, "
    "gold ore, dust. No casino elements, no neon sci-fi."
)
PUZZLE_DIRECTION = (
    "PUZZLE direction: the screen is a portrait phone-like panel on the left, never stretched. The "
    "right side is a vertical fantasy-crystal world: glowing rune crystals, vault architecture, "
    "magical depth. Keep the screen's portrait aspect; no horizontal stretch or rotation."
)

GAMES = {
    "casino": {
        "game": "Marwar Court",
        "category": "CASINO",
        "style": "layered paper cutouts, stacked depth with soft drop shadows, visible paper fibers, clean cut edges",
        "palette": "burnished copper, verdigris teal, graphite shadows; polished metallic gold casino coins with bright specular highlights, rich casino chips with white edge stripes",
        "category_direction": CASINO_DIRECTION,
        "lighting": "dramatic casino spotlight, warm gold key light against copper/teal shadows, volumetric haze, polished paper-cut layers",
        "negatives": (
            "extra text, gibberish letters, third text line, badges, stats, version numbers, watermark, "
            "logo, signature, fake UI, invented buttons, invented numbers, duplicated screen, collage, "
            "multiple screens, tilted or curved screen, stretched UI, real money symbols, banknotes, "
            "roulette wheel, dice cup, real casino brand, photorealistic real person"
        ),
        "posters": [
            {
                "source": "reports/D25-evidence/samples/sources/casino/01.png",
                "current": "reports/D25-evidence/samples/baseline/casino/01.png",
                "headline": "MARWAR COURT",
                "tagline": "Three cards decide the court",
                "share": "about 35% of the poster area",
                "composition": (
                    "Screen on the right, about 35% of the poster, flat and front-facing. Left side: "
                    "towering stacks of casino chips and a cascade of gold coins. Foreground chips and "
                    "coins overlap the screen's lower-left frame without covering the UI. Dark teal/copper "
                    "palace atmosphere."
                ),
                "headline_placement": "upper area on the left, opposite the screen",
            },
            {
                "source": "reports/D25-evidence/samples/sources/casino/02.png",
                "current": "reports/D25-evidence/samples/baseline/casino/02.png",
                "headline": "MARWAR COURT",
                "tagline": "Rajasthan's royal card table",
                "share": "about 32% of the poster area",
                "composition": (
                    "Screen low-center, about 32%, flat and front-facing. Gold coin rain falls from the top "
                    "edge around and behind the screen, with a dense pile of coins and chips along the "
                    "bottom. The screen remains unobstructed."
                ),
                "headline_placement": "upper right, above the coin rain",
            },
            {
                "source": "reports/D25-evidence/samples/sources/casino/03.png",
                "current": "reports/D25-evidence/samples/baseline/casino/03.png",
                "headline": "MARWAR COURT",
                "tagline": "Claim the mirrored hall prize",
                "share": "about 32% of the poster area",
                "composition": (
                    "Screen on the left, about 32%, flat and front-facing. Right side: a jackpot light "
                    "explosion with gold coins and chips flying outward; sparks and glow cross the screen "
                    "frame but not the UI."
                ),
                "headline_placement": "upper left, above the screen",
            },
            {
                "source": "reports/D25-evidence/samples/sources/casino/04.png",
                "current": "reports/D25-evidence/samples/baseline/casino/04.png",
                "headline": "MARWAR COURT",
                "tagline": "Blind, see, raise, show",
                "share": "about 34% of the poster area",
                "composition": (
                    "Screen center, about 34%, flat and front-facing. An enormous fan of ornate playing "
                    "cards spreads behind it, edges extending beyond the top and bottom; chips and coins "
                    "stack in front along the bottom."
                ),
                "headline_placement": "upper right, clear of the card fan",
            },
            {
                "source": "reports/D25-evidence/samples/sources/casino/05.png",
                "current": "reports/D25-evidence/samples/baseline/casino/05.png",
                "headline": "MARWAR COURT",
                "tagline": "Five chapters of the durbar",
                "share": "about 30% of the poster area",
                "composition": (
                    "Screen centered like a trophy on top of a mountain of gold coins and chips, about 30%, "
                    "flat and front-facing. Two tall chip towers frame it left and right; warm gold rim "
                    "light."
                ),
                "headline_placement": "upper center, above the screen",
            },
        ],
    },
    "arcade": {
        "game": "Coyote Mesa 1849",
        "category": "ARCADE",
        "style": "thick painterly strokes, cinematic lighting, dramatic depth, oil finish",
        "palette": "dune ochre, sand gold, terracotta, dusty haze",
        "category_direction": ARCADE_DIRECTION,
        "lighting": "golden-hour dust haze, warm ochre key light, deep umber shadows, cinematic depth",
        "negatives": (
            "extra text, gibberish, badges, stats, watermark, logo, fake UI, invented buttons, "
            "duplicated screen, collage, tilted or curved screen, stretched UI, casino chips, neon sci-fi, "
            "photorealistic photo"
        ),
        "posters": [
            {
                "source": "reports/D25-evidence/samples/sources/arcade/01.png",
                "current": "reports/D25-evidence/samples/baseline/arcade/01.png",
                "headline": "COYOTE MESA 1849",
                "tagline": "Seven posts on one dusty trail. Light them all.",
                "share": "about 36% of the poster area",
                "composition": (
                    "Screen on the left, about 36%, flat and front-facing, with a clean rectangular edge "
                    "(no phone bezel). Right side: a painted lone prospector on a mesa at dusk, rope and "
                    "pickaxe, dust haze."
                ),
                "headline_placement": "lower left, below the screen",
            },
            {
                "source": "reports/D25-evidence/samples/sources/arcade/02.png",
                "current": "reports/D25-evidence/samples/baseline/arcade/02.png",
                "headline": "SWING, DROP, HAUL",
                "tagline": "Tap to drop the hook. Heavy ore pays slow - pick your moment.",
                "share": "about 38% of the poster area",
                "composition": (
                    "Screen centered, about 38%, flat and front-facing. Right foreground: a giant iron hook "
                    "and winch crane; gold ore glints in the dirt; dust and warm rim light."
                ),
                "headline_placement": "lower left, clear of the screen",
            },
            {
                "source": "reports/D25-evidence/samples/sources/arcade/03.png",
                "current": "reports/D25-evidence/samples/baseline/arcade/03.png",
                "headline": "PROSPECTOR RUN",
                "tagline": "Four claims, a clock on every one. Clear them all.",
                "share": "about 36% of the poster area",
                "composition": (
                    "Screen on the left, about 36%, flat and front-facing. Right side: timber mine shaft, "
                    "hanging lantern, ore cart, deep shaft shadows."
                ),
                "headline_placement": "lower left, below the screen",
            },
            {
                "source": "reports/D25-evidence/samples/sources/arcade/04.png",
                "current": "reports/D25-evidence/samples/baseline/arcade/04.png",
                "headline": "ASSAY BLITZ",
                "tagline": "One bell, one shaft, double pay and a fast hook.",
                "share": "about 38% of the poster area",
                "composition": (
                    "Screen centered, about 38%, flat and front-facing. Right side: a huge brass assay bell "
                    "and gears, sparks and dust; double-pay energy."
                ),
                "headline_placement": "lower left, clear of the screen",
            },
            {
                "source": "reports/D25-evidence/samples/sources/arcade/05.png",
                "current": "reports/D25-evidence/samples/baseline/arcade/05.png",
                "headline": "FIVE STANDING CAMPAIGNS",
                "tagline": "Haul orders, supply rounds, vigils and the long survey.",
                "share": "about 38% of the poster area",
                "composition": (
                    "Screen on the left, about 38%, flat and front-facing. Right side: a canvas notice-camp "
                    "tent, hanging lantern, campaign ledgers, dusk mesa."
                ),
                "headline_placement": "lower left, below the screen",
            },
        ],
    },
    "puzzle": {
        "game": "Prism Relic",
        "category": "PUZZLE",
        "style": "polished 3D fantasy game art, glossy crystal surfaces, glowing runes, cinematic depth",
        "palette": "deep violet, magenta, cyan, warm gold accents",
        "category_direction": PUZZLE_DIRECTION,
        "lighting": "magical violet/cyan rim light, glowing crystal bounce, deep space shadows, polished 3D",
        "negatives": (
            "extra text, gibberish, badges, stats, watermark, logo, fake UI, invented buttons, "
            "duplicated screen, collage, tilted or curved screen, stretched UI, horizontal phone, "
            "low-poly, flat vector, muddy colors"
        ),
        "posters": [
            {
                "source": "reports/D25-evidence/samples/sources/puzzle/01.png",
                "current": "reports/D25-evidence/samples/baseline/puzzle/01.png",
                "headline": "PRISM RELIC",
                "tagline": "Match the rune crystals, wake the vault",
                "share": "about 30% of the poster width",
                "composition": (
                    "Portrait screen as a phone-like vertical panel on the left, about 30% of the poster "
                    "width, fully visible and undistorted. Right side: the crystal heroine and a glowing "
                    "vault arch, deep violet/cyan fantasy."
                ),
                "headline_placement": "right side, upper-middle",
            },
            {
                "source": "reports/D25-evidence/samples/sources/puzzle/02.png",
                "current": "reports/D25-evidence/samples/baseline/puzzle/02.png",
                "headline": "RELIC RUN",
                "tagline": "Score attack - reach 1200 points in 24 moves",
                "share": "about 30% of the poster width",
                "composition": (
                    "Portrait screen as a phone-like vertical panel on the left, about 30% width. Right "
                    "side: a giant glowing gem board / cascade of rune crystals, magenta and cyan."
                ),
                "headline_placement": "right side, upper-middle",
            },
            {
                "source": "reports/D25-evidence/samples/sources/puzzle/03.png",
                "current": "reports/D25-evidence/samples/baseline/puzzle/03.png",
                "headline": "STARFALL TRIAL",
                "tagline": "Gather the rune order before the star sand runs out",
                "share": "about 30% of the poster width",
                "composition": (
                    "Portrait screen as a phone-like vertical panel on the left, about 30% width. Right "
                    "side: a giant hourglass full of star sand and rune crystals, magenta/violet."
                ),
                "headline_placement": "right side, upper-middle",
            },
            {
                "source": "reports/D25-evidence/samples/sources/puzzle/04.png",
                "current": "reports/D25-evidence/samples/baseline/puzzle/04.png",
                "headline": "ASTRAL ALTAR",
                "tagline": "Five local activities, real rewards",
                "share": "about 30% of the poster width",
                "composition": (
                    "Portrait screen as a phone-like vertical panel on the left, about 30% width. Right "
                    "side: an ornate treasure chest on a crystal altar, gold and magenta light."
                ),
                "headline_placement": "right side, upper-middle",
            },
            {
                "source": "reports/D25-evidence/samples/sources/puzzle/05.png",
                "current": "reports/D25-evidence/samples/baseline/puzzle/05.png",
                "headline": "ENDLESS DESCENT",
                "tagline": "Descend as deep as the vault allows",
                "share": "about 30% of the poster width",
                "composition": (
                    "Portrait screen as a phone-like vertical panel on the left, about 30% width. Right "
                    "side: a vertical crystal cavern descending into depth, cyan/violet glow."
                ),
                "headline_placement": "right side, upper-middle",
            },
        ],
    },
}


def build_prompt(game_key: str, index: int, item: dict) -> str:
    game = GAMES[game_key]
    return PROMPT.format(
        category=game["category"],
        index=index,
        game=game["game"],
        share=item["share"],
        composition=item["composition"],
        style=game["style"],
        palette=game["palette"],
        category_direction=game["category_direction"],
        lighting=game["lighting"],
        headline=item["headline"],
        headline_placement=item["headline_placement"],
        tagline=item["tagline"],
        negatives=game["negatives"],
    )


def main() -> None:
    JOBS.mkdir(parents=True, exist_ok=True)
    manifest = {"schemaVersion": 1, "games": {}}
    for game_key, game in GAMES.items():
        jobs = []
        prompt_dir = SAMPLES / "prompts" / game_key
        prompt_dir.mkdir(parents=True, exist_ok=True)
        entries = []
        for index, item in enumerate(game["posters"], start=1):
            prompt = build_prompt(game_key, index, item)
            name = f"{index:02d}"
            (prompt_dir / f"{name}.txt").write_text(prompt, encoding="utf-8")
            jobs.append(
                {
                    "id": f"{game_key}-{name}",
                    "prompt": prompt,
                    "image": [item["source"]],
                    "size": "1600x784",
                    "outputDir": f"reports/D25-evidence/samples/raw/{game_key}",
                    "filename": name,
                    "skipIfExists": True,
                }
            )
            entries.append(
                {
                    "index": index,
                    "name": name,
                    "source": item["source"],
                    "current": item["current"],
                    "headline": item["headline"],
                    "tagline": item["tagline"],
                    "composition": item["composition"],
                    "prompt": f"reports/D25-evidence/samples/prompts/{game_key}/{name}.txt",
                    "raw": f"reports/D25-evidence/samples/raw/{game_key}/{name}.png",
                    "final": f"reports/D25-evidence/samples/final/{game_key}/{name}.png",
                }
            )
        path = JOBS / f"jobs-v1-{game_key}.json"
        path.write_text(json.dumps({"jobs": jobs}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifest["games"][game_key] = {
            "game": game["game"],
            "category": game["category"],
            "posters": entries,
        }
        print(f"wrote {path} ({len(jobs)} jobs)")
    (TOOLS / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {TOOLS / 'manifest.json'}")


if __name__ == "__main__":
    main()
