"""全局对象存储。索引固定在本机，新写入读取当前设置，读取已有对象按入库时的位置。"""

import hashlib
import json
import mimetypes
import os
import re
import secrets
import uuid
from contextlib import closing
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from pi_factory import studio_config

OSS_DIRECTORIES = {
    "image": "images",
    "video": "videos",
    "music": "musics",
    "effect": "sounds",
    "resource": "others",
}
PROJECT_DIRECTORIES = {
    "packages": "交付包",
    "previews": "试玩版本",
    "checkpoints": "工程检查点",
    "evidence": "验收证据",
}


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    backend: Literal["local", "oss"] = "local"
    local_dir: str = Field(default="", max_length=128)
    region: str = Field(default="", max_length=64)
    bucket: str = Field(default="", max_length=63)
    endpoint: str = Field(default="", max_length=160)
    prefix: str = Field(default="chuangyou", max_length=128)


class StoredTarget(Target):
    # 只保存在每个对象的索引中。旧记录没有此字段，仍使用原来的分类名。
    object_key: str = ""

    def key_for(self, name):
        return self.object_key or "/".join(filter(None, (self.prefix, name)))


class Settings(Target):
    revision: int = Field(ge=0)
    access_key: SecretStr = SecretStr("")
    secret_key: SecretStr = SecretStr("")


