"""端到端验收统一考场。仅访问本机临时端口，结果与用户数据库隔离。"""

import io
import json
import math
import re
import socket
import threading
import time
from contextlib import ExitStack
from pathlib import Path

import uvicorn
import zxingcpp
from PIL import Image
from playwright.sync_api import Page, expect, sync_playwright

from loom_arena.config import load_config
from loom_arena.server import create_app
from loom_arena.storage import SessionStore

OUT = Path("output/playwright/unified").resolve()


def nav(page: Page, name: str) -> None:
    page.locator(f'nav a[href="#{name}"]').click()


def draw(phone: Page, start, end, ms: int, steps: int = 20) -> None:
    """使用浏览器原生指针事件，含真实经过时间。"""
    mouse = phone.mouse
    mouse.move(*start)
    mouse.down()
    started = time.monotonic()
    if end:
        for j in range(1, steps + 1):
            t = (1 - math.cos(math.pi * j / steps)) / 2
            delay = ms * j / steps - 1000 * (time.monotonic() - started)
            if delay > 0:
                phone.wait_for_timeout(delay)
            mouse.move(*(a + t * (b - a) for a, b in zip(start, end)))
    else:
        phone.wait_for_timeout(ms)
    mouse.up()


def run_paper(page: Page, mode: str) -> None:
    nav(page, "physical")
    expect(page.locator("[data-exam]")).to_have_count(6)
    page.locator("[data-exam=puppet_human_mirror]").click()
    page.locator("#physical-mode").select_option(mode)
    page.locator("#physical-start").click()


def mirror(page: Page, phone: Page, db: SessionStore) -> Path:
    page.locator("[data-remote=puppet]").click()
    expect(phone.locator("#state")).to_have_text("靶纸已就绪")
    phone.evaluate("""() => {
        window.flashes = [];
        const f = document.querySelector("#feedback");
        new MutationObserver(() => {
            if (!f.hidden) window.flashes.push([f.textContent, getComputedStyle(f).animationName]);
        }).observe(f, {childList:true});
    }""")
    run_paper(page, "human_mirror")
    tick = time.monotonic()
    for step in range(1, 21):
        paper = phone.locator(f'#paper[data-step="{step}"]')
        data = paper.evaluate("el => ({...el.dataset})")
        start, end = json.loads(data["start"]), json.loads(data["end"])
        if step == 6:
            expect(page.locator(".phy-event").first).to_contain_text("落点偏差")
            phone.screenshot(path=OUT / "puppet.png")
        for j in range(int(data["count"])):
            if j:
                phone.wait_for_timeout(115)
            draw(phone, start, end, int(float(data["duration"])))
        expect(phone.locator("#feedback")).to_be_visible()
    expect(phone.locator("#state")).to_have_text("本次考试已结束")
    flashes = phone.evaluate("window.flashes")
    assert len(flashes) == 20 and all("偏差" in s and a == "flash" for s, a in flashes), flashes
    expect(page.frame_locator("#physical-report").locator("main")).to_be_visible()
    (row,) = db.exam_library()
    assert row["kind"] == "human_mirror"
    report = db.exam_result(row["run_id"])
    assert len(report.actions) == 22 and all(a.main for a in report.actions)
    print(f"镜像 20 题，22 笔，20 次动画反馈，{time.monotonic() - tick:.1f} 秒")
    return OUT / row["run_id"] / "physical_report.html"


def cloth(page: Page, phone: Page, url: str) -> None:
    nav(page, "home")
    page.locator("[data-remote=swipe]").click()
    phone.wait_for_url("**/cloth/swipe*")
    rec = phone.locator("[data-recorder][data-session-id]")
    sid = rec.get_attribute("data-session-id")
    expect(page.locator("#live")).to_contain_text("已连接")
    res = page.request.post(url + f"api/v1/sessions/{sid}/inject", data={"kind": "match_modal"})
    assert res.ok, res.text()
    phone.locator("aside button").click()
    expect(phone.locator("[data-check=interruptions].done")).to_have_count(1)
    for j in range(20):
        x = 80 if j % 2 else 310
        draw(phone, [x, 360], [390 - x, 360], 155, steps=9)
        phone.wait_for_timeout(285)
    expect(phone.locator("[data-check=swipes].done")).to_have_count(1)
    expect(phone.locator("[data-check=cards].done")).to_have_count(1)
    expect(page.locator("#live")).to_contain_text("滑动样本已满")
    page.locator("[data-remote=chat]").click()
    phone.wait_for_url("**/cloth/chat*")
    rec.wait_for()
    for word in ["hi", "ok", "bye"]:
        for char in word:
            phone.locator("#key_" + char).click()
        phone.locator("#btn_send").click()
    expect(phone.locator("#samples-ready")).to_have_text("样本已饱满，可随时交卷")
    phone.locator("#checklist summary").click()
    expect(phone.locator("#checklist.complete li.done")).to_have_count(4)
    expect(phone.locator("dialog:visible, aside:visible")).to_have_count(0)
    expect(page.locator(".phone-counts .ok")).to_have_count(4)
    phone.screenshot(path=OUT / "checklist.png")
    phone.locator("#checklist summary").click()
    phone.get_by_text("结束并保存").click()
    expect(page.locator("#live")).to_contain_text("手机已保存")
    page.locator("#save .primary").click()
    page.get_by_text("给机器考试", exact=True).first.click()
    page.get_by_text("离线模拟", exact=True).first.click()
    page.locator('[name="actions"]').fill("16")
    page.locator('#exam [name="name"]').fill("浏览器离线样本")
    page.get_by_text("开始考试", exact=True).first.click()
    expect(page.frame_locator("#paper").locator("h1")).to_have_text("浏览器离线样本", timeout=90000)
    print("清单四项达标，已录制并用此卷生成行为报告")


