"""仅 web --reload 启用。两个本地应用共用进程，一起退出再重载。"""

import os
import secrets
import sys
import threading
from pathlib import Path

from fastapi.responses import PlainTextResponse

from pi_factory import studio_live

ROOT = Path(__file__).parent


def stamp(paths):
    result = []
    for path in paths:
        try:
            result.append((str(path), path.stat().st_mtime_ns))
        except FileNotFoundError:
            continue
    return tuple(sorted(result))


class Watcher:
    def __init__(self):
        self.code = stamp(ROOT.rglob("*.py"))
        self.reload = False
        self.stop = threading.Event()

    def install(self, app, folder):
        generation = secrets.token_hex(8)

        def version():
            return generation + "/" + str(hash(stamp(folder.rglob("*"))))

        @app.get("/_dev/version")
        def check():
            return PlainTextResponse(version(), headers={"Cache-Control": "no-store"})

        def script():
            return (ROOT / "dev_reload.js").read_bytes().replace(b"__DEV_VERSION__", version().encode())

        app.state.dev_script = script

    def watch(self, server, indexing):
        while not self.stop.wait(.6):
            if self.code != stamp(ROOT.rglob("*.py")):
                print("Python 代码已更新，等待当前任务结束后重载。", flush=True)
                while studio_live.running() or indexing.is_alive():
                    if self.stop.wait(.5):
                        return
                self.reload = True
                server.should_exit = True
                return

    def restart(self):
        if self.reload:
            os.execv(sys.executable, [sys.executable, *sys.orig_argv[1:]])
