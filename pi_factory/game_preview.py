"""在独立浏览器上下文中试玩本地静态作品，不开放本机目录或网络。"""
from __future__ import annotations

import base64
import wave
import hashlib
import json
import mimetypes
import shutil
import time
from contextlib import suppress
from io import BytesIO
from itertools import product
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image, ImageChops
from playwright.sync_api import Error, Route, sync_playwright

from pi_factory import studio_live

ORIGIN = "https://game.invalid"
SCREENSHOT_LIMIT = 256 * 1024 * 1024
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


def play(files: dict[str, bytes], actions: list[dict], evidence: Path, viewport=None, *, draft=False) -> dict:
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
            if draft:
                page.wait_for_timeout(250)
            start = page.screenshot(path=evidence / "start.png")
            if not draft:
                studio_live.screenshot(start, "快速原型 · 首屏")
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
                studio_live.screenshot(screen, f"快速原型 · 第 {index} 步")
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
                if "persistMs" in step:
                    duration = step["persistMs"]
                    if (type(duration) is not int or not 100 <= duration <= 5000
                            or not ("visible" in step or "target" in step) or "stableMs" in step):
                        raise PlayError(f"{position}persistMs 仅用于操作后保持可见或指定文字 100 至 5000 毫秒")
                    fields.add("persistMs")
                if "effect" in step:
                    if "stableMs" in step or "quick" in step:
                        raise PlayError(f"{position}画面变化需单独操作，不能与保持状态或快速输入合用")
                    fields.add("effect")
                if "quick" in step:
                    if step["quick"] is not True or index == 1 or {"state", "persistMs"} & actions[index-2].keys():
                        raise PlayError(f"{position}快速连续操作必须紧跟一次真实输入")
                    fields.add("quick")
                if "stableMs" in step:
                    if type(step["stableMs"]) is not int or not 100 <= step["stableMs"] <= 5000:
                        raise ValueError
                    fields.add("stableMs")
            if "drag" in step:
                if "at" not in step or ("to" in step) == ("outside" in step):
                    raise ValueError
                if "outside" in step:
                    if step["outside"] not in ("left", "right", "top", "bottom"):
                        raise ValueError
                elif step["at"] == step["to"]:
                    raise ValueError
                fields.update(("drag", "to", "outside"))
            elif "hold" in step:
                if type(step.get("ms")) is not int or not 100 <= step["ms"] <= 5000:
                    raise ValueError
                fields.update(("hold", "ms"))
            elif "click" in step:
                fields.add("click")
            if ("state" in step or "stableMs" in step) and ("color" in step or "changed" in step):
                raise PlayError(f"{position}无效，状态检查仅支持 visible、target + text、items + count")
            if "hidden" in step and ("state" in step or "stableMs" in step):
                raise PlayError(f"{position}hidden 必须通过真实操作关闭已显示的元素")
            if set(step) - fields not in (
                {"visible"},
                {"hidden"},
                {"changed"},
                {"color"},
                {"target", "text"},
                {"items", "count"},
            ):
                known = {"visible", "hidden", "changed", "color", "target", "text", "items", "count"}
                names = "、".join(sorted({k if k in known else "未知字段" for k in set(step) - fields})) or "无"
                raise PlayError(f"{position}无效，需一项断言，reachable 仅为附加检查，不允许其他字段。"
                                f"当前断言字段为 {names}，请只保留 visible、hidden、changed、color、target + text 或 items + count 其中一组")
            if index > 1 and "stableMs" in step:
                prev = actions[index-2]
                for selector, expected in (("target", "text"), ("items", "count")):
                    if selector in step and step[selector] == prev.get(selector) and prev[expected] != step[expected]:
                        raise PlayError(f"{position}与上一步结果冲突，stableMs 断言动作前后一直不变，"
                                        "若操作改变状态请移除 stableMs")
            for key, value in step.items():
                if key in ("ms", "stableMs", "persistMs", "state", "quick"):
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


