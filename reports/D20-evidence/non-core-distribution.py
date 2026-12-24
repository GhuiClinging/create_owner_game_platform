#!/usr/bin/env python3
"""D20-C 立项依据：非核心轴的实测使用分布（一次性脚本，只读、确定性）。

在真实池 + 真实历史下，用 ``design.allocate`` 对全部已注册玩法做交错分配直到耗尽
（与 ``design audit --interleaved`` 同一顺序、同一规则），统计每个玩法实际拿到的
``progression_meta`` / ``store_presentation`` / ``font_trio`` 分布。

不写 ``state/``、不改任何池文件；在相同 pools / state / 字体库下两次运行输出逐字节一致。
输出不含本机绝对路径；``fonts_available`` 是本次运行实际使用的字体库快照，换字体库后分布可能变化。

用法::

    PY reports/D20-evidence/non-core-distribution.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pi_factory import design, registry  # noqa: E402

OUTPUT = Path(__file__).resolve().parent / "non-core-distribution.json"
NON_CORE_AXES = ("progression_meta", "store_presentation", "font_trio")


def _game_pairs(registry_path: Path | None = None) -> list[tuple[str, str]]:
    registered = registry.load_registry(registry_path)
    return [(game.id, game.orientation.lower()) for game in registered.games]


def _simulate(pools: dict, pairs: list[tuple[str, str]], history: list[dict], fonts: set[str] | None) -> dict:
    """按 ``pairs`` 顺序轮转分配直到全部耗尽，记录每包的非核心轴 id。

    与 ``design.simulate_interleaved`` 的推进顺序一致；这里额外保留非核心轴。
    """

    orientation_of = {game_id: orientation for game_id, orientation in pairs}
    records = [dict(item) for item in history]
    base = design._history_base_time(history)
    picks: dict[str, list[dict]] = {game_id: [] for game_id, _ in pairs}
    remaining = [game_id for game_id, _ in pairs]
    index = 0
    while remaining:
        progressed = False
        for game_id in list(remaining):
            try:
                allocation = design.allocate(
                    pools,
                    game_id=game_id,
                    history=records,
                    orientation=orientation_of[game_id],
                    available_fonts=fonts,
                )
            except design.DesignError as exc:
                if exc.code != design.ERROR_ALLOCATION_EXHAUSTED:
                    raise
                remaining.remove(game_id)
                continue
            axes = allocation["axes"]
            records.append(
                design._shadow_record(
                    task_id=f"__non-core-{index}",
                    game_id=game_id,
                    at=design._shadow_at(base, index + 1),
                    axes=axes,
                    source="measured",
                )
            )
            picks[game_id].append({axis: axes[axis]["id"] for axis in NON_CORE_AXES})
            index += 1
            progressed = True
        if not progressed:
            break
    return picks


def _axis_stats(picks: list[dict], axis: str, pool_ids: list[str]) -> dict:
    total = len(picks)
    counts = {value: 0 for value in pool_ids}
    for pick in picks:
        counts[pick[axis]] = counts.get(pick[axis], 0) + 1
    shares = {value: (count / total if total else 0.0) for value, count in counts.items()}
    used = {value: count for value, count in counts.items() if count}
    return {
        "total": total,
        "used_values": len(used),
        "unused_values": [value for value in pool_ids if not counts[value]],
        "max_share": max(shares.values()) if shares else 0.0,
        "min_share_used": min((count / total for count in used.values()), default=0.0) if total else 0.0,
        "counts": counts,
        "shares": shares,
    }


def build(registry_path: Path | None = None, state_dir: Path | str | None = None) -> dict:
    pools = design.load_pools()
    history = design.load_history(state_dir if state_dir is not None else design.config.repo_root() / "state")
    environment = design._load_environment_quiet(None)
    fonts: set[str] | None = (
        design.installed_font_families(design._font_library_dir(environment)) if environment is not None else None
    )
    pairs = _game_pairs(registry_path)
    picks = _simulate(pools, pairs, history, fonts)

    pool_ids = {
        "progression_meta": [item["id"] for item in pools.get("progressions") or []],
        "store_presentation": [item["id"] for item in pools.get("store_presentations") or []],
        "font_trio": [item["id"] for item in pools.get("font_trios") or []],
    }
    games: dict[str, dict] = {}
    for game_id, orientation in pairs:
        rows = picks[game_id]
        games[game_id] = {
            "orientation": orientation,
            "packs": len(rows),
            "axes": {axis: _axis_stats(rows, axis, pool_ids[axis]) for axis in NON_CORE_AXES},
            "sequence": rows,
        }
    return {
        "pools": {"sha256": design.pools_sha256()},
        "state": {"records": len(history)},
        "fonts_available": sorted(fonts) if fonts is not None else None,
        "games": games,
        "totals": {"packs": sum(info["packs"] for info in games.values())},
    }


def main() -> int:
    payload = build()
    rounded = _round(payload)
    OUTPUT.write_text(json.dumps(rounded, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"ok": True, "output": str(OUTPUT.relative_to(ROOT)), "totals": rounded["totals"]},
            ensure_ascii=False,
        )
    )
    return 0


def _round(payload: dict) -> dict:
    """占比保留 4 位小数，保证输出稳定且可读。"""

    for info in payload["games"].values():
        for stats in info["axes"].values():
            stats["max_share"] = round(stats["max_share"], 4)
            stats["min_share_used"] = round(stats["min_share_used"], 4)
            stats["shares"] = {value: round(share, 4) for value, share in stats["shares"].items()}
    return payload


if __name__ == "__main__":
    sys.exit(main())
