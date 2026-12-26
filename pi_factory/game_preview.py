"""在独立 Chromium 上下文中试玩本地静态作品，不开放本机目录或网络。"""
from __future__ import annotations

import base64
import wave
import hashlib
import json
import mimetypes
import shutil
import time
from io import BytesIO
from itertools import product
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image
from playwright.sync_api import Error, Route, sync_playwright

ORIGIN = "https://game.invalid"
ASSETS = {
    ".html", ".css", ".js", ".mjs", ".json", ".wasm", ".png", ".webp", ".gif", ".mp4",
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
                elif action["kind"] == "drag":
                    gesture(page, touch, action["x"], action["y"], (action["toX"], action["toY"]), 0)
                else:
                    (page.touchscreen.tap if touch else page.mouse.click)(action["x"], action["y"])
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


def transition_steps(steps):
    """首屏取值和防误触检查均不能抵扣实际玩法动作。序号与截图一致。"""
    return [i for i, step in enumerate(steps, 1) if "state" not in step and "stableMs" not in step]


def sample_steps(results):
    """优先复核实际变化，不让开局静态检查占掉首张操作截图。"""
    indices = transition_steps(step.get("action", {}) for step in results)
    return sorted({indices[0], indices[-1]}) if indices else []


def scenarios(raw, *, minimum=2):
    position = ""
    try:
        actions = json.loads(raw)
        if not isinstance(actions, list) or len(actions) < minimum:
            raise ValueError
        for index, step in enumerate(actions, 1):
            position = f"第 {index} 步"
            if not isinstance(step, dict) or len(set(step) & {"click", "drag", "hold", "state"}) != 1:
                raise PlayError(f"{position}无效，请指定一个 click、drag、hold 或 state")
            fields = {"reachable"}
            if "state" in step:
                if step["state"] is not True:
                    raise ValueError
                fields.add("state")
            else:
                fields.add("at")
                if "stableMs" in step:
                    if type(step["stableMs"]) is not int or not 100 <= step["stableMs"] <= 5000:
                        raise ValueError
                    fields.add("stableMs")
            if "drag" in step:
                if not {"at", "to"} <= step.keys() or step["at"] == step["to"]:
                    raise ValueError
                fields.update(("drag", "to"))
            elif "hold" in step:
                if type(step.get("ms")) is not int or not 100 <= step["ms"] <= 5000:
                    raise ValueError
                fields.update(("hold", "ms"))
            elif "click" in step:
                fields.add("click")
            if ("state" in step or "stableMs" in step) and ("color" in step or "changed" in step):
                raise PlayError(f"{position}无效，状态检查仅支持 visible、target + text、items + count")
            if set(step) - fields not in (
                {"visible"},
                {"changed"},
                {"color"},
                {"target", "text"},
                {"items", "count"},
            ):
                raise PlayError(f"{position}无效，需一项断言，reachable 仅为附加检查，不允许其他字段")
            for key, value in step.items():
                if key in ("ms", "stableMs", "state"):
                    continue
                if key in ("at", "to"):
                    if not (
                        isinstance(value, list)
                        and len(value) == 2
                        and all(type(v) in (int, float) and 0 < v < 1 for v in value)
                    ):
                        raise ValueError
                elif key == "count":
                    if type(value) is not int or not 0 <= value <= 10000:
                        raise ValueError
                elif not isinstance(value, str) or not value.strip() or len(value) > 200:
                    raise ValueError
        if len(transition_steps(actions)) < minimum:
            raise PlayError(f"回放无效，至少需要 {minimum} 个实际产生变化的动作")
        return actions
    except PlayError:
        raise
    except (ValueError, TypeError) as exc:
        raise PlayError(f"{position}请按约定编写有效的游戏行为检查") from exc


def activate(page, step, touch):
    """动效按钮不会静止，叠牌只露出一角。实际命中可见区域，不能穿透遮挡。"""
    selector = step.get("click") or step.get("drag") or step["hold"]
    trigger = page.locator(selector)
    trigger.wait_for(state="visible")
    points = (
        [step["at"]] if "at" in step else [[0.5, 0.5], [0.18, 0.3], [0.82, 0.3], [0.5, 0.15], [0.5, 0.85]]
    )
    deadline = time.monotonic() + 4
    while True:
        point = trigger.evaluate(
            """(el,points)=>{
          if (el.matches(':disabled,[aria-disabled=true]') || getComputedStyle(el).opacity==='0') return null
          const box=el.getBoundingClientRect()
          for (const [rx,ry] of points) {
            const x=box.left+box.width*rx, y=box.top+box.height*ry
            if(x>=0 && x<innerWidth && y>=0 && y<innerHeight && el.contains(document.elementFromPoint(x,y)))
              return [x,y,box.left,box.top,box.width,box.height]
          }
          return null
        }""",
            points,
        )
        if point:
            x, y, left, top, width, height = point
            if "click" in step:
                (page.touchscreen.tap if touch else page.mouse.click)(x, y)
                return
            end = None
            if "drag" in step:
                end = (left + width * step["to"][0], top + height * step["to"][1])
                if not page.evaluate("([x,y])=>x>=0 && x<innerWidth && y>=0 && y<innerHeight", end):
                    raise PlayError(f"拖动终点超出屏幕 {selector}")
            gesture(page, touch, x, y, end, step.get("ms", 0))
            return
        if time.monotonic() > deadline:
            raise PlayError(f"操作目标不可用、越界或被遮挡 {selector}")
        page.wait_for_timeout(80)


def gesture(page, touch, x, y, end, hold_ms):
    """通过 Chromium 输入事件执行连续手势，保留浏览器命中检测。"""
    cdp = page.context.new_cdp_session(page) if touch else None
    try:
        if cdp:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        else:
            page.mouse.move(x, y)
            page.mouse.down()
        if end:
            for i in range(1, 13):
                px, py = x + (end[0] - x) * i / 12, y + (end[1] - y) * i / 12
                if cdp:
                    cdp.send(
                        "Input.dispatchTouchEvent",
                        {"type": "touchMove", "touchPoints": [{"x": px, "y": py}]},
                    )
                else:
                    page.mouse.move(px, py)
        if hold_ms:
            page.wait_for_timeout(hold_ms)
        if cdp:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        else:
            page.mouse.up()
    finally:
        if cdp:
            cdp.detach()


def check_reachable(page, selector):
    """允许叠放，逐个检查操作后仍应可用的控件是否还有可命中的位置。"""
    targets = page.locator(selector)
    until = time.monotonic() + 2
    while True:
        result = targets.evaluate_all("""nodes => nodes.map(el => {
          if (el.matches(':disabled,[aria-disabled=true]') || getComputedStyle(el).opacity==='0') return false
          const r = el.getBoundingClientRect()
          for(const a of [.5,.15,.85,.05,.95]) for(const b of [.5,.15,.85,.05,.95]) {
            const x=r.left+a*r.width, y=r.top+b*r.height
            if(x>=0 && y>=0 && x<innerWidth && y<innerHeight && el.contains(document.elementFromPoint(x,y)))
              return true
          }
          return false
        })""")
        if result and all(result):
            return len(result)
        if time.monotonic() >= until:
            problem = f"第 {result.index(False) + 1} 个目标被遮挡、越界或禁用" if result else "没有找到目标"
            raise PlayError(f"操作后 {selector} {problem}")
        page.wait_for_timeout(80)


def observe(page, step, touch):
    key = next(k for k in ("visible", "changed", "color", "target", "items") if k in step)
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

    def matches(observed):
        return (
            observed is not None
            and (key != "target" or observed == step["text"])
            and (key != "items" or observed == step["count"])
        )

    before = value()
    stable = step.get("stableMs")
    if stable and not matches(before):
        raise PlayError(f"操作前状态不符合预期 {step}，实际 {str(before)[:90]}")
    if "state" not in step:
        activate(page, step, touch)
    until = time.monotonic() + (stable / 1000 if stable else 3)
    while True:
        after = value()
        if stable:
            if after != before:
                raise PlayError(f"操作后状态意外改变 {step}，之前 {str(before)[:90]}，之后 {str(after)[:90]}")
            if time.monotonic() < until:
                page.wait_for_timeout(40)
                continue
        if matches(after) and (
            stable or "state" in step or (after != before and (key != "color" or before is not None))
        ):
            result = {"action": step, "before": str(before)[:140], "after": str(after)[:140]}
            if "reachable" in step:
                result["reachable"] = check_reachable(page, step["reachable"])
            return result
        if time.monotonic() > until:
            if "state" in step:
                raise PlayError(f"当前状态不符合预期 {step}，实际 {str(after)[:90]}")
            raise PlayError(
                f"操作后未观察到预期变化 {step}，之前 {str(before)[:90]}，之后 {str(after)[:90]}"
            )
        page.wait_for_timeout(80)


def verify_game(files, actions, folder, viewport, cancelled, *, cases=()):
    sizes = [
        (viewport["width"], viewport["height"], viewport["input"] == "touch"),
        (1280, 720, False),
        (390, 844, True),
        (360, 800, True),
    ]
    results = []
    evidence_size = 0
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(executable_path=browser_path(), chromium_sandbox=True)
        except Error as exc:
            raise ValueError("无法启动隔离浏览器，请核对 Chromium") from exc
        try:
            suites = [("", actions)] + [(f"qa-{i}", case["steps"]) for i, case in enumerate(cases, 1)]
            for (width, height, touch), (case_id, operations) in product(dict.fromkeys(sizes), suites):
                if cancelled():
                    raise ValueError("试玩中断，保留工程")
                errors, loaded = [], set()
                ctx = browser.new_context(
                    service_workers="block",
                    accept_downloads=False,
                    is_mobile=touch,
                    has_touch=touch,
                    viewport={"width": width, "height": height},
                )
                ctx.route("**/*", routing(files, errors, loaded))
                ctx.route_web_socket("**/*", lambda ws: ws.close())
                if not results:
                    ctx.add_init_script(path=Path(__file__).with_name("audio_probe.js"))
                page = ctx.new_page()
                page.set_default_timeout(4000)
                page.on("pageerror", lambda exc, errors=errors: errors.append(str(exc)[:150]))
                page.goto(ORIGIN + "/")
                view = f"{width}x{height}-{'touch' if touch else 'mouse'}"
                prefix = f"{case_id}-{view}" if case_id else view
                evidence_size += len(page.screenshot(path=folder / f"{prefix}-0.png"))
                if page.evaluate("document.documentElement.scrollWidth > innerWidth+1"):
                    raise PlayError(f"{prefix} 首屏横向溢出")
                steps = []
                for i, step in enumerate(operations, 1):
                    if cancelled():
                        raise ValueError("试玩中断，保留工程")
                    if errors:
                        raise PlayError("试玩报错 " + " ".join(errors[:3]))
                    try:
                        before = page.evaluate("Math.round(performance.now())")
                        steps.append(observe(page, step, touch))
                        steps[-1]["ms"] = before
                        steps[-1]["captured"] = page.evaluate("Math.round(performance.now())")
                    except (PlayError, Error) as exc:
                        page.screenshot(path=folder / f"{prefix}-{i}-failure.png", timeout=2000)
                        raise PlayError(f"{prefix} 第 {i} 步 {str(exc)[:500]}") from exc
                    image = page.screenshot(path=folder / f"{prefix}-{i}.png")
                    evidence_size += len(image)
                    if evidence_size > 256 * 1024 * 1024:
                        raise ValueError("试玩截图超过 256 MiB，请精简重复动作")
                    if page.evaluate("document.documentElement.scrollWidth > innerWidth+1"):
                        raise PlayError(f"{prefix} 页面横向溢出")
                    if Image.open(BytesIO(image)).getcolors(1):
                        raise PlayError("游戏画面为空白")
                if errors or page.url.split("#")[0] != ORIGIN + "/" or len(ctx.pages) != 1:
                    raise PlayError("试玩报错或游戏发生跳转 " + " ".join(errors[:3]))
                result = {"view": view, "steps": steps, "loaded": sorted(loaded)}
                if not results:
                    page.wait_for_timeout(220)
                    sound = page.evaluate("window.__studioAudio()")
                    pcm = base64.b64decode(sound.pop("pcm"), validate=True)
                    if pcm and len(pcm) <= 480000 and len(pcm)%2 == 0:
                        with wave.open(str(folder / "audio-sample.wav"), "wb") as wav:
                            wav.setparams((1, 2, 16000, 0, "NONE", ""))
                            wav.writeframes(pcm)
                    result["sound"] = sound
                if case_id:
                    result["case"] = case_id
                results.append(result)
                ctx.close()
        except Error as exc:
            raise PlayError(f"试玩操作未完成 {str(exc)[:450]}") from exc
        finally:
            browser.close()
    return results