def activate(page, step, touch, capture=None):
    """动效按钮不会静止，叠牌只露出一角。实际命中可见区域，不能穿透遮挡。"""
    selector = step.get("click") or step.get("drag") or step["hold"]
    trigger = page.locator(selector)
    if step.get("quick"):
        if not trigger.is_visible():
            raise PlayError(f"连续操作时目标不可见 {selector}")
    else:
        trigger.wait_for(state="visible")
    points = (
        [step["at"]] if "at" in step else [[0.5, 0.5], [0.18, 0.3], [0.82, 0.3], [0.5, 0.15], [0.5, 0.85]]
    )
    deadline = time.monotonic() + 4
    while True:
        point = trigger.evaluate(
            """(el,{points,allowDisabled})=>{
          if ((!allowDisabled && el.matches(':disabled,[aria-disabled=true]')) || getComputedStyle(el).opacity==='0') return null
          const box=el.getBoundingClientRect()
          for (const [rx,ry] of points) {
            const x=box.left+box.width*rx, y=box.top+box.height*ry
            if(x>=0 && x<innerWidth && y>=0 && y<innerHeight && el.contains(document.elementFromPoint(x,y)))
              return [x,y,box.left,box.top,box.width,box.height]
          }
          return null
        }""",
            {"points": points, "allowDisabled": "stableMs" in step and "click" in step},
        )
        if point:
            x, y, left, top, width, height = point
            if "click" in step:
                (page.touchscreen.tap if touch else page.mouse.click)(x, y)
                return
            end = None
            if "drag" in step:
                if "outside" in step:
                    end = {"left": (left-8, y), "right": (left+width+8, y),
                           "top": (x, top-8), "bottom": (x, top+height+8)}[step["outside"]]
                else:
                    end = (left + width * step["to"][0], top + height * step["to"][1])
                if not page.evaluate("([x,y])=>x>=0 && x<innerWidth && y>=0 && y<innerHeight", end):
                    raise PlayError(f"拖动终点超出屏幕 {selector}")
            gesture(page, touch, x, y, end, step.get("ms", 0), capture)
            if "outside" in step and not touch:
                page.mouse.move(x, y)
            return
        if step.get("quick"):
            raise PlayError(f"连续操作时目标被遮挡或禁用 {selector}，请检查动效锁定与输入恢复")
        if time.monotonic() > deadline:
            raise PlayError(f"操作目标不可用、越界或被遮挡 {selector}")
        page.wait_for_timeout(80)


def gesture(page, touch, x, y, end, hold_ms, capture=None):
    """Chromium 用 CDP，WebKit 用工作台的单指模拟器和浏览器命中检测。"""
    if touch and page.context.browser.browser_type.name == "webkit":
        touch = False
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
                if i == 6 and capture:
                    capture()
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


def effect_region(page, selector, *, clip=None, frames=None):
    box = clip or page.locator(selector).bounding_box(timeout=1500)
    view = page.viewport_size
    if not box or any(box[k] < 1 or box[p] < -1 or box[p] + box[k] > view[k] + 1
                      for p, k in (("x", "width"), ("y", "height"))):
        raise PlayError(f"画面检查区域 {selector} 不可见或超出视口")
    if frames is None:
        return Image.open(BytesIO(page.screenshot(clip=box))).convert("RGB"), box
    # 连击前用同一帧留证并检查局部变化，避免再次截图错过动画锁定窗口。
    frames["image"] = frames["take"]()
    with Image.open(BytesIO(frames["image"])) as image:
        x, y = round(box["x"]), round(box["y"])
        return image.crop((x, y, x+round(box["width"]), y+round(box["height"]))).convert("RGB"), box


def opening_states(page, operations):
    """首屏连排的只读断言一次读取，避免截图期间自动推进。延迟加载等情况仍走逐步检查。"""
    checks = []
    for step in operations:
        if not step.get("state") or "reachable" in step:
            break
        checks.append(step)
    if len(checks) < 2:
        return []
    return page.evaluate("""async checks => {
      function read() {
        const values = []
        for (const check of checks) {
            let nodes
            try { nodes = document.querySelectorAll(check.visible || check.target || check.items) }
            catch { return null }
            if (check.items) {
                if (nodes.length !== check.count) return null
                values.push(nodes.length)
                continue
            }
            if (nodes.length !== 1) return null
            const el = nodes[0], rect = el.getBoundingClientRect()
            if (!rect.width || !rect.height || getComputedStyle(el).visibility !== 'visible') return null
            if (check.target && el.innerText?.trim() !== check.text) return null
            values.push(check.visible ? true : el.innerText.trim())
        }
        return {values, at:Math.round(performance.now())}
      }
      // 首屏可能仍在加载本地资源。只在短时间内未就绪时等下一帧。
      const until = performance.now() + 300
      let batch = read()
      while (!batch && performance.now() < until) {
        await new Promise(resolve => setTimeout(resolve, 16))
        batch = read()
      }
      return batch
    }""", checks)


