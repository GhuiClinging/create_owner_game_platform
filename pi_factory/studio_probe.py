"""复制快照后独立构建，回放开发自测和宿主指定的独立用例。浏览器不接入开发容器。"""

import base64
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from PIL import Image

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pi_factory import engineering, game, game_preview, quality, worker, studio_live


def probe(container, build_seconds, test_seconds, limit=worker.LIMIT, *, check=None):
    if not re.fullmatch("[a-f0-9]{64}", container):
        raise ValueError("工作区无效")
    parent = os.getppid()
    reader = worker.Worker(limit=limit)
    reader.id = container
    files = reader.files()
    files.update({name: (worker.ENGINE / name).read_bytes() for name in worker.TEMPLATE})
    if check:
        quality.apply_rules(files, check.get("ruleChecks"))
    actions = engineering.check_files(files)
    with worker.Worker(limit=limit) as build:
        build.seed(files)
        # 试玩子进程仅接收超时参数，不读取宿主 .env 或管理库。
        site = build.verify(limits=(build_seconds, test_seconds))
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        try:
            tests = game_preview.verify_game(
                site,
                actions,
                folder,
                {"width": 390, "height": 844, "input": "touch"},
                lambda: os.getppid() != parent,
                cases=[check["case"]] if check else [],
            )
        except game_preview.PlayError as exc:
            if check and str(exc).startswith("qa-1-"):
                raise game_preview.PlayError(f"qa-{check['number']}-{str(exc)[5:]}") from exc
            raise
        quality.shared_modules(build.tested, tests, (check or {}).get("ruleChecks"))
        tests = [test for test in tests if not test.get("case")]
        checked = f"独立用例 qa-{check['number']} 也已通过。" if check else ""
        content = [
            {
                "type": "text",
                "text": f"构建和规则测试通过。每个视口完成 {len(actions)} 步。{checked}截图按视口和步骤标记。",
            }
        ]
        for test in tests:
            for step in game_preview.sample_steps(test["steps"]):
                key = f"{test['view']}-{step}"
                data = io.BytesIO()
                with Image.open(folder / (key + ".png")) as img:
                    img.thumbnail((800, 800))
                    img.convert("RGB").save(data, "JPEG", quality=78)
                content.extend(
                    [
                        {"type": "text", "text": key},
                        {
                            "type": "image",
                            "mimeType": "image/jpeg",
                            "data": base64.b64encode(data.getvalue()).decode(),
                        },
                    ]
                )
        return {
            "content": content,
            "details": {
                "views": len(tests),
                "checkedCase": check["number"] if check else None,
                "steps": len(actions),
                "sha256": game_preview.fingerprint(files),
                "replay": tests[0],
            },
        }


if __name__ == "__main__":
    try:
        # 只读宿主在 pi 临时目录中写入的用例，开发容器不能修改此文件。
        path = Path("probe-case.json")
        check = json.loads(path.read_bytes()) if path.is_file() else None
        def publish(frame, caption):
            # 使用宿主 pi 的一次性工作目录，不进开发容器或工程包。
            if check and caption.startswith("qa-1-"):
                caption = f"qa-{check['number']}-{caption[5:]}"
            try:
                game.save(Path("probe-frame.json"), {"frame":frame, "caption":"开发自测 · "+caption})
            except OSError:
                pass  # 截图通知失败不改变验收结果。
        studio_live.relay.set(publish)
        print(json.dumps(probe(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), check=check)))
    except game_preview.PlayError as exc:
        print(json.dumps({"error": "自测未通过：" + str(exc)[:1500]}))
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({"error": str(exc)[:1600]}))
