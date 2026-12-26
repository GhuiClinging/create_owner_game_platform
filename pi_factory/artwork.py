"""正式工程专用图片。仅接收用户声明有权使用的静态位图，不传递原始元数据。"""

import base64
import hashlib
import json
from io import BytesIO

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, StrictBool


class Picture(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(pattern=r"^[A-Za-z0-9_-]{1,44}$")
    data: str = Field(min_length=4, max_length=2000000)
    authorized: StrictBool


def store(db, key, revision, image):
    if not image.authorized:
        raise ValueError("请先确认拥有素材使用权")
    try:
        raw = base64.b64decode(image.data, validate=True)
        with Image.open(BytesIO(raw), formats=("JPEG", "WEBP", "PNG")) as original:
            if getattr(original, "is_animated", False) or original.width * original.height > 8000000:
                raise ValueError
            picture = ImageOps.exif_transpose(original).convert("RGBA")
            picture.thumbnail((1600, 1600))
            picture.info.clear()
            out = BytesIO()
            picture.save(out, "WEBP", quality=90)
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("请使用不超过 800 万像素的单张 PNG、JPEG 或 WebP 图片") from exc
    data = out.getvalue()
    info = {
        "path": "assets/user-" + image.name + ".webp",
        "origin": "用户声明有使用权",
        "width": picture.width,
        "height": picture.height,
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    db.execute("INSERT INTO artwork VALUES (?,?,?,?)", (key, revision, json.dumps(info), data))
    return info,data


def collect(db, key, revision):
    catalog = {}
    for meta, data in db.execute(
        "SELECT metadata,content FROM artwork WHERE project=? AND revision<=? ORDER BY revision",
        (key, revision),
    ):
        item = json.loads(meta)
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("本地素材摘要不匹配")
        catalog[item["path"]] = (item, data)
    if sum(len(data) for _, data in catalog.values()) > 8 * 1024 * 1024:
        raise ValueError("本版图片超过 8 MiB，请用更小的同名图片替换")
    return catalog
