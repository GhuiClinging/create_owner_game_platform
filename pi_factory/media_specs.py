"""仅在查询或生成对应素材时读取公开能力目录，不加载管理库和模型密钥。"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pi_factory import models

    try:
        kind = sys.argv[1]
        if kind not in ("images", "videos"):
            raise ValueError("不支持的类型")
        print(json.dumps(models.media_options(SimpleNamespace(**json.loads(sys.argv[2])), kind)))
    except (ValueError, OSError, TypeError, AttributeError):
        print("[]")
