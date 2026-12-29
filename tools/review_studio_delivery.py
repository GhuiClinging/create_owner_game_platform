"""匿名评看已复验作品。随机顺序，先看图再实际操作，结果只写本机。"""
import argparse
import json
import mimetypes
import re
import secrets
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

from pi_factory import game_preview, mobile_preview
from tools.verify_studio_delivery import read_delivery

REVIEW = "https://review.invalid/"
GAME = game_preview.ORIGIN + "/"
RATINGS = {"goal": "首屏目标", "art": "美术一致性", "input": "操作与反馈",
           "sound": "声音与动作", "replay": "重玩体验"}


def sample(folder):
    proof = json.loads((folder/"verification.json").read_bytes())
    site = read_delivery((folder/"web.zip").read_bytes(), "web")
    if game_preview.fingerprint(site) != proof["web"]:
        raise ValueError("Web 包与复验记录不匹配")
    row = proof["steps"][0]
    name = row["view"]
    if not re.fullmatch(r"\d+x\d+-(mouse|touch)",name):
        raise ValueError("无效视口")
    images = {}
    for i in [0, *game_preview.sample_steps(row["steps"])]:
        path = folder/f"{name}-{i}.png"
        if path.is_symlink() or not path.is_file():
            raise ValueError("复验截图缺失")
        images[str(len(images))+".png"] = path.read_bytes()
    return site, images


def open_sample(browser, site, images, number, count):
    ctx = browser.new_context(viewport={"width":1250, "height":850},
                              accept_downloads=False, service_workers="block")
    def route(request):
        url = request.request.url
        path = unquote(urlsplit(url).path[1:])
        headers = {"X-Content-Type-Options":"nosniff","Cache-Control":"no-store"}
        if url == REVIEW:
            headers["Content-Security-Policy"] = (
                "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; frame-src https://game.invalid; form-action 'none'")
            html = Path(__file__).with_name("review_studio_delivery.html").read_text()
            request.fulfill(body=html,content_type="text/html;charset=utf-8",headers=headers)
        elif url.startswith(REVIEW) and path in images:
            request.fulfill(body=images[path],content_type="image/png",headers=headers)
        elif url.startswith(GAME) and path in site:
            headers.update({"Content-Security-Policy":mobile_preview.policy(GAME,REVIEW.rstrip("/")),
                            "Access-Control-Allow-Origin":"null"})
            request.fulfill(body=site[path],headers=headers,
                            content_type=mimetypes.guess_type(path)[0] or "application/octet-stream")
        else:
            request.abort()
    ctx.route("**/*",route)
    ctx.route_web_socket("**/*",lambda ws:ws.close())
    page = ctx.new_page()
    page.goto(REVIEW)
    page.evaluate("data => setup(data)", dict(number=number,count=count,ratings=RATINGS,images=list(images)))
    return page


def review(folders, output):
    order = list(folders)
    secrets.SystemRandom().shuffle(order)
    with output.open("x", encoding="utf-8") as stream, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False,executable_path=game_preview.browser_path(),chromium_sandbox=True)
        try:
            for i, folder in enumerate(order,1):
                site, images = sample(folder)
                page = open_sample(browser,site,images,i,len(order))
                page.locator("form[data-complete]").wait_for(state="attached",timeout=0)
                response = page.evaluate("window.verdict")
                page.context.close()
                stream.write(json.dumps(dict(number=i,web=game_preview.fingerprint(site),ratings=response),
                                        ensure_ascii=False)+"\n")
                stream.flush()
        finally:
            browser.close()
    for index, folder in enumerate(order,1):
        print(f"样本 {index} · {folder}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders",nargs="+",type=Path,help="一个或多个交付复验目录")
    parser.add_argument("--output",type=Path,required=True,help="新的 JSONL 评分文件")
    review(**vars(parser.parse_args()))
