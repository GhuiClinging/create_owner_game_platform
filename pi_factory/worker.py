"""一次性 Linux 游戏工作区。没有主机挂载，进出容器均使用限额的普通文件。"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import threading
import time
from pathlib import Path

from pi_factory import game, game_preview, studio_config

IMAGE = "chuangyou-web:ts5.9.3"
ENGINE = Path(__file__).with_name("web_engine")
TEMPLATE = ("package.json", "package-lock.json", "tsconfig.json", "build.mjs", "serve.mjs")
MIB = 1024 * 1024
LIMIT = 96 * MIB  # 隔离容器与历史快照的安全边界，开发使用本次设置的额度。
PUT = """
const fs=require('node:fs');
for (const [key,value] of Object.entries(JSON.parse(fs.readFileSync(0)))) {
  fs.mkdirSync(require('node:path').dirname(key), {recursive:true});
  fs.writeFileSync(key, Buffer.from(value,'base64'));
}
"""
GET = """
const fs=require('node:fs'), out=Object.create(null);
let size=0, count=0;
function scan(dir) {
 for (const name of fs.readdirSync(dir || '.')) {
   if (!dir && ['node_modules','dist','reference'].includes(name)) continue;
   const key=dir ? dir+'/'+name : name, s=fs.lstatSync(key);
   if (++count>600 || key.length>220 || name.startsWith('.') || name==='node_modules') throw Error('path');
   if(s.isDirectory()) {scan(key); continue}
   if(!s.isFile() || s.nlink!==1 || (size+=s.size)>Number(process.argv[1])) throw Error('size');
   out[key]=fs.readFileSync(key).toString('base64')
 }
}
scan('');process.stdout.write(JSON.stringify(out))
"""


def validate(files, limit=LIMIT):
    if len(files) > 600 or sum(map(len, files.values())) > limit:
        raise ValueError(f"单份工程最多 600 项，共 {limit // MIB} MiB")
    seen = set()
    for key, data in files.items():
        parts = key.split("/")
        if (
            len(key) > 220
            or not re.fullmatch(r"[\w.@ /+-]+", key)
            or key.casefold() in seen
            or any(not part or part.startswith(".") or part.lower() == "node_modules" for part in parts)
        ):
            raise ValueError("工程路径不合法或大小写冲突")
        seen.add(key.casefold())
        if Path(key).suffix.lower() not in game_preview.ASSETS | {".ts", ".md", ".txt"}:
            raise ValueError("请只保存游戏源码、文档和本地静态资源")
        if Path(key).suffix.lower() in {
            ".ts",
            ".html",
            ".js",
            ".mjs",
            ".css",
            ".svg",
            ".json",
            ".md",
            ".txt",
        } and game.unsafe_content(data.decode()):
            raise ValueError("工程内容未通过基础检查")
    return files


def save_files(folder, files):
    validate(files)
    folder.mkdir(parents=True, exist_ok=False)
    for key, data in files.items():
        path = folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def read_files(folder, digest):
    files = {}
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("工程目录无效")
    for p in folder.rglob("*"):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError("工程文件类型无效")
        if p.is_file():
            files[p.relative_to(folder).as_posix()] = p.read_bytes()
    if not files or game_preview.fingerprint(files) != digest:
        raise ValueError("工程文件已变化，请恢复已保存的版本")
    return validate(files)


def docker(*args, data=None, timeout=20, project=False):
    try:
        proc = subprocess.run(
            ["docker", *args], input=data, capture_output=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Docker 不可用或超时，请检查本地 Linux 执行环境") from exc
    if proc.returncode:
        if project and proc.returncode not in (125, 137):
            raise game_preview.PlayError(
                "工程构建或规则测试失败 " + (proc.stdout + proc.stderr).decode(errors="replace")[-1600:]
            )
        raise ValueError("无法运行隔离工具链，请启动 Docker 并执行 ./bin/linkcat engine 准备镜像")
    return proc.stdout


class Worker:
    def __init__(self, on_save=None, *, limit=LIMIT):
        if not MIB <= limit <= LIMIT:
            raise ValueError("工作区额度不合法")
        self.limit = limit
        self.on_save = on_save
        self.steps = 0
        self.generated = {}

    def __enter__(self):
        self.id = (
            docker(
                "run",
                "--rm",
                "-d",
                "--pull=never",
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--user=1000:1000",
                "--pids-limit=96",
                "--cpus=2",
                "--memory=1g",
                "--memory-swap=1g",
                "--tmpfs=/tmp:rw,nosuid,nodev,size=96m",
                "--tmpfs=/work:rw,nosuid,nodev,size=320m,uid=1000,gid=1000",
                "-e",
                "HOME=/tmp",
                "-e",
                "npm_config_offline=true",
                "--log-driver=none",
                "--label=chuangyou=project",
                IMAGE,
                "sh",
                "-c",
                "touch /tmp/lease; while [ $(($(date +%s)-$(stat -c %Y /tmp/lease))) -lt 180 ]; do sleep 30; done",
            )
            .decode()
            .strip()
        )
        if not re.fullmatch("[0-9a-f]{64}", self.id):
            raise ValueError("无法确认容器编号")
        self.start = time.monotonic()
        self.stop = threading.Event()
        threading.Thread(target=self.keep_alive, daemon=True).start()
        return self

    def keep_alive(self):
        while not self.stop.wait(30):
            try:
                docker("exec", self.id, "touch", "/tmp/lease")
            except ValueError:
                return

    def __exit__(self, *exc):
        self.stop.set()
        try:
            docker("kill", self.id)
        except ValueError:
            if not exc[0]:
                raise

    def seed(self, files):
        data = {k: base64.b64encode(v).decode() for k, v in validate(files, self.limit).items()}
        docker("exec", "-i", self.id, "node", "-e", PUT, data=json.dumps(data).encode())

    def files(self, folder="/work"):
        raw = docker("exec", "-w", folder, self.id, "node", "-e", GET, str(self.limit))
        return validate({k: base64.b64decode(v, validate=True) for k, v in json.loads(raw).items()}, self.limit)

    def checkpoint(self, event):
        self.steps += 1
        if not event.get("isError") and self.on_save:
            files = self.files()
            tool = event.get("toolName")
            if tool == "project_playtest":
                self.last_trial = event["result"]
            if tool in (
                "project_image",
                "project_video",
                "project_music",
                "project_sound_effect",
                "asset_import",
            ):
                details = event["result"]["details"]
                if asset := details.get("asset"):
                    model = details.get("model") or details["attempts"][-1]["model"]
                    self.generated[asset["sha256"]] = model
                    if tool != "asset_import" and getattr(self, "library", None):
                        from pi_factory import asset_library

                        data = files[asset["path"]]
                        if asset_library.digest(data) != asset["sha256"]:
                            raise ValueError("生成素材与回执不一致")
                        key = self.library.add(
                            data,
                            Path(asset["path"]).suffix[1:],
                            self.project,
                            self.task,
                            model,
                            details.get("label", ""),
                        )
                        self.library.record(key, self.project, self.task, "生成")
            self.on_save(files, self.steps)

    def verify(self, *, limits: tuple[int, int] | None = None):
        if limits is None:
            cfg = studio_config.load()
            limits = (cfg.build_seconds, cfg.test_seconds)
        if not all(type(value) is int and 1 <= value <= 86400 for value in limits):
            raise ValueError("构建和测试超时参数无效")
        build_seconds, test_seconds = limits
        # 固定命令、固定构建脚本，项目的输出只在无网络的临时容器中执行。
        docker(
            "exec",
            self.id,
            "sh",
            "-c",
            f"timeout {build_seconds} node build.mjs >/tmp/build.log 2>&1 || {{ tail -c 1500 /tmp/build.log; exit 1; }}",
            timeout=build_seconds + 5,
            project=True,
        )
        site = self.files("/work/dist")
        docker(
            "exec",
            self.id,
            "sh",
            "-c",
            f"timeout {test_seconds} npm test >/tmp/test.log 2>&1 || {{ tail -c 1500 /tmp/test.log; exit 1; }}",
            timeout=test_seconds + 5,
            project=True,
        )
        if site != self.files("/work/dist"):
            raise game_preview.PlayError("规则测试不得改动待交付的构建产物")
        return site

    def metrics(self):
        try:
            peak = docker("exec", self.id, "cat", "/sys/fs/cgroup/memory.peak").strip()
            cpu = docker("exec", self.id, "cat", "/sys/fs/cgroup/cpu.stat")
        except ValueError:
            peak = cpu = b""
        used = re.search(rb"^usage_usec (\d+)", cpu)
        return {
            "seconds": round(time.monotonic() - self.start, 2),
            "cpuSeconds": round(int(used[1]) / 1e6, 3) if used else None,
            "peakBytes": int(peak) if peak.isdigit() else None,
            "tools": self.steps,
        }