def observe(page, step, touch, capture=None, frames=None):
    if "visible" not in step or "state" in step or step.get("quick"):
        return _observe(page, step, touch, capture, frames)
    # 只作诊断。短暂的样式变化不等于玩家看到了提示，不替代原来的可见性与持续时间断言。
    trace = page.evaluate_handle("""selector => {
        let el
        try { el = document.querySelector(selector) } catch { return null }
        const states = [], start = performance.now()
        function sample() {
            const node = document.querySelector(selector)
            let state = '未匹配元素'
            if (node) {
                const css = getComputedStyle(node)
                state = css.display === 'none' ? 'display:none' :
                    css.visibility !== 'visible' ? 'visibility:' + css.visibility :
                    !node.getClientRects().length ? '无布局框' :
                    css.opacity === '0' ? '透明' : '有布局框'
            }
            if (states.at(-1)?.state !== state && states.length < 6)
                states.push({ms: Math.round(performance.now()-start), state})
        }
        sample()
        const observer = new MutationObserver(sample)
        if (el) observer.observe(el, {attributes:true,attributeFilter:['hidden','class','style']})
        return () => {
            observer.disconnect()
            sample()
            return states.map(s=>s.ms+'ms '+s.state).join(' → ')
        }
    }""", step["visible"])
    states = None
    try:
        try:
            return _observe(page, step, touch, capture, frames)
        finally:
            with suppress(Error):
                states = trace.evaluate("finish => finish && finish()")
            with suppress(Error):
                trace.dispose()
    except PlayError as exc:
        if states:
            raise PlayError(f"{exc}。目标元素采样：{states}") from exc
        raise


def _observe(page, step, touch, capture, frames):
    key = next(k for k in ("visible", "hidden", "changed", "color", "target", "items") if k in step)
    target = page.locator(step[key])

    def value():
        if key == "hidden":
            return not target.is_visible()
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

    region, original_box = effect_region(page, step["effect"], frames=frames) if "effect" in step else (None, None)
    before = value()
    if key == "hidden" and before:
        raise PlayError(f"关闭前目标必须可见 {step}")
    stable = step.get("stableMs")
    if stable and not matches(before):
        raise PlayError(f"操作前状态不符合预期 {step}，实际 {str(before)[:90]}")
    if "state" not in step:
        activate(page, step, touch, capture)
    released = page.evaluate("Math.round(performance.now())")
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
            result = {"action": step, "before": str(before)[:140], "after": str(after)[:140],
                      "released": released, "responseMs": page.evaluate("Math.round(performance.now())") - released}
            if duration := step.get("persistMs"):
                deadline = time.monotonic() + duration / 1000
                while time.monotonic() < deadline:
                    page.wait_for_timeout(min(40, max(1, (deadline-time.monotonic())*1000)))
                    if not matches(value()):
                        raise PlayError(f"操作后提示过早消失或变化，需保持 {duration} 毫秒")
                result["persistMs"] = duration
            if region is not None:
                # 画面差异仅作为独立状态断言的补充，不能由工具栏文字代替。
                while True:
                    # 切换场景后旧场景可以从 DOM 消失，此时仍检查原屏幕位置的像素差异。
                    replaced = key == "visible" and not page.locator(step["effect"]).is_visible()
                    new, _ = effect_region(page, step["effect"], clip=original_box if replaced else None, frames=frames)
                    if new.size != region.size:
                        raise PlayError("请为 effect 选择尺寸稳定的游戏区域")
                    delta = ImageChops.difference(region, new)
                    r, g, b = delta.split()
                    pixels = sum(ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()[16:])
                    if pixels >= 8:
                        result["changedPixels"] = pixels
                        if replaced:
                            result["replacedRegion"] = original_box
                        break
                    if time.monotonic() > until:
                        raise PlayError(f"状态已改变但游戏区域 {step['effect']} 未观察到画面变化")
                    page.wait_for_timeout(60)
            if "reachable" in step:
                result["reachable"] = check_reachable(page, step["reachable"])
            return result
        if time.monotonic() > until:
            if "state" in step:
                raise PlayError(f"当前状态不符合预期 {step}，实际 {str(after)[:90]}")
            hint = "连续输入未生效，请检查动画锁定、事件绑定或恢复逻辑。" if step.get("quick") else ""
            raise PlayError(f"{hint}操作后未观察到预期变化 {step}，之前 {str(before)[:90]}，之后 {str(after)[:90]}")
        page.wait_for_timeout(80)


