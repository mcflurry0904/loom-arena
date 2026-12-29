"""在独立临时库启动 loom-arena serve，验收实际发布页面和整条任务引导。"""

import io
import json
import math
import os
import re
import socket
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

import httpx
import yaml
import zxingcpp
from PIL import Image
from playwright.sync_api import Page, expect, sync_playwright

from loom_arena.storage import SessionStore

OUT = Path("output/playwright/unified").resolve()


def nav(page: Page, name: str) -> None:
    page.locator(f'nav a[href="#{name}"]').click()


def close_drawer(page: Page) -> None:
    page.get_by_role("dialog").locator(".ant-drawer-close").click()
    expect(page.get_by_role("dialog")).to_have_count(0)


def select_mode(page: Page, field: str, label: str) -> None:
    page.locator(f".ant-select-selector:has({field})").click()
    page.locator(".ant-select-dropdown:visible").get_by_text(label, exact=True).click()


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


def run_paper(page: Page) -> None:
    page.get_by_text("自由选卷", exact=True).click()
    page.get_by_text("体能考", exact=True).first.click()
    expect(page.locator("[data-exam]")).to_have_count(6)
    page.locator("[data-exam=puppet_human_mirror]").click()
    select_mode(page, "#physical-mode", "离线快速体验")
    page.locator("#physical-start").click()
    expect(page.get_by_role("dialog")).to_contain_text("逐笔回看")
    page.get_by_text("原始报告", exact=True).click()
    expect(page.frame_locator("#paper").locator("main")).to_contain_text("配对数")
    close_drawer(page)


def mirror(page: Page, phone: Page, db: SessionStore) -> Path:
    page.get_by_text("切换到靶纸", exact=True).click()
    expect(phone.locator("#state")).to_have_text("靶纸已就绪")
    phone.evaluate("""() => {
        window.flashes = [];
        const f = document.querySelector("#feedback");
        new MutationObserver(() => {
            if (!f.hidden) window.flashes.push([f.textContent, getComputedStyle(f).animationName]);
        }).observe(f, {childList:true});
    }""")
    expect(page.locator(".workflow")).to_contain_text("靶纸已就绪")
    page.locator("#physical-start").click()
    tick = time.monotonic()
    for step in range(1, 21):
        paper = phone.locator(f'#paper[data-step="{step}"]')
        data = paper.evaluate("el => ({...el.dataset})")
        start, end = json.loads(data["start"]), json.loads(data["end"])
        if step == 6:
            expect(page.locator(".live-event").first).to_contain_text("落点偏差")
            phone.screenshot(path=OUT / "puppet.png")
        for j in range(int(data["count"])):
            if j:
                phone.wait_for_timeout(115)
            draw(phone, start, end, int(float(data["duration"])))
        expect(phone.locator("#feedback")).to_be_visible()
    expect(phone.locator("#state")).to_have_text("本次考试已结束")
    flashes = phone.evaluate("window.flashes")
    assert len(flashes) == 20 and all("偏差" in s and a == "flash" for s, a in flashes), flashes
    expect(page.locator(".workflow")).to_contain_text("轮到机器了")
    expect(page.locator(".workflow")).to_contain_text("离线快速体验")
    (row,) = (r for r in db.exam_library() if r["kind"] == "human_mirror")
    report = db.exam_result(row["run_id"])
    assert len(report.actions) == 22 and all(a.main for a in report.actions)
    page.get_by_text("模拟机器做同一套题").click()
    expect(page.locator(".duel button")).to_have_count(20)
    page.screenshot(path=OUT / "paired.png")
    page.locator(".duel button").last.click()
    expect(page.locator(".duel")).to_contain_text("第 20 题")
    expect(page.locator(".duel polyline")).to_have_count(2)
    page.get_by_text("查看完整对照与下载").click()
    expect(page.frame_locator(".full-frame").locator("main")).to_contain_text("配对数")
    close_drawer(page)
    nav(page, "home")
    print(f"镜像 20 题，22 笔，20 次动画反馈，{time.monotonic() - tick:.1f} 秒")
    return OUT / row["run_id"] / "physical_report.html"


