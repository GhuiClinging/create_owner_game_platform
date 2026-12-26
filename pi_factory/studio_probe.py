"""只接收开发容器 ID 和两项超时值。复制快照后在独立容器构建，浏览器不接入开发容器。"""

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

from pi_factory import engineering, game_preview, worker


def probe(container, build_seconds, test_seconds, limit=worker.LIMIT):
    if not re.fullmatch("[a-f0-9]{64}", container):
        raise ValueError("工作区无效")
    parent = os.getppid()
    reader = worker.Worker(limit=limit)
    reader.id = container
    files = reader.files()
    files.update({name: (worker.ENGINE / name).read_bytes() for name in worker.TEMPLATE})
    actions = engineering.check_files(files)
    with worker.Worker(limit=limit) as build:
        build.seed(files)
        # 试玩子进程仅接收超时参数，不读取宿主 .env 或管理库。
        site = build.verify(limits=(build_seconds, test_seconds))
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        tests = game_preview.verify_game(
            site,
            actions,
            folder,
            {"width": 390, "height": 844, "input": "touch"},
            lambda: os.getppid() != parent,
        )
        content = [
            {
                "type": "text",
                "text": f"构建和规则测试通过。每个视口完成 {len(actions)} 步。截图按视口和步骤标记。",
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
                "steps": len(actions),
                "sha256": game_preview.fingerprint(files),
                "replay": tests[0],
            },
        }


if __name__ == "__main__":
    try:
        print(json.dumps(probe(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))))
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({"error": str(exc)[:1600]}))
