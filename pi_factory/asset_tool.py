"""可信 pi 扩展的素材入口。授权与容器由宿主固定，参数仅含查询、素材 ID 和剪辑数值。"""

import json
import re
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pi_factory import asset_library, sound_edit

EDITS = {
    "audio_trim": {"start", "end"},
    "audio_adjust": {"gain", "speed", "pitch"},
    "audio_fade": {"fade_in", "fade_out"},
    "audio_mix": {"mix", "mix_gain", "offset"},
    "audio_loop": {"loop"},
}
TOOLS = ["asset_search", "asset_inspect", "asset_import", "audio_validate", *EDITS]


def describe(row):
    return {
        k: v
        for k, v in row.items()
        if k
        in (
            "id",
            "title",
            "tags",
            "description",
            "ext",
            "size",
            "kind",
            "model",
            "scope",
            "metadata",
            "sha",
        )
    }


def run(library, project, task, container, limit, op, ready, args):
    if op not in TOOLS or not isinstance(args, dict):
        raise ValueError("未知操作")
    if op == "asset_search":
        kind = args.get("kind", "")
        if kind not in ("", *asset_library.LABELS) or not isinstance(args.get("query", ""), str):
            raise ValueError("无效搜索条件")
        return library.search(args.get("query", "")[:160], kind, project=project, size=10)
    key = args.get("id")
    if not isinstance(key, str):
        raise ValueError("缺少编号")
    row = library.get(key, project)
    if op == "asset_inspect":
        return describe(row)
    if op == "audio_validate":
        if row["kind"] not in sound_edit.AUDIO:
            raise ValueError("需要音频")
        return sound_edit.analyze(library.read(row), row["ext"])
    if row["kind"] in sound_edit.AUDIO and not ready:
        raise ValueError("请先完成核心玩法试玩")
    if op == "asset_import":
        from pi_factory import studio_image

        asset = studio_image.put_asset(container, library.read(row), row["ext"], limit)
        library.record(key, project, task, "导入")
        return dict(asset=asset, model="library/" + key, edited=row["model"] == "local/edit")
    edit = args.get("edit")
    if not isinstance(edit, dict) or not edit or not edit.keys() <= EDITS[op]:
        raise ValueError("剪辑参数不匹配")
    if op == "audio_mix" and not edit.get("mix") or op == "audio_loop" and not edit.get("loop"):
        raise ValueError("缺少混音来源或交叠时长")
    body = asset_library.Derive(title=args.get("title") or row["title"], edit=edit)
    return describe(library.derive(key, body, project, task))


if __name__ == "__main__":
    try:
        _, container, limit, config, op, ready = sys.argv
        if not re.fullmatch("[a-f0-9]{64}", container):
            raise ValueError("容器无效")
        folder, project, task, excluded = json.loads(config)
        result = run(
            asset_library.Library(folder, exclude_task=excluded),
            project,
            task,
            container,
            int(limit),
            op,
            ready == "1",
            json.load(sys.stdin),
        )
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(
            json.dumps(
                {"error": str(exc)[:240] if type(exc) is ValueError else "请检查参数、授权或素材可用性"}
            )
        )