def cloth(page: Page, phone: Page, url: str) -> None:
    page.locator("[data-task=record]").click()
    page.get_by_label("录制备注").fill("自然样本")
    page.locator("[data-remote=swipe]").click()
    phone.wait_for_url("**/cloth/swipe*")
    rec = phone.locator("[data-recorder][data-session-id]")
    sid = rec.get_attribute("data-session-id")
    expect(page.locator("#live")).to_contain_text("1 台正在录制")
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
    expect(page.locator("#live")).to_contain_text("已达到 ML 数量要求")
    page.screenshot(path=OUT / "recording.png")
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
    expect(page.locator(".counts .good")).to_have_count(4)
    phone.screenshot(path=OUT / "checklist.png")
    phone.locator("#checklist summary").click()
    phone.get_by_text("结束并保存").click()
    expect(page.locator("#live")).to_contain_text("手机已保存")
    page.get_by_role("button", name="保存并设为默认标准卷").click()
    page.get_by_text("拿这份标准卷去考考机器").click()
    expect(page.locator(".workflow")).to_contain_text("自然样本")
    page.get_by_text("下一步，检查环境").click()
    expect(page.locator("#behavior-start")).to_be_disabled()
    expect(page.locator(".workflow")).to_contain_text("请在本机启动 3D 舞台")
    page.set_viewport_size({"width": 360, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=OUT / "check-stage.png", full_page=True)
    page.set_viewport_size({"width": 1440, "height": 920})
    select_mode(page, "#capture-mode", "离线模拟")
    page.locator("#actions").fill("16")
    page.locator("#run-name").fill("浏览器离线样本")
    page.locator("#behavior-start").click()
    expect(page.get_by_role("dialog")).to_contain_text("四项诊断", timeout=90000)
    page.get_by_text("原始报告", exact=True).click()
    expect(page.frame_locator("#paper").locator("h1")).to_have_text("浏览器离线样本")
    close_drawer(page)
    expect(page.locator("#run-name")).to_have_value("浏览器离线样本")
    nav(page, "home")
    print("清单四项达标，已录制并用此卷生成行为报告")


def download(page: Page, mode: str, marker: str, filename: str) -> Path:
    if mode == "joint":
        page.get_by_role("button", name="综合联考总单").click()
    else:
        machines = page.get_by_role("row").filter(
            has=page.get_by_role("cell", name="体能卷", exact=True)
        )
        expect(machines).to_have_count(2)
        machines.first.get_by_role("checkbox").check()
        if mode == "mirror":
            human = page.get_by_role("row").filter(
                has=page.get_by_role("cell", name="人手同卷", exact=True)
            )
            human.get_by_role("checkbox").check()
            page.get_by_role("button", name="机手同卷对照").click()
            page.get_by_role("button", name="生成机手对照").click()
        else:
            machines.last.get_by_role("checkbox").check()
            page.get_by_role("button", name="前后对比").click()
            page.get_by_role("button", name="开始对比").click()
    frame = page.frame_locator("iframe.full-frame")
    expect(frame.locator("main")).to_contain_text(marker)
    if mode == "joint":
        expect(frame.locator("main")).to_contain_text("浏览器离线样本")
        expect(frame.locator("main")).not_to_contain_text("待考")
    with page.expect_download() as event:
        page.get_by_role("link", name="下载离线报告").click()
    dest = OUT / filename
    event.value.save_as(dest)
    close_drawer(page)
    if mode != "joint":
        page.get_by_role("button", name=re.compile(r"清\s*空")).click()
    return dest


def exercise(page: Page, phone: Page, db: SessionStore, url: str) -> None:
    page.goto(url)
    expect(page.locator("nav a")).to_have_count(3)
    expect(page.locator("[data-task]")).to_have_count(4)
    expect(page.locator("[data-exam]")).to_have_count(0)
    for width in (320, 390, 768, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 920})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.screenshot(path=OUT / "home.png", full_page=True)
    nav(page, "lessons")
    expect(page.frame_locator("#lessons-paper").locator("math")).to_have_count(14)
    nav(page, "home")
    # 在模拟手势入库前执行，避免将自动化脚本的指针数据误当成真人留出样本。
    page.locator("[data-task=try]").click()
    page.get_by_text("检查考官准不准", exact=True).click()
    audit = page.locator(".ins-report")
    for text in ["捕获 8/8", "正常通过 2/2", "误报 0", "合成留出"]:
        expect(audit).to_contain_text(text)
    (row,) = db.exam_library()
    assert db.exam_result(row["run_id"]).holdout_source == "synthetic_reference"
    audit.get_by_role("button", name="捕获 8").click()
    expect(audit).to_contain_text("捕获（8）")
    print("考官自检", audit.get_by_text(re.compile(r"捕获 8/8")).inner_text())
    close_drawer(page)
    nav(page, "home")
    page.locator("[data-task=pk]").click()
    qr = page.locator(".workflow .qr")
    qr.evaluate("el => el.decode()")
    expect(qr).to_be_in_viewport(ratio=1)
    code = zxingcpp.read_barcode(Image.open(io.BytesIO(qr.screenshot(path=OUT / "qr.png"))))
    assert code and code.text == url + "mobile", code
    phone.goto(code.text)
    expect(phone.locator("#rounds")).to_have_text("5/5 轮")
    expect(phone.locator("#status")).to_have_text("已连接")
    expect(phone.locator("#rtt")).to_have_text(re.compile(r"[0-9.]+ ms"))
    print("3 个主导航，14 节公式，屏幕二维码解码成功，5 轮校时", phone.locator("#rtt").inner_text())
    phone.screenshot(path=OUT / "mobile.png")
    report = mirror(page, phone, db)
    cloth(page, phone, url)
    run_paper(page)
    nav(page, "home")
    page.locator("[data-task=test]").click()
    page.get_by_text("硬件准不准", exact=True).click()
    page.get_by_text("下一步，检查环境").click()
    expect(page.locator("#physical-start")).to_be_disabled()
    select_mode(page, "#physical-mode", "离线快速体验")
    page.locator("#physical-start").click()
    expect(page.locator(".ins-report")).to_contain_text("逐笔回看")
    page.get_by_text("调整后重考").click()
    page.locator("#physical-start").click()
    page.get_by_text("和上一次对比").click()
    page.get_by_role("button", name="开始对比").click()
    expect(page.frame_locator(".full-frame").locator("main")).to_contain_text("改善")
    close_drawer(page)
    nav(page, "library")
    for entry in db.exam_library():
        if entry["exam_id"] == "quick_check":
            delete_entry(page, entry["run_id"])
    expect(page.locator("tr[data-row-key]")).to_have_count(6)
    for entry in db.exam_library():
        expect(page.locator(f'tr[data-row-key="{entry["run_id"]}"]')).to_be_visible()
    paths = [
        report,
        download(page, "diff", "改善", "physical_diff.html"),
        download(page, "mirror", "配对数", "mirror.html"),
        download(page, "joint", "综合联考总成绩单", "joint_scorecard.html"),
    ]
    for entry in db.exam_library():
        delete_entry(page, entry["run_id"])
    assert db.exam_library() == []
    assert db.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert not db.db.execute("PRAGMA foreign_key_check").fetchall()
    print("体能、人手、自检删除通过，数据库完整，外键无错误")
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


