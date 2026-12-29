"""在同一浏览器页面反复运行独立验收中的闭环用例。仅使用本地复验包，不调用模型。"""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import time
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from pi_factory import game_preview as replay
from tools.verify_studio_delivery import read_delivery


def load_case(directory, case):
    proof = json.loads((directory / "verification.json").read_bytes())
    files = read_delivery((directory / "web.zip").read_bytes(), "web")
    if replay.fingerprint(files) != proof["web"]:
        raise ValueError("Web 包与复验记录不匹配")
    saved = read_delivery((directory / "source.zip").read_bytes(), "source")
    suite = json.loads(saved["acceptance.json"])
    if suite != proof.get("acceptance") or not 1 <= case <= len(suite["cases"]):
        raise ValueError("验收用例缺失或不匹配")
    selected = suite["cases"][case-1]
    steps = replay.scenarios(json.dumps(selected["steps"]), minimum=1)
    return files, steps, selected.get("repeat", 1)


def soak(directory, output, *, case, seconds, engine="chromium", desktop=False, collect=False):
    if engine not in {"chromium", "webkit"} or seconds < 1:
        raise ValueError("请选择 chromium 或 webkit 和正数秒数")
    if collect and engine != "chromium":
        raise ValueError("主动回收仅支持 Chromium")
    files, actions, repeat = load_case(directory, case)
    output.mkdir(parents=True, exist_ok=False)
    view = {"width": 1280, "height": 720} if desktop else {"width": 390, "height": 844}
    report = dict(web=replay.fingerprint(files), case=case, engine=engine, viewport=view,
                  touch=not desktop, requestedSeconds=seconds, stepsPerRound=len(actions),
                  rounds=0, samples=[], passed=False, collect=collect)
    with sync_playwright() as pw:
        browser = (pw.chromium.launch(executable_path=replay.browser_path(), chromium_sandbox=True)
                   if engine == "chromium" else pw.webkit.launch())
        ctx = page = cdp = None
        try:
            report["version"] = browser.version
            ctx = browser.new_context(service_workers="block", accept_downloads=False,
                                      viewport=view, has_touch=not desktop, is_mobile=not desktop)
            errors = []
            ctx.route("**/*", replay.routing(files, errors, set()))
            ctx.route_web_socket("**/*", lambda ws: ws.close())
            if not desktop and engine == "webkit":
                ctx.add_init_script(path=Path(replay.__file__).with_name("studio_web") / "touch.js")
            page = ctx.new_page()
            page.set_default_timeout(4000)
            page.on("pageerror", lambda exc: errors.append(str(exc)[:160]))
            page.goto(replay.ORIGIN + "/")
            clock = replay.watch_frames(page)
            cdp = ctx.new_cdp_session(page) if engine == "chromium" else None
            start = time.monotonic()

            def sample(*, after_gc=False):
                if after_gc:
                    cdp.send("HeapProfiler.collectGarbage")
                row = dict(round=report["rounds"], elapsed=round(time.monotonic()-start, 2),
                           elements=page.evaluate("document.getElementsByTagName('*').length"))
                if after_gc:
                    row["afterGC"] = True
                if cdp:
                    row["heapBytes"] = cdp.send("Runtime.getHeapUsage")["usedSize"]
                    row.update(cdp.send("Memory.getDOMCounters"))
                report["samples"].append(row)

            def check():
                if errors or len(ctx.pages) != 1 or page.url.split("#")[0] != replay.ORIGIN + "/":
                    raise replay.PlayError("页面异常或发生跳转 " + " ".join(errors[:2]))
                if page.evaluate("document.documentElement.scrollWidth > innerWidth+1"):
                    raise replay.PlayError("页面横向溢出")

            sample()
            page.screenshot(path=output/"initial.png")
            while report["rounds"] < max(2, repeat) or time.monotonic() - start < seconds:
                replay.continuous_round(page, actions, not desktop, errors, lambda: False,
                                        first=not report["rounds"])
                page.wait_for_timeout(250)
                check()
                report["rounds"] += 1
                if report["rounds"] == 1 or time.monotonic()-start >= report["samples"][-1]["elapsed"] + 10:
                    sample()
                    if collect:
                        sample(after_gc=True)
            page.screenshot(path=output/"final.png")
            check()
            sample()
            if collect:
                sample(after_gc=True)
            report["performance"] = clock.evaluate("finish => finish()")
            report["passed"] = True
            return report
        except Exception as exc:
            report["error"] = str(exc)[:500]
            if isinstance(exc, replay.ContinuousError):
                report["step"] = exc.index
            if page and not page.is_closed():
                with suppress(Error):
                    page.screenshot(path=output/"failure.png", timeout=2000)
            raise
        finally:
            try:
                (output/"soak.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
                if cdp:
                    with suppress(Error):
                        cdp.detach()
                if ctx:
                    ctx.close()
            finally:
                browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="包含复验记录和两份 ZIP 的目录")
    parser.add_argument("output", type=Path, help="新证据目录")
    parser.add_argument("--case", type=int, required=True, help="以重开或恢复初态结束的独立用例序号，从 1 开始")
    parser.add_argument("--seconds", type=int, default=300, help="至少持续秒数，结束前完成本轮，至少两轮")
    parser.add_argument("--engine", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--collect", action="store_true", help="另测垃圾回收后留存量，会扰动帧间隔，仅限 Chromium")
    result = soak(**vars(parser.parse_args()))
    print(f"通过 {result['rounds']} 轮，观察 {result['performance']['elapsedMs']} ms")
