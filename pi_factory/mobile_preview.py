"""按需开启独立的局域网只读试玩端口。只持有已验证的静态快照。"""
from __future__ import annotations

import base64
import ipaddress
import mimetypes
import secrets
import socket
import threading
import time
from io import BytesIO

import psutil
import qrcode
import uvicorn
from fastapi import FastAPI, Request, Response

PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
TTL = 15 * 60


def interfaces():
    result = {}
    for name, addresses in psutil.net_if_addrs().items():
        for record in addresses:
            if record.family != socket.AF_INET or not record.netmask:
                continue
            network = ipaddress.ip_network((record.address, record.netmask), strict=False)
            if any(network.subnet_of(block) for block in PRIVATE):
                result[record.address] = (name, network)
    return result


def policy(scope, parent):
    return (
        f"sandbox allow-scripts; frame-ancestors {parent}; default-src 'none'; "
        f"script-src {scope} 'unsafe-inline'; style-src {scope} 'unsafe-inline'; "
        f"img-src {scope} data: blob:; media-src {scope} data: blob:; "
        f"font-src {scope} data:; connect-src {scope}; form-action 'none'; base-uri 'none'"
    )


class Link:
    def __init__(self, address, network, files):
        self.expires = time.monotonic() + TTL
        self.stop = threading.Event()
        listener = socket.create_server((address, 0))
        host = f"{address}:{listener.getsockname()[1]}"
        prefix = "/" + secrets.token_urlsafe(24) + "/"
        scope = f"http://{host}{prefix}"
        self.url = scope + "index.html"
        app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

        snapshot = dict(files)

        @app.get("/{path:path}")
        async def static(request: Request, path: str):
            path = "/" + path
            name = path[len(prefix):]
            if (not self.active() or request.headers.getlist("host") != [host]
                    or not request.client or ipaddress.ip_address(request.client.host) not in network
                    or not path.startswith(prefix) or name.startswith("~") or name not in snapshot):
                return Response(status_code=404)
            return Response(snapshot[name], media_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                     "Referrer-Policy": "no-referrer", "Content-Security-Policy": policy(scope,"'none'"),
                                     "Access-Control-Allow-Origin": "null"})

        self.server = uvicorn.Server(uvicorn.Config(app, proxy_headers=False, access_log=False, ws="none",
                                                     log_level="error", limit_concurrency=32, timeout_keep_alive=3))
        def run():
            with listener:
                try:
                    self.server.run(sockets=[listener])
                finally:
                    snapshot.clear()
                    self.stop.set()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 3
        while not self.server.started:
            if self.stop.wait(.01) or time.monotonic() > deadline:
                self.close()
                raise OSError("试玩服务启动失败")

        def expire():
            if not self.stop.wait(max(0, self.expires - time.monotonic())):
                self.close()

        threading.Thread(target=expire, daemon=True).start()

    def active(self):
        return not self.stop.is_set() and time.monotonic() < self.expires

    def close(self):
        self.stop.set()
        self.server.should_exit = True

    def describe(self):
        image = BytesIO()
        qrcode.make(self.url).save(image, format="PNG")
        return dict(url=self.url, seconds=max(0, int(self.expires - time.monotonic())),
                    qr="data:image/png;base64," + base64.b64encode(image.getvalue()).decode())


class Shares:
    def __init__(self):
        self.lock = threading.Lock()
        self.links = {}

    def options(self, task):
        with self.lock:
            self.links = {key: link for key, link in self.links.items() if link.active()}
            active = self.links.get(task)
            return dict(addresses={ip: value[0] for ip, value in interfaces().items()},
                        link=active.describe() if active else None)

    def open(self, task, address, files):
        with self.lock:
            entry = interfaces().get(address)
            if not entry:
                raise ValueError("请选择本机的局域网地址")
            self.links = {key: link for key, link in self.links.items() if link.active()}
            if len(self.links) >= 4 and task not in self.links:
                raise ValueError("已开启 4 个手机试玩，请先关闭一个")
            link = Link(address, entry[1], files)
            if previous := self.links.get(task):
                previous.close()
            self.links[task] = link
            return link.describe()

    def revoke(self, task):
        with self.lock:
            if link := self.links.pop(task, None):
                link.close()

    def shutdown(self):
        with self.lock:
            for link in self.links.values():
                link.close()
            self.links.clear()