def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS storage_settings(id INTEGER PRIMARY KEY, target TEXT, revision INTEGER);
    CREATE TABLE IF NOT EXISTS storage_secrets(profile TEXT PRIMARY KEY, payload BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS storage_objects(name TEXT PRIMARY KEY, target TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS project_objects(
      name TEXT PRIMARY KEY, target TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL);
    """)


def profile(target):
    return target.region + "/" + target.bucket


def validate(target):
    for path in (target.local_dir, target.prefix):
        if path and not re.fullmatch(r"[\w-]+(?:/[\w-]+)*", path):
            raise ValueError("目录只允许文字、数字、下划线和短横线，按 / 分级")
    if target.bucket and not re.fullmatch("[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", target.bucket):
        raise ValueError("请检查 Bucket 名称，不要填写网址")
    if target.region and not re.fullmatch("[a-z][a-z0-9-]{1,62}", target.region):
        raise ValueError("请填写地域 ID，例如 cn-hangzhou")
    if target.endpoint and target.endpoint not in (
        f"https://oss-{target.region}.aliyuncs.com",
        f"https://oss-{target.region}-internal.aliyuncs.com",
    ):
        raise ValueError("只支持与地域匹配的阿里云 OSS 公网或内网 HTTPS Endpoint")
    if target.backend == "oss" and not (target.region and target.bucket):
        raise ValueError("启用 OSS 需填写 Bucket 和地域")


def active(db):
    row = db.execute("SELECT target,revision FROM storage_settings WHERE id=1").fetchone()
    return (Target.model_validate_json(row[0]), row[1]) if row else (Target(), 0)


def status(library):
    with library.db() as db:
        target, revision = active(db)
        configured = db.execute(
            "SELECT 1 FROM storage_secrets WHERE profile=?", (profile(target),)
        ).fetchone()
    return dict(
        **target.model_dump(),
        revision=revision,
        configured=bool(configured),
        local_root=str(library.folder),
        directories=OSS_DIRECTORIES,
        project_directories=PROJECT_DIRECTORIES,
    )


def master(folder, create=False):
    path = folder / "storage.key"
    if create and not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(secrets.token_bytes(32))
            out.flush()
            os.fsync(out.fileno())
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("素材库加密文件不可用，请检查 storage.key 与文件权限")
    key = path.read_bytes()
    if len(key) != 32:
        raise ValueError("素材库加密文件损坏，请检查备份")
    return key


def encrypt(folder, name, pair):
    from Crypto.Cipher import AES

    nonce = secrets.token_bytes(12)
    cipher = AES.new(master(folder, True), AES.MODE_GCM, nonce=nonce)
    cipher.update(name.encode())
    ciphertext, tag = cipher.encrypt_and_digest(json.dumps(pair).encode())
    return nonce + tag + ciphertext


def credentials(library, target):
    from Crypto.Cipher import AES

    name = profile(target)
    with library.db() as db:
        row = db.execute("SELECT payload FROM storage_secrets WHERE profile=?", (name,)).fetchone()
    if not row:
        raise ValueError("请先为该 Bucket 填写两项密钥")
    try:
        data = row[0]
        cipher = AES.new(master(library.folder), AES.MODE_GCM, nonce=data[:12])
        cipher.update(name.encode())
        return json.loads(cipher.decrypt_and_verify(data[28:], data[12:28]))
    except (OSError, ValueError, TypeError):
        raise ValueError("无法读取 OSS 凭据，请核对素材库加密文件与备份") from None


def save(library, body):
    target = Target.model_validate(body.model_dump(exclude={"revision", "access_key", "secret_key"}))
    target.endpoint = target.endpoint.rstrip("/")
    target.prefix = target.prefix.strip("/")
    validate(target)
    pair = [body.access_key.get_secret_value().strip(), body.secret_key.get_secret_value().strip()]
    if any(pair) and (
        not all(pair)
        or not target.bucket
        or not target.region
        or any(len(x) > 512 or not x.isascii() or not x.isprintable() for x in pair)
    ):
        raise ValueError("请填写 Bucket、地域和成对的 AccessKey ID 与 Secret")
    with library.db() as db:
        db.execute("BEGIN IMMEDIATE")
        if active(db)[1] != body.revision:
            raise ValueError("存储配置已变化，请刷新后再保存")
        if all(pair):
            name = profile(target)
            if db.execute("SELECT 1 FROM storage_secrets LIMIT 1").fetchone():
                master(library.folder)
            sealed = encrypt(library.folder, name, pair)
            db.execute("INSERT OR REPLACE INTO storage_secrets VALUES(?,?)", (name, sealed))
        elif target.backend == "oss":
            credentials(library, target)
        db.execute(
            "INSERT OR REPLACE INTO storage_settings VALUES(1,?,?)",
            (target.model_dump_json(), body.revision + 1),
        )
    checked = status(library)
    if checked["revision"] != body.revision + 1 or any(
        checked[k] != v for k, v in target.model_dump().items()
    ):
        raise studio_config.SaveMismatch
    if all(pair) and credentials(library, target) != pair:
        raise studio_config.SaveMismatch
    return checked


def client(library, target):
    import alibabacloud_oss_v2 as oss

    validate(target)
    access, secret = credentials(library, target)
    return oss.Client(
        oss.config.Config(
            region=target.region,
            endpoint=target.endpoint or f"https://oss-{target.region}.aliyuncs.com",
            credentials_provider=oss.credentials.StaticCredentialsProvider(access, secret),
            # 仅 OSS 走直连，避免本机模型代理影响北京等地域的上传与下载。
            proxy_host={"https": "", "http": "", "all": ""},
            enabled_redirect=False,
            connect_timeout=5,
            readwrite_timeout=30,
            retry_max_attempts=2,
        )
    )


def check_bucket(library):
    import alibabacloud_oss_v2 as oss

    with library.db() as db:
        target, _ = active(db)
    if not target.region or not target.bucket:
        raise ValueError("请先保存 OSS 配置")
    try:
        client(library, target).get_bucket_info(oss.GetBucketInfoRequest(bucket=target.bucket))
    except Exception:
        raise ValueError("无法读取 Bucket 信息，请检查网络、地域、密钥和 GetBucketInfo 权限") from None


def local_path(library, target, name):
    path = library.folder / target.local_dir / name
    if path.resolve() != path or not path.is_relative_to(library.folder):
        raise ValueError("素材路径异常")
    return path


def name_for(row):
    name = row["kind"] + "/" + row["sha"] + "." + row["ext"]
    if not re.fullmatch(r"[a-z]+/[0-9a-f]{64}\.[a-z0-9]+", name):
        raise ValueError("素材路径异常")
    return name


def target_for(library, name):
    with library.db() as db:
        row = db.execute("SELECT target FROM storage_objects WHERE name=?", (name,)).fetchone()
    return StoredTarget.model_validate_json(row[0]) if row else StoredTarget()


def remove(library, row):
    """仅允许删除该摘要对应的素材文件。沿用入库时的目录，兼容旧分类路径。"""
    name = name_for(row)
    target = target_for(library, name)
    validate(target)
    if row["kind"] not in OSS_DIRECTORIES:
        raise ValueError("素材类别异常")
    if target.backend == "local":
        path = local_path(library, target, name)
        try:
            if path.exists():
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha"]:
                    raise ValueError("本地文件与入库内容不同，已跳过")
                path.unlink()
            path.lstat()
        except FileNotFoundError:
            return
        except OSError:
            raise ValueError("本地文件删除失败，请检查目录权限") from None
        raise ValueError("本地文件仍存在")

    import alibabacloud_oss_v2 as oss

    key = target.key_for(name)
    folder = OSS_DIRECTORIES[row["kind"]]
    allowed = {"/".join(filter(None, (target.prefix, part))) for part in (name, folder + "/" + name.split("/")[1])}
    if key not in allowed:
        raise ValueError("OSS 对象路径与素材不匹配")
    try:
        service = client(library, target)
        meta = service.get_object_meta(oss.GetObjectMetaRequest(bucket=target.bucket, key=key))
    except oss.exceptions.OperationError as exc:
        cause = exc.unwrap()
        if isinstance(cause, oss.exceptions.ServiceError) and (
            cause.code == "NoSuchKey" or (cause.status_code == 404 and cause.code == "BadErrorResponse")
        ):
            return  # 已删除但索引未提交，允许重新核对。
        raise ValueError("OSS 文件状态查询失败，请检查连接和读取权限") from None
    except Exception:
        raise ValueError("无法读取 OSS 文件信息，请检查连接与密钥") from None
    if meta.content_length != row["size"]:
        raise ValueError("OSS 文件大小与入库记录不同，已跳过")
    try:
        # 开启版本控制时必须指定版本，避免仅创建删除标记。不清理其他历史版本。
        result = service.delete_object(oss.DeleteObjectRequest(bucket=target.bucket, key=key, version_id=meta.version_id))
        remains = result.delete_marker or service.is_object_exist(target.bucket, key, version_id=meta.version_id)
    except Exception:
        raise ValueError("OSS 删除或回读失败，请检查连接和对象读取、删除权限") from None
    if remains:
        raise ValueError("未确认 OSS 文件已删除，请核对对象版本后重试")


def remote(library, target, name, size, data=None):
    import alibabacloud_oss_v2 as oss

    key = target.key_for(name)
    try:
        service = client(library, target)
        if data is not None:
            try:
                service.put_object(
                    oss.PutObjectRequest(
                        bucket=target.bucket,
                        key=key,
                        body=data,
                        forbid_overwrite=True,
                        content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
                    )
                )
            except Exception as exc:
                # 上一次可能已写入但未收到回执。仅同名冲突允许继续，调用方仍逐字节校验。
                cause = exc.unwrap() if hasattr(exc, "unwrap") else exc
                if (
                    getattr(cause, "status_code", None) != 409
                    or getattr(cause, "code", None) != "FileAlreadyExists"
                ):
                    raise
        result = service.get_object(oss.GetObjectRequest(bucket=target.bucket, key=key))
        with closing(result.body) as stream:
            if result.content_length != size:
                raise ValueError
            return stream.read()
    except Exception:
        raise ValueError("OSS 对象读写失败，请核对连接、权限及文件完整性") from None


def read(library, row):
    name = name_for(row)
    target = target_for(library, name)
    try:
        data = (
            local_path(library, target, name).read_bytes()
            if target.backend == "local"
            else remote(library, target, name, row["size"])
        )
    except OSError:
        raise ValueError("本地素材文件不可用") from None
    if len(data) != row["size"] or hashlib.sha256(data).hexdigest() != row["sha"]:
        raise ValueError("素材文件校验失败")
    return data


def write(library, kind, sha, ext, data):
    name = name_for(dict(kind=kind, sha=sha, ext=ext))
    with library.db() as db:
        target, _ = active(db)
        existing = db.execute("SELECT 1 FROM storage_objects WHERE name=?", (name,)).fetchone()
        legacy = db.execute(
            "SELECT 1 FROM assets WHERE kind=? AND sha=? AND ext=? LIMIT 1", (kind, sha, ext)
        ).fetchone()
    if existing or legacy:
        read(library, dict(kind=kind, sha=sha, ext=ext, size=len(data)))
        return
    if target.backend == "local":
        path = local_path(library, target, name)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            temp = path.with_name(uuid.uuid4().hex + ".part")
            with temp.open("xb") as output:
                output.write(data)
            os.replace(temp, path)
        checked = path.read_bytes()
    else:
        key = "/".join(filter(None, (target.prefix, OSS_DIRECTORIES[kind], name.split("/", 1)[1])))
        target = StoredTarget(**target.model_dump(), object_key=key)
        checked = remote(library, target, name, len(data), data)
    if hashlib.sha256(checked).hexdigest() != sha:
        raise ValueError("素材写入回读校验失败")
    with library.db() as db:
        db.execute("INSERT OR IGNORE INTO storage_objects VALUES(?,?)", (name, target.model_dump_json()))