def delete_entry(page: Page, rid: str) -> None:
    row = page.locator(f'tr[data-row-key="{rid}"]')
    row.get_by_role("button", name=re.compile("^管理")).click()
    page.get_by_text("删除考卷", exact=True).click()
    page.get_by_text("确认删除", exact=True).click()
    expect(row).to_have_count(0)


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
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        path = Path(directory) / "arena.yaml"
        database = path.with_suffix(".sqlite3")
        path.write_text(
            yaml.safe_dump(
                {
                    "base_config": str(Path("config/arena.yaml").resolve()),
                    "arena": {
                        "host": "127.0.0.1",
                        "port": port,
                        "db_path": str(database),
                        "artifacts_dir": str(OUT),
                    },
                    "gateway": {"base_url": "http://127.0.0.1:1"},
                    "virtual_stage": {"http_base_url": "http://127.0.0.1:1"},
                    "cloth": {"interference": {"enabled": False}},
                }
            ),
            encoding="utf8",
        )
        server = subprocess.Popen(
            ["loom-arena", "serve", "--config", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 30
            while True:
                assert server.poll() is None and time.monotonic() < deadline
                try:
                    if httpx.get(url + "health", trust_env=False).is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.05)
            with SessionStore(database) as db:
                check(db, url)
        finally:
            if server.poll() is None:
                if os.name == "nt":
                    # The CLI shim sometimes exits before taskkill reaches the
                    # parent. Verify both the process and the listener below.
                    subprocess.run(
                        ["taskkill", "/T", "/F", "/PID", str(server.pid)],
                        check=False,
                        capture_output=True,
                        timeout=20,
                    )
                else:
                    server.terminate()
            server.wait(timeout=20)
            with socket.socket() as probe:
                probe.settimeout(2)
                assert probe.connect_ex(("127.0.0.1", port)) != 0, "测试服务仍在监听"