def watch_inputs(page):
    """用浏览器真实按下和释放时间测量连击，避免把脚本准备时间当成点击时间。"""
    return page.evaluate_handle("""() => {
        let lastUp, down, pair
        window.addEventListener('pointerdown', e => {
            if (e.isPrimary) down = e.timeStamp
        }, true)
        window.addEventListener('pointerup', e => {
            if (!e.isPrimary) return
            if (down >= lastUp && e.timeStamp >= down) {
                pair = {gapMs: Math.round(down-lastUp), releaseGapMs: Math.round(e.timeStamp-lastUp)}
            }
            lastUp = e.timeStamp
            down = undefined
        }, true)
        window.addEventListener('pointercancel', () => { down = lastUp = undefined }, true)
        return () => { const result = pair; pair = undefined; return result || {} }
    }""")


def settle_after_quick_input(page):
    """锁定期的误触已核验。下一次普通输入前等短动效结束，忽略常驻循环。"""
    started = time.monotonic()
    # Canvas 游戏常用帧循环计时，无法通过 getAnimations() 观察冷却。
    # 只给下一次普通操作留间隔，绝不在快速连击之间等待或自动补点。
    page.wait_for_timeout(350)
    while time.monotonic() - started < 1 and page.evaluate("""() => document.getAnimations().some(a =>
        a.playState === 'running' && a.playbackRate > 0 && a.effect &&
        Number.isFinite(a.effect.getComputedTiming().endTime))"""):
        page.wait_for_timeout(30)
    return round((time.monotonic() - started) * 1000)


def watch_frames(page):
    """只在验收页观察帧间隔，不注入发布包、不改变游戏的事件和计时器。"""
    return page.evaluate_handle("""() => {
        const nodes = () => document.getElementsByTagName('*').length
        const start = performance.now(), initial = nodes()
        let prev, intervals = 0, slow = 0, worst = 0, id
        function frame(t) {
            if (prev !== undefined) {
                const gap = t - prev
                intervals++
                if (gap >= 50) slow++
                worst = Math.max(worst, gap)
            }
            prev = t
            id = requestAnimationFrame(frame)
        }
        id = requestAnimationFrame(frame)
        return () => {
            cancelAnimationFrame(id)
            return {elapsedMs: Math.round(performance.now()-start), intervals, slow,
                    maxGapMs: intervals ? Math.round(worst) : null,
                    initialElements: initial, finalElements: nodes()}
        }
    }""")


def replay_matrix(viewport, actions, cases):
    sizes = [(viewport["width"], viewport["height"], viewport["input"] == "touch"),
             (1280, 720, False), (390, 844, True), (360, 800, True)]
    suites = [("", actions, 1)] + [(f"qa-{i}", case["steps"], case.get("repeat", 1))
                                  for i, case in enumerate(cases, 1)]
    return product(dict.fromkeys(sizes), suites)


class ContinuousError(PlayError):
    def __init__(self, index, reason):
        self.index = index
        super().__init__(f"第 {index} 步 连续复玩 {str(reason)[:450]}")


def continuous_round(page, actions, touch, errors, cancelled, *, first=False):
    """连续玩一轮。不在普通操作间插入留证截图，仍执行原断言、时长和 effect 校验。"""
    opening = opening_states(page, actions) if first else None
    for index, action in enumerate(actions, 1):
        if cancelled():
            raise ValueError("试玩中断，保留工程")
        if opening and index <= len(opening["values"]):
            continue
        try:
            if index > 1 and not action.get("quick") and not action.get("state"):
                prior = actions[index-2]
                if prior.get("quick") and prior.get("stableMs"):
                    settle_after_quick_input(page)
            observe(page, action, touch)
            if index == len(actions) or not actions[index].get("quick"):
                if errors or len(page.context.pages) != 1 or page.url.split("#")[0] != ORIGIN + "/":
                    raise PlayError("页面异常或发生跳转 " + " ".join(errors[:2]))
                if page.evaluate("document.documentElement.scrollWidth > innerWidth+1"):
                    raise PlayError("页面横向溢出")
        except (PlayError, Error) as exc:
            raise ContinuousError(index, exc) from exc


