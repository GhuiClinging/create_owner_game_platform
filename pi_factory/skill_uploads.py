"""管理库中的自定义文本 Skill。ZIP 只在内存解读，不展开到文件系统。"""

import base64
import binascii
import hashlib
import io
import re
import stat
import zipfile
import zlib
from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict, Field

from pi_factory import studio_config

MAX_MIB = 10
MAX_FILE = MAX_MIB * 1024 * 1024
MAX_TEXT = MAX_FILE
# Base64 每 3 字节编码为 4 个字符，另给文件名、标题和 JSON 结构留出空间。
MAX_ENCODED = ((MAX_FILE + 2) // 3) * 4
MAX_REQUEST = MAX_ENCODED + 8192


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    filename: str = Field(min_length=1, max_length=255)
    title: str = Field(default="", max_length=80)
    content: str = Field(min_length=1, max_length=MAX_ENCODED)


def initialize():
    with studio_config.database() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS uploaded_skills (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL)""")


def read_text(raw):
    if len(raw) > MAX_TEXT:
        raise ValueError(f"Skill 文本合计不能超过 {MAX_MIB} MiB")
    try:
        text = raw.decode("utf-8-sig").strip()
    except UnicodeDecodeError:
        raise ValueError("Skill 文档需要使用 UTF-8 编码") from None
    if "\x00" in text:
        raise ValueError("Skill 中不能包含二进制内容")
    return text


def archive(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
        if len(bundle.infolist()) > 128:
            raise ValueError("ZIP 最多包含 128 个条目")
        files = {}
        for item in bundle.infolist():
            name = item.orig_filename
            path = PurePosixPath(name)
            kind = stat.S_IFMT(item.external_attr >> 16)
            if (
                not path.name
                or path.is_absolute()
                or ".." in path.parts
                or ":" in name
                or "\\" in name
                or not name.isprintable()
                or item.flag_bits & 1
                or kind not in (0, stat.S_IFREG, stat.S_IFDIR)
            ):
                raise ValueError("压缩包包含不安全的路径、链接或加密条目")
            if item.is_dir() or "__MACOSX" in path.parts or path.name.startswith("._"):
                continue
            if path in files:
                raise ValueError("压缩包内有重复文件")
            files[path] = item
        roots = [p for p in files if p.name.lower() == "skill.md"]
        if len(roots) != 1:
            raise ValueError("每个 ZIP 请放一个 SKILL.md，可放在子目录中")
        entry = roots[0]
        refs = sorted(
            p
            for p in files
            if p.is_relative_to(entry.parent / "references") and p.suffix.lower() in (".md", ".txt")
        )
        if sum(files[p].file_size for p in [entry, *refs]) > MAX_TEXT:
            raise ValueError(f"Skill 文本合计不能超过 {MAX_MIB} MiB")

        def read(path):
            item = files[path]
            if item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError("请使用普通 ZIP 格式（存储或 Deflate）")
            with bundle.open(item) as stream:
                return read_text(stream.read(MAX_TEXT + 1))

        text = read(entry)
        if not text:
            raise ValueError("SKILL.md 不能为空")
        for ref in refs:
            text += f"\n\n## {ref.relative_to(entry.parent)}\n\n{read(ref)}"
        return text, entry.parent.name, len(refs), len(files) - len(refs) - 1


def store(upload):
    try:
        raw = base64.b64decode(upload.content, validate=True)
    except binascii.Error:
        raise ValueError("上传内容不完整") from None
    if len(raw) > MAX_FILE:
        raise ValueError(f"上传文件不能超过 {MAX_MIB} MiB")
    name = PurePosixPath(upload.filename)
    refs = ignored = 0
    if name.suffix.lower() == ".zip":
        try:
            text, folder, refs, ignored = archive(raw)
        except (zipfile.BadZipFile, EOFError, zlib.error, NotImplementedError, UnicodeError, OSError):
            raise ValueError("无法读取 ZIP，请检查压缩包是否完整") from None
    elif name.suffix.lower() == ".md":
        text, folder = read_text(raw), ""
    else:
        raise ValueError("请选择 Markdown 或 ZIP 文件")
    if not text or len(text.encode()) > MAX_TEXT:
        raise ValueError(f"Skill 内容不能为空或超过 {MAX_MIB} MiB")
    heading = re.search(r"^(?:name:|# )\s*([^\r\n]+)", text, re.MULTILINE)
    title = upload.title.strip() or (heading[1].strip() if heading else folder or name.stem)
    if not title.isprintable() or not title.strip():
        raise ValueError("请填写单行 Skill 名称")
    title = title[:80]
    key = "custom-" + hashlib.sha256(text.encode()).hexdigest()[:20]
    with studio_config.database() as db:
        added = db.execute("INSERT OR IGNORE INTO uploaded_skills VALUES (?,?,?)", (key, title, text))
        if not added.rowcount:
            raise ValueError("相同内容的 Skill 已存在")
    if documents([key]).get(key) != (title, text):
        raise studio_config.SaveMismatch
    return {"id": key, "title": title, "references": refs, "ignored": ignored}


def catalog():
    with studio_config.database() as db:
        return [
            dict(id=key, title=title, group="开发", origin="上传", custom=True)
            for key, title in db.execute("SELECT id,title FROM uploaded_skills ORDER BY rowid DESC")
        ]


def documents(keys):
    if not keys:
        return {}
    with studio_config.database() as db:
        placeholders = ",".join("?" for _ in keys)
        rows = db.execute(f"SELECT id,title,body FROM uploaded_skills WHERE id IN ({placeholders})", keys)
        return {key: (title, text) for key, title, text in rows}