def download(page: Page, mode: str, marker: str, filename: str) -> Path:
    page.locator(f"[data-compare={mode}]").click()
    page.locator("#physical-compare").click()
    frame = page.frame_locator("#physical-preview")
    expect(frame.locator("main")).to_contain_text(marker)
    if mode == "joint":
        expect(frame.locator("main")).to_contain_text("浏览器离线样本")
        expect(frame.locator("main")).not_to_contain_text("待考")
    with page.expect_download() as event:
        page.locator("#phy-preview a[download]").click()
    dest = OUT / filename
    event.value.save_as(dest)
    return dest


def exercise(page: Page, phone: Page, db: SessionStore, url: str) -> None:
    page.goto(url)
    for name, selector in [
        ("home", "#qr"),
        ("record", "#entry"),
        ("physical", "#physical-start"),
        ("exam", "#self-audit"),
        ("library", "#exam-archive"),
        ("diff", "#exam-compare"),
    ]:
        nav(page, name)
        page.locator(selector).wait_for(state="attached")
    nav(page, "lessons")
    expect(page.frame_locator("#paper").locator("math")).to_have_count(14)
    nav(page, "home")
    qr = page.locator("#qr")
    qr.evaluate("el => el.decode()")
    code = zxingcpp.read_barcode(Image.open(io.BytesIO(qr.screenshot())))
    assert code and code.text == url + "mobile", code
    phone.goto(code.text)
    expect(phone.locator("#rounds")).to_have_text("5/5 轮")
    expect(phone.locator("#status")).to_have_text("已连接")
    expect(phone.locator("#rtt")).to_have_text(re.compile(r"[0-9.]+ ms"))
    print("7 个页面，14 节公式，屏幕二维码解码成功，5 轮校时", phone.locator("#rtt").inner_text())
    phone.screenshot(path=OUT / "mobile.png")
    page.screenshot(path=OUT / "home.png", full_page=True)
    report = mirror(page, phone, db)
    cloth(page, phone, url)
    nav(page, "exam")
    page.locator("#self-audit").click()
    audit = page.locator("#audit-result")
    for text in ["故障捕获 8/8", "正常通过 2/2", "误报 0"]:
        expect(audit).to_contain_text(text)
    print("考官自检", audit.inner_text().splitlines()[:6])
    for _ in range(2):
        run_paper(page, "offline_replay")
        expect(page.frame_locator("#physical-report").locator("main")).to_contain_text("配对数")
    nav(page, "library")
    expect(page.locator(".phy-record")).to_have_count(4)
    nav(page, "diff")
    paths = [
        report,
        download(page, "diff", "改善", "physical_diff.html"),
        download(page, "mirror", "配对数", "mirror.html"),
        download(page, "joint", "综合联考总成绩单", "joint_scorecard.html"),
    ]
    page.close()
    phone.close()
    for path in paths:
        offline = page.context.new_page()
        offline.goto(path.as_uri())
        expect(offline.locator("main")).to_contain_text("评测溯源诚实横幅")
        if path == report:
            expect(offline.locator("svg")).to_have_count(6)
        print(path.name, offline.locator("h1").inner_text())
        offline.close()


def check(db: SessionStore, url: str) -> None:
    with sync_playwright() as pw, ExitStack() as stack:
        browser = pw.chromium.launch(channel="chrome")
        stack.callback(browser.close)
        ctx = browser.new_context(viewport={"width": 1440, "height": 980})
        stack.callback(ctx.close)
        errors, external = [], []

        def intercept(route):
            if route.request.url.startswith((url, OUT.as_uri() + "/")):
                route.continue_()
            else:
                external.append(route.request.url)
                route.abort()

        def listen(p):
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.on(
                "websocket",
                lambda ws: None if ws.url.startswith("ws" + url[4:]) else external.append(ws.url),
            )
            p.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        ctx.route("**/*", intercept)
        ctx.on("page", listen)
        expect.set_options(timeout=20000)
        page, phone = ctx.new_page(), ctx.new_page()
        phone.set_viewport_size({"width": 390, "height": 844})
        try:
            exercise(page, phone, db, url)
        except Exception:
            for p in ctx.pages:
                print(p.url, p.locator("body").inner_text(timeout=1500)[:500])
            raise
        finally:
            print(browser.version, "浏览器错误", errors, "外部请求", external)
        assert not errors and not external


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    cfg.arena.host = "127.0.0.1"
    cfg.arena.artifacts_dir = OUT
    cfg.gateway.base_url = cfg.virtual_stage.http_base_url = "http://127.0.0.1:1"
    cfg.cloth.interference.enabled = False
    with SessionStore(":memory:") as db, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        cfg.arena.port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(cfg, db), log_level="error"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                assert worker.is_alive() and time.monotonic() < deadline
                time.sleep(0.05)
            check(db, f"http://127.0.0.1:{cfg.arena.port}/")
        finally:
            server.should_exit = True
            worker.join(timeout=30)
            assert not worker.is_alive()