def restore_progress(page, entry):
    initial = dict(level=entry["level"], boss=entry.get("boss",False), state=entry.get("state",{}))
    ok = page.evaluate("""data => Promise.race([
        import('./main.js').then(async m => {
            if(typeof m.restoreGame!=='function') return false
            return (await m.restoreGame(data)) !== false
        }).catch(()=>false),
        new Promise(resolve=>setTimeout(()=>resolve(false),3500))
    ])""", initial)
    if not ok:
        raise PlayError(f"第 {entry['level']} 关无法恢复，检查 main.js 导出的 restoreGame 和正常进度加载逻辑")


def launch_case(page, entry, cancelled):
    # 隔离浏览器复用游戏自身的进度恢复函数。测试数据只能作为参数，绝不拼接脚本或交给宿主执行。
    advance = (entry or {}).get("advanceMs",0)
    if type(advance) is not int or not 0 <= advance <= 10000:
        raise PlayError("模拟推进时长无效")
    if advance:
        page.clock.install()
    page.goto(ORIGIN + "/")
    if entry:
        restore_progress(page, entry)
        while advance:
            if cancelled():
                raise ValueError("关卡试玩已中断")
            page.clock.run_for(min(250,advance))
            advance -= min(250,advance)


def sample_scene(page, entry, cancelled):
    """独立的真实时钟采样。与操作用例隔离，排除截屏和虚拟时间推进开销。"""
    page.goto(ORIGIN + "/")
    monitor = watch_frames(page)
    page.evaluate("() => new Promise(resolve => {requestAnimationFrame(() => resolve(true)); setTimeout(()=>resolve(false),500)})")
    if entry:
        restore_progress(page, entry)
    for _ in range(16 if entry else 4):
        if cancelled():
            raise ValueError("场景采样中断，保留工程")
        page.wait_for_timeout(250)
    return monitor.evaluate("finish => finish()")


def measure_scene(browser, files, size, entry, cancelled):
    # 不在正式回放页残留上版状态、缓存、虚拟时钟或错误。
    width, height, touch = size
    ctx = browser.new_context(service_workers="block", accept_downloads=False,
        is_mobile=touch, has_touch=touch, viewport={"width":width, "height":height})
    faults = []
    try:
        ctx.route("**/*", routing(files, faults, set()))
        ctx.route_web_socket("**/*", lambda ws:ws.close())
        page = ctx.new_page()
        page.set_default_timeout(4000)
        page.on("pageerror", lambda exc:faults.append(str(exc)[:150]))
        data = sample_scene(page, entry, cancelled)
        if faults:
            raise PlayError("场景采样错误 "+faults[0])
        return data
    finally:
        ctx.close()


