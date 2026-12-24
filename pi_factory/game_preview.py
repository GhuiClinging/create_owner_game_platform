"""在独立 Chromium 上下文中试玩本地静态作品，不开放本机目录或网络。"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import shutil
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image
from playwright.sync_api import Error, Route, sync_playwright

ORIGIN = "https://game.invalid"
ASSETS = {
    ".html", ".css", ".js", ".mjs", ".json", ".wasm", ".png", ".webp", ".gif",
    ".jpg", ".jpeg", ".svg", ".avif", ".mp3", ".ogg", ".wav", ".m4a", ".woff",
    ".woff2", ".ttf", ".otf", ".atlas", ".bin",
}


def browser_path() -> str | None:
    for name in ("google-chrome", "chromium", "chromium-browser",
                 "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if path := shutil.which(name):
            return path
    return None  # Playwright 自带的 Chromium


def read_site(root: Path) -> dict[str, bytes]:
    """只导入可发布资源。不要把整份工作区（包括密钥和日志）当作网页发布。"""
    if root.is_symlink() or not root.is_dir():
        raise ValueError("需要独立的静态游戏目录")
    files = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.is_symlink() or any(p.startswith(".") or p == "node_modules" for p in relative.parts):
            raise ValueError("静态目录不能含软链接、隐藏文件或 node_modules")
        if path.is_dir():
            continue
        if not path.is_file() or path.suffix.lower() not in ASSETS:
            raise ValueError(f"请只提供游戏资源，检查 {relative}")
        files[relative.as_posix()] = path.read_bytes()
    if not files.get("index.html", b"").strip():
        raise ValueError("静态游戏目录缺少有效的 index.html")
    return files


def fingerprint(files: dict[str, bytes]) -> str:
    digest = hashlib.sha256()
    for name, data in sorted(files.items()):
        digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


class PlayError(ValueError):
    """可归因于作品的失败。浏览器不可用时不应付费重写游戏。"""


def routing(files, errors, loaded):

    def route(request: Route) -> None:
        url = urlsplit(request.request.url)
        name = unquote(url.path[1:]) or "index.html"
        if (url.scheme, url.netloc) != ("https", "game.invalid") or name not in files:
            if name != "favicon.ico":
                errors.append("缺失资源或尝试访问外部地址")
            request.abort()
            return
        loaded.add(name)
        request.fulfill(
            body=files[name], content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
            headers={"Content-Security-Policy": (
                "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' blob:; "
                "style-src 'self' 'unsafe-inline'; frame-src 'none'; object-src 'none'; "
                "form-action 'none'; base-uri 'none'; connect-src 'self'")})

    return route


def play(files: dict[str, bytes], actions: list[dict], evidence: Path, viewport=None) -> dict:
    viewport = viewport or {"width": 1280, "height": 720, "input": "mouse"}
    touch = viewport["input"] == "touch"
    errors = []
    loaded = set()
    route = routing(files, errors, loaded)
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(executable_path=browser_path(), chromium_sandbox=True)
            context = browser.new_context(service_workers="block", accept_downloads=False,
                                          has_touch=touch, is_mobile=touch,
                                          viewport={k: viewport[k] for k in ("width", "height")})
            context.route("**/*", route)
            context.route_web_socket("**/*", lambda ws: ws.close())
            page = context.new_page()
            cdp = context.new_cdp_session(page) if touch else None
            page.set_default_timeout(5000)
            page.on("pageerror", lambda exc: errors.append(str(exc)[:200]))
            page.goto(ORIGIN + "/")
            start = page.screenshot(path=evidence / "start.png")
            with Image.open(BytesIO(start)) as screen:
                if screen.getcolors(maxcolors=1):
                    errors.append("首屏为纯色，未检测到可见内容")
            changed = False
            for index, action in enumerate(actions, 1):
                if action["kind"] == "key":
                    page.keyboard.press(action["key"])
                elif touch:
                    x, y = action["x"], action["y"]
                    if action["kind"] == "click":
                        page.touchscreen.tap(x, y)
                    else:
                        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
                        for i in range(1, 13):
                            point = {"x": x + (action["toX"] - x) * i / 12,
                                     "y": y + (action["toY"] - y) * i / 12}
                            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [point]})
                        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                else:
                    page.mouse.move(action["x"], action["y"])
                    page.mouse.down()
                    if action["kind"] == "drag":
                        page.mouse.move(action["toX"], action["toY"], steps=12)
                    page.mouse.up()
                screen = page.screenshot(path=evidence / f"step-{index}.png")
                changed |= screen != start
            if actions and not changed and not errors:
                page.wait_for_timeout(300)
                changed = page.screenshot(path=evidence / "settled.png") != start
            if page.url.split("#")[0] != ORIGIN + "/":
                errors.append("游戏离开了本地测试入口")
            browser.close()
        except Error as exc:
            raise ValueError(f"浏览器验证失败，请检查 Chrome 或 Playwright Chromium。{str(exc).splitlines()[0]}") from exc
    if errors:
        raise PlayError("试玩时出错：" + "，".join(errors[:3]))
    return {"loaded": sorted(loaded), "actions": actions, "viewport": viewport, "sourceSha256": fingerprint(files),
            "visualChange": changed if actions else None}


def scenarios(raw):
    try:
        actions = json.loads(raw)
        if not isinstance(actions,list) or len(actions) < 2:
            raise ValueError
        for step in actions:
            if not isinstance(step,dict) or not step.get("click"):
                raise ValueError
            if set(step)-{"click","at"} not in ({"visible"},{"changed"},{"color"},{"target","text"},{"items","count"}):
                raise ValueError
            for key, value in step.items():
                if key == "at":
                    if not (isinstance(value,list) and len(value)==2 and all(type(v) in (int,float) and 0<v<1 for v in value)):
                        raise ValueError
                elif key == "count":
                    if type(value) is not int or not 0 <= value <= 10000:
                        raise ValueError
                elif not isinstance(value,str) or not value.strip() or len(value)>200:
                    raise ValueError
        return actions
    except (ValueError,TypeError) as exc:
        raise PlayError("请按约定编写有效的 play.json 游戏行为检查") from exc


def activate(page, step, touch):
    """动效按钮不会静止，叠牌只露出一角。实际命中可见区域，不能穿透遮挡。"""
    trigger = page.locator(step["click"])
    trigger.wait_for(state="visible")
    points = [step["at"]] if "at" in step else [[.5,.5],[.18,.3],[.82,.3],[.5,.15],[.5,.85]]
    deadline = time.monotonic()+4
    while True:
        point = trigger.evaluate("""(el,points)=>{
          if (el.matches(':disabled,[aria-disabled=true]')) return null
          const box=el.getBoundingClientRect()
          for (const [rx,ry] of points) {
            const x=box.left+box.width*rx, y=box.top+box.height*ry
            if(x>=0 && x<innerWidth && y>=0 && y<innerHeight && el.contains(document.elementFromPoint(x,y)))
              return [x,y]
          }
          return null
        }""", points)
        if point:
            (page.touchscreen.tap if touch else page.mouse.click)(*point)
            return
        if time.monotonic()>deadline:
            raise PlayError(f"操作目标不可用、越界或被遮挡 {step['click']}")
        page.wait_for_timeout(80)


def observe(page, step, touch):
    key = next(k for k in ("visible","changed","color","target","items") if k in step)
    target = page.locator(step[key])

    def value():
        if key == "items":
            return target.count()
        if not target.is_visible():
            return None
        if key == "visible":
            return True
        if key == "color":
            return target.evaluate("e => getComputedStyle(e).backgroundColor")
        return target.inner_text().strip()

    before = value()
    activate(page,step,touch)
    until = time.monotonic()+3
    while True:
        after = value()
        if (after is not None and after != before and (key != "target" or after == step["text"])
                and (key != "items" or after == step["count"])
                and (key != "color" or before is not None)):
            return {"action": step,"before": str(before)[:140],"after": str(after)[:140]}
        if time.monotonic()>until:
            raise PlayError(f"操作后未观察到预期变化 {step}，之前 {str(before)[:90]}，之后 {str(after)[:90]}")
        page.wait_for_timeout(80)


def verify_game(files, actions, folder, viewport, cancelled):
    sizes = [(viewport["width"],viewport["height"],viewport["input"]=="touch"),
             (1280,720,False),(390,844,True),(360,800,True)]
    results = []
    evidence_size = 0
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(executable_path=browser_path(),chromium_sandbox=True)
        except Error as exc:
            raise ValueError("无法启动隔离浏览器，请核对 Chromium") from exc
        try:
            for width,height,touch in dict.fromkeys(sizes):
                errors,loaded = [], set()
                ctx = browser.new_context(service_workers="block",accept_downloads=False,is_mobile=touch,
                                          has_touch=touch,viewport={"width": width,"height": height})
                ctx.route("**/*", routing(files, errors, loaded))
                ctx.route_web_socket("**/*", lambda ws:ws.close())
                page = ctx.new_page()
                page.set_default_timeout(4000)
                page.on("pageerror", lambda exc, errors=errors:errors.append(str(exc)[:150]))
                page.goto(ORIGIN+"/")
                prefix = f"{width}x{height}-{'touch' if touch else 'mouse'}"
                page.screenshot(path=folder/f"{prefix}-0.png")
                steps = []
                for i,step in enumerate(actions,1):
                    if cancelled():
                        raise ValueError("试玩中断，保留工程")
                    if errors:
                        raise PlayError("试玩报错 " + " ".join(errors[:3]))
                    steps.append(observe(page,step,touch))
                    image = page.screenshot(path=folder/f"{prefix}-{i}.png")
                    evidence_size += len(image)
                    if evidence_size > 256 * 1024 * 1024:
                        raise ValueError("试玩截图超过 256 MiB，请精简重复动作")
                    if page.evaluate("document.documentElement.scrollWidth > innerWidth+1"):
                        raise PlayError(f"{prefix} 页面横向溢出")
                    if Image.open(BytesIO(image)).getcolors(1):
                        raise PlayError("游戏画面为空白")
                if errors or page.url.split("#")[0]!=ORIGIN+"/" or len(ctx.pages)!=1:
                    raise PlayError("试玩报错或游戏发生跳转 "+" ".join(errors[:3]))
                results.append({"view": prefix,"steps": steps,"loaded": sorted(loaded)})
                ctx.close()
        except Error as exc:
            raise PlayError(f"试玩操作未完成 {str(exc)[:450]}") from exc
        finally:
            browser.close()
    return results
