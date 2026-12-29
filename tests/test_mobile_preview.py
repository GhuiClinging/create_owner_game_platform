"""扫码试玩默认仅监听回环地址。显式指定网卡后，短时共享合成样本。"""
import base64
import ipaddress
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pytest

from pi_factory import game_preview, mobile_preview
from tests.test_creation import HTML, message, wait
from tests.test_studio import call, rejected, choose_project

pytest_plugins = ["tests.test_studio", "tests.test_creation"]


@pytest.fixture
def prototype(service, calls, monkeypatch):
    monkeypatch.setattr(mobile_preview, "interfaces", lambda: {
        "127.0.0.1": ("offline", ipaddress.ip_network("127.0.0.0/8"))
    })
    key = call(service, "messages", message("direct"))["id"]
    v = wait(service, key, "ready")["versions"][0]
    return key, f"projects/{key}/versions/{v['id']}", dict(
        revision=1, sha256=v["sha256"], action="mobile", address="127.0.0.1")


def inaccessible(url):
    try:
        with urlopen(url, timeout=2):
            pytest.fail("仍能访问")
    except HTTPError as exc:
        assert exc.code == 404
    except (URLError, ConnectionResetError):
        pass


def test_mobile_links(service, prototype, monkeypatch):
    key, path, body = prototype
    assert call(service, path + "/mobile")["link"] is None
    rejected(422, service, path, dict(body, address="0.0.0.0"))
    rejected(409, service, path, dict(body, sha256="a"*64))
    rejected(409, service, path, dict(body, revision=2))
    share = call(service, path, body)
    assert base64.b64decode(share["qr"].split(",")[1]).startswith(b"\x89PNG")
    url = share["url"]
    assert url == call(service, path + "/mobile")["link"]["url"]
    assert key not in url and int(url.split(":")[2].split("/")[0]) != int(service.split(":")[2])
    with urlopen(url) as r:
        assert r.read() == HTML.encode()
        assert r.headers["cache-control"] == "no-store"
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    for suffix in ["api/projects", "admin", "source.zip", "task.json", "~1/index.html"]:
        inaccessible(url.replace("index.html",suffix))
        inaccessible(url.rsplit("/",2)[0]+"/"+suffix)
    inaccessible(Request(url, headers={"Host": "localhost:1234"}))
    rejected(405, service, url, {})
    monkeypatch.setattr(mobile_preview, "TTL", .6)
    new = call(service, path, body)["url"]
    inaccessible(url)
    time.sleep(.75)
    inaccessible(new)
    assert call(service, path + "/mobile")["link"] is None
    new = call(service, path, body)["url"]
    call(service, path, dict(body, revision=2, action="closeMobile"))
    inaccessible(new)


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_qr_flow(service, prototype):
    from playwright.sync_api import sync_playwright, expect
    key, path, _ = prototype
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(service)
        choose_project(page, key)
        expect(page.locator("#phone")).to_be_visible()
        for width in (761, 390, 320):
            page.set_viewport_size({"width":width,"height":800})
            if width==390:
                page.click("#playTab")
            expect(page.locator("#phone")).to_be_in_viewport(ratio=1)
            assert page.locator("footer").evaluate("el=>el.scrollWidth<=el.clientWidth")
        page.click("#phone")
        page.click("#openPhone")
        expect(page.locator("#phoneCode")).to_be_visible()
        assert page.locator("#phoneShare").evaluate("el=>el.scrollWidth<=el.clientWidth")
        url = page.locator("#phoneUrl").input_value()
        page.click("#closePhone")
        mobile = browser.new_page(is_mobile=True, has_touch=True, viewport={"width":390,"height":844})
        mobile.goto(url)
        mobile.touchscreen.tap(120, 380)
        expect(mobile.locator("button")).to_have_text("已点亮")
        page.set_viewport_size({"width":1280,"height":720})
        page.reload()
        choose_project(page, key)
        page.click("#phone")
        expect(page.locator("#phoneUrl")).to_have_value(url)
        page.click("#revokePhone")
        expect(page.locator("#phoneStatus")).to_have_text("手机链接已撤销。")
        inaccessible(url)
        browser.close()


@pytest.mark.skipif(not os.getenv("CHUANGYOU_TEST_LAN"), reason="需指定私网网卡并临时安装 zxing-cpp")
def test_lan_static_modules(monkeypatch):
    from io import BytesIO
    from PIL import Image
    from playwright.sync_api import sync_playwright, expect
    import zxingcpp

    address = next(ip for ip, (name, _) in mobile_preview.interfaces().items()
                   if name == os.environ["CHUANGYOU_TEST_LAN"])
    files = {
        "index.html": b'<meta name="viewport" content="width=device-width"><button>0</button>'
                      b'<script type="module" src="./start.js"></script>',
        "start.js": b"""const b=document.querySelector('button')
            b.textContent=await (await fetch('./status.txt')).text()
            b.onpointerdown=e=>b.textContent=e.pointerType""",
        "status.txt": b"loaded",
    }
    monkeypatch.setattr(mobile_preview, "TTL", 30)
    shares = mobile_preview.Shares()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True,
                                     args=["--no-proxy-server"])
        page = browser.new_page(is_mobile=True, has_touch=True, viewport={"width":390,"height":844})
        try:
            link = shares.open("test",address,files)
            server = shares.links["test"]
            image = Image.open(BytesIO(base64.b64decode(link["qr"].split(",")[1])))
            decoded = zxingcpp.read_barcode(image.convert("L")).text
            assert decoded == link["url"]
            page.goto(decoded,timeout=5000)
            button=page.locator("button")
            expect(button).to_have_text("loaded")
            button.tap(timeout=2500)
            expect(button).to_have_text("touch")
        finally:
            shares.shutdown()
            browser.close()
        server.thread.join(timeout=3)
        assert not server.thread.is_alive()