def verify_game(files, actions, folder, viewport, cancelled, *, cases=(), engine="chromium",
                baseline_files=None):
    if engine not in ("chromium", "webkit"):
        raise ValueError("不支持的复验引擎")
    if engine == "webkit":
        import platform
        from importlib.metadata import version
        if (platform.system() == "Darwin" and platform.mac_ver()[0].startswith("14.")
                and version("playwright") != "1.58.0"):
            raise ValueError("macOS 14 的 WebKit 请用 uv run --with playwright==1.58.0 启动复验")
    results = []
    evidence_size = 0
    samples = {}
    with sync_playwright() as pw:
        try:
            browser = (pw.webkit.launch() if engine == "webkit" else
                       pw.chromium.launch(executable_path=browser_path(), chromium_sandbox=True))
        except Error as exc:
            raise ValueError(f"无法启动隔离浏览器，请核对 {engine}") from exc
        try:
            for (width, height, touch), (case_id, operations, rounds) in replay_matrix(viewport, actions, cases):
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
                if engine == "webkit" and touch:
                    ctx.add_init_script(path=Path(__file__).with_name("studio_web") / "touch.js")
                if not results:
                    ctx.add_init_script(path=Path(__file__).with_name("audio_probe.js"))
                ctx.add_init_script(path=Path(__file__).with_name("media_probe.js"))
                page = ctx.new_page()
                page.set_default_timeout(4000)
                page.on("pageerror", lambda exc, errors=errors: errors.append(str(exc)[:150]))
                entry = cases[int(case_id[3:])-1].get("entry") if case_id else None
                scene = old_scene = None
                if case_id and cases[int(case_id[3:])-1].get("measure"):
                    size = (width,height,touch)
                    cache = (size,json.dumps(entry,sort_keys=True))
                    if cache not in samples:
                        if baseline_files:
                            try:
                                old_scene = measure_scene(browser,baseline_files,size,entry,cancelled)
                            except (PlayError,Error):
                                # 旧包可能没有目标关卡的恢复入口，不能用首屏代替。
                                old_scene = None
                        scene = measure_scene(browser,files,size,entry,cancelled)
                        samples[cache] = (old_scene,scene)
                    old_scene, scene = samples[cache]
                launch_case(page,entry,cancelled)
                view = f"{width}x{height}-{'touch' if touch else 'mouse'}"
                prefix = f"{case_id}-{view}" if case_id else view
                opening = opening_states(page, operations)
                first = page.screenshot(path=folder / f"{prefix}-0.png")
                if opening and Image.open(BytesIO(first)).getcolors(1):
                    opening = []
                page.evaluate("window.__studioMedia()")
                layout = {}
                def inspect_layout(index):
                    if len(layout) < 4 and (notes := page.evaluate("window.__studioLayout()")):
                        if notes not in layout.values():
                            layout[f"{prefix}-{index}.png"] = notes
                inspect_layout(0)
                studio_live.screenshot(first, f"{prefix} · 首屏")
                evidence_size += len(first)
                if page.evaluate("document.documentElement.scrollWidth > innerWidth+1"):
                    raise PlayError(f"{prefix} 首屏横向溢出")
                monitor = watch_frames(page)
                inputs = watch_inputs(page) if any(op.get("quick") for op in operations) else None
                fast = ctx.new_cdp_session(page) if inputs and engine == "chromium" else None
                def quick_frame():
                    if not fast:
                        return page.screenshot()
                    png = fast.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})
                    return base64.b64decode(png["data"])

                steps = []
                frame = None
                def capture():
                    nonlocal frame, evidence_size
                    frame = f"{prefix}-{i}-drag.png"
                    evidence_size += len(page.screenshot(path=folder / frame))
                for i, step in enumerate(operations * rounds, 1):
                    if cancelled():
                        raise ValueError("试玩中断，保留工程")
                    if errors:
                        raise PlayError("试玩报错 " + " ".join(errors[:3]))
                    if opening and i <= len(opening["values"]):
                        at = opening["at"]
                        value = str(opening["values"][i-1])[:140]
                        steps.append(dict(action=step, before=value, after=value, ms=at, released=at,
                                          captured=at, openingFrame=True))
                        if rounds > 1:
                            steps[-1]["round"] = 1
                        (folder / f"{prefix}-{i}.png").write_bytes(first)
                        evidence_size += len(first)
                        if evidence_size > SCREENSHOT_LIMIT:
                            raise ValueError("试玩截图超过 256 MiB，请精简重复动作")
                        continue
                    try:
                        if steps and not step.get("quick") and "state" not in step:
                            previous = steps[-1]["action"]
                            if previous.get("quick") and previous.get("stableMs"):
                                steps[-1]["settleMs"] = settle_after_quick_input(page)
                        before = page.evaluate("Math.round(performance.now())")
                        sample = case_id and not frame and "drag" in step
                        rapid = i < len(operations)*rounds and operations[i%len(operations)].get("quick")
                        frames = {"take": quick_frame} if rapid and "effect" in step else None
                        steps.append(observe(page, step, touch, capture if sample else None, frames))
                        if rounds > 1:
                            steps[-1]["round"] = (i - 1) // len(operations) + 1
                        steps[-1]["ms"] = before
                        if inputs and "state" not in step:
                            timing = inputs.evaluate("read => read()")
                            if step.get("quick"):
                                steps[-1].update(timing)
                        steps[-1]["captured"] = page.evaluate("Math.round(performance.now())")
                    except (PlayError, Error) as exc:
                        failed = page.screenshot(path=folder / f"{prefix}-{i}-failure.png", timeout=2000)
                        studio_live.screenshot(failed, f"{prefix} · 第 {i} 步未通过")
                        cycle = f"第 {(i-1)//len(operations)+1} 轮 " if rounds > 1 else ""
                        gap = ""
                        if inputs and step.get("quick"):
                            timing = inputs.evaluate("read => read()")
                            if timing:
                                gap = f"（距上次释放，按下 {timing['gapMs']} ms，释放 {timing['releaseGapMs']} ms）"
                        fault = f" 页面异常 {errors[0][:120]}" if errors else ""
                        raise PlayError(f"{prefix} {cycle}第 {(i-1)%len(operations)+1} 步 {str(exc)[:500]}{gap}{fault}") from exc
                    image = frames["image"] if frames else quick_frame() if rapid else page.screenshot()
                    (folder / f"{prefix}-{i}.png").write_bytes(image)
                    if not rapid:
                        page.evaluate("window.__studioMedia()")
                        inspect_layout(i)
                        studio_live.screenshot(image, f"{prefix} · 第 {i} 步")
                    evidence_size += len(image)
                    if evidence_size > SCREENSHOT_LIMIT:
                        raise ValueError("试玩截图超过 256 MiB，请精简重复动作")
                    if page.evaluate("document.documentElement.scrollWidth > innerWidth+1"):
                        raise PlayError(f"{prefix} 页面横向溢出")
                    if Image.open(BytesIO(image)).getcolors(1):
                        raise PlayError("游戏画面为空白")
                if errors or page.url.split("#")[0] != ORIGIN + "/" or len(ctx.pages) != 1:
                    raise PlayError("试玩报错或游戏发生跳转 " + " ".join(errors[:3]))
                result = {"view": view, "steps": steps, "loaded": sorted(loaded),
                          "performance": monitor.evaluate("finish => finish()")}
                if scene is not None:
                    result["scenePerformance"] = scene
                    if baseline_files:
                        result["baselinePerformance"] = old_scene
                if layout:
                    result["layout"] = layout
                if frame:
                    result["gestureFrame"] = frame
                if engine == "webkit":
                    result["browser"] = engine
                    result["version"] = browser.version
                    result["inputMode"] = "tap+simulated-drag-hold" if touch else "mouse"
                if not results:
                    page.wait_for_timeout(220)
                    sound = page.evaluate("window.__studioAudio()")
                    pcm = base64.b64decode(sound.pop("pcm"), validate=True)
                    if pcm and len(pcm) <= 480000 and len(pcm)%2 == 0:
                        with wave.open(str(folder / "audio-sample.wav"), "wb") as wav:
                            wav.setparams((1, 2, 16000, 0, "NONE", ""))
                            wav.writeframes(pcm)
                    result["sound"] = sound
                result.update(media=page.evaluate("window.__studioMedia()"),
                              graphics=page.evaluate("window.__studioGraphics()"))
                if case_id:
                    result["case"] = case_id
                if entry:
                    result["entry"] = entry
                # 对设计为可重复的路径，用全新页面复测快速重进，避免逐步截屏掩盖资源竞态。
                if rounds > 1 and view == results[0]["view"]:
                    page.close()
                    page = ctx.new_page()
                    page.set_default_timeout(4000)
                    page.on("pageerror", lambda exc, errors=errors: errors.append(str(exc)[:150]))
                    launch_case(page,entry,cancelled)
                    for cycle in (1, 2):
                        try:
                            continuous_round(page, operations, touch, errors, cancelled, first=cycle == 1)
                        except ContinuousError as exc:
                            number = (cycle-1)*len(operations)+exc.index
                            page.screenshot(path=folder / f"{prefix}-{number}-failure.png", timeout=2000)
                            raise PlayError(f"{prefix} 第 {cycle} 轮 {exc}") from exc
                    result["continuousRounds"] = 2
                results.append(result)
                ctx.close()
        except Error as exc:
            raise PlayError(f"试玩操作未完成 {str(exc)[:450]}") from exc
        finally:
            browser.close()
    return results
