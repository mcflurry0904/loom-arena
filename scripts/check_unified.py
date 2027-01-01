"""在独立临时库启动 loom-arena serve，验收发布页面的评测、校准、档案、公式和开发实验。"""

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
from browser_stage import Stage, stage
from PIL import Image
from playwright.sync_api import Page, expect, sync_playwright

from loom_arena.storage import SessionStore

OUT = Path("output/playwright/unified").resolve()


def nav(page: Page, name: str) -> None:
    page.locator(f'nav a[data-page="{name}"]').click()


def close_drawer(page: Page) -> None:
    page.get_by_role("dialog").locator(".ant-drawer-close").click()
    expect(page.get_by_role("dialog")).to_have_count(0)


def developer(page: Page, item: str) -> None:
    page.get_by_role("button", name="开发与自检").click()
    page.get_by_role("menuitem", name=item).click()


def motion(page: Page) -> None:
    status = page.locator(".progress")
    spin = status.get_by_label("任务进行中")
    expect(spin).to_be_visible()
    assert spin.evaluate(
        "el => el.getAnimations({subtree: true}).some(a => a.playState === 'running')"
    )
    timer = status.locator("time")
    expect(timer).to_have_text(re.compile(r"已用 \d+\.\d 秒"))
    expect(timer).not_to_have_text(timer.inner_text())
    expect(status.locator("p")).not_to_be_empty()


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
    developer(page, "自选模拟卷")
    page.get_by_text("硬件回放", exact=True).click()
    page.get_by_role("dialog").get_by_text("装机 30 秒速检", exact=True).first.click()
    page.get_by_text("人手同卷镜像挑战", exact=True).click()
    page.get_by_text("开始硬件回放").click()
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
    expect(page.get_by_role("dialog")).to_contain_text("靶纸已就绪")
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
    expect(page.get_by_role("dialog")).to_contain_text("轮到机器了")
    expect(page.get_by_role("dialog")).to_contain_text("离线快速体验")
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
    page.get_by_label("录制备注").fill("自然样本")
    page.get_by_text("手机扫码作答").click()
    expect(page.locator(".workflow .qr")).to_be_visible()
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
    expect(page.locator("#live")).to_contain_text("已满足综合模型的真人样本要求")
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
    page.get_by_role("button", name="设为默认标准卷").click()
    expect(page.locator("#live")).to_contain_text("默认标准卷")
    expect(page.locator("#live")).to_contain_text("已就绪")


def assess(page: Page, mock: Stage) -> None:
    flow = page.locator(".workflow")
    expect(flow).to_have_attribute("data-step", "1")
    page.get_by_text("下一步，机器作答").click()
    expect(flow).to_have_attribute("data-step", "2")
    expect(flow).to_contain_text("自然样本")
    expect(page.locator("#behavior-start")).to_be_disabled()
    expect(flow).to_contain_text("请在本机启动 3D 舞台")
    page.set_viewport_size({"width": 360, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=OUT / "check-stage.png", full_page=True)
    page.set_viewport_size({"width": 1440, "height": 920})
    mock.online.set()
    page.get_by_text("重新检查").click()
    for attempt in (1, 2):
        expect(flow).to_have_attribute("data-step", "2")
        expect(page.locator("#behavior-start")).to_be_enabled()
        page.screenshot(path=OUT / "machine.png")
        page.locator("#behavior-start").click()
        expect(flow.locator(".progress")).to_contain_text("正在旁路记录")
        motion(page)
        expect(page.get_by_role("dialog")).to_have_count(0)
        if attempt == 1:
            page.reload()
            expect(flow).to_have_attribute("data-step", "2")
        expect(flow.locator(".progress")).to_contain_text("40 次动作")
        page.get_by_text("提前结束并评分").click()
        expect(flow).to_have_attribute("data-step", "3")
        expect(flow.locator(".slot-grid")).to_have_count(0)
        result = flow.locator(".ins-checkup")
        expect(result).to_contain_text("对比你的习惯", timeout=90000)
        expect(result).to_contain_text("客观风控检查")
        expect(result).to_contain_text("自然样本")
        page.screenshot(path=OUT / "checkup.png", full_page=True)
        page.get_by_text("查看完整报告").click()
        expect(page.locator(".ins-report")).to_contain_text("四项诊断")
        close_drawer(page)
        expect(flow).to_have_attribute("data-step", "3")
        expect(result).to_be_visible()
        if attempt == 1:
            page.get_by_text("用同一份标准卷再考").click()
    page.get_by_text("与上一次机器答卷对比").click()
    expect(page.locator(".progress")).to_contain_text("正在分析")
    motion(page)
    expect(page.frame_locator(".full-frame").locator("h1")).to_contain_text("→", timeout=90000)
    close_drawer(page)
    expect(flow).to_have_attribute("data-step", "3")
    page.reload()
    expect(flow.locator(".ins-checkup")).to_be_visible()
    mock.online.clear()
    print("已在隔离舞台完成两次旁路、提前交卷、双视角体检单、前后对比和刷新恢复")


def download(page: Page, mode: str, marker: str, filename: str) -> Path:
    if mode == "joint":
        developer(page, "综合联考总单")
    else:
        machines = page.get_by_role("row").filter(
            has=page.get_by_role("cell", name="硬件校准单", exact=True)
        )
        expect(machines).to_have_count(2)
        machines.first.get_by_role("checkbox").check()
        if mode == "mirror":
            human = page.get_by_role("row").filter(
                has=page.get_by_role("cell", name="人手同卷实验", exact=True)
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
        expect(frame.locator("main")).to_contain_text("Weaver 旁路")
        expect(frame.locator("main")).not_to_contain_text("待考")
    with page.expect_download() as event:
        page.get_by_role("link", name="下载离线报告").click()
    dest = OUT / filename
    event.value.save_as(dest)
    close_drawer(page)
    if mode != "joint":
        page.get_by_role("button", name=re.compile(r"清\s*空")).click()
    return dest


def exercise(page: Page, phone: Page, db: SessionStore, url: str, mock: Stage) -> None:
    page.bring_to_front()
    page.goto(url)
    expect(page.locator("nav a")).to_have_text(["仿人评测", "硬件校准", "考卷档案", "公式实验室"])
    expect(page.locator(".workflow")).to_have_attribute("data-step", "1")
    expect(page.locator(".workflow")).not_to_contain_text(re.compile("人手|自检|模拟|硬件"))
    for width in (320, 390, 768, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 920})
        direction = "vertical" if width < 576 else "horizontal"
        expect(page.locator(f".progress-header .ant-steps-{direction}")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        for title in ["我的答卷", "机器作答", "考官阅卷与体检单"]:
            step = page.locator(".progress-header").get_by_text(title, exact=True)
            expect(step).to_be_visible()
            assert step.evaluate(
                "el => { const r = document.createRange(); r.selectNodeContents(el);"
                "return r.getBoundingClientRect().right <= el.parentElement.getBoundingClientRect().right+1 }"
            ), (width, title)
        if width == 390:
            page.screenshot(path=OUT / "home-narrow.png", full_page=True, animations="disabled")
    page.screenshot(path=OUT / "home.png", full_page=True, animations="disabled")
    nav(page, "lessons")
    expect(page.frame_locator("#lessons-paper").locator("math")).to_have_count(14)
    nav(page, "home")
    # 在模拟手势入库前执行，避免将自动化脚本的指针数据误当成真人留出样本。
    developer(page, "考官自检")
    motion(page)
    page.screenshot(path=OUT / "audit-progress.png", animations="disabled")
    audit = page.locator(".ins-report")
    for text in ["捕获 8/8", "正常通过 2/2", "误报 0", "合成留出"]:
        expect(audit).to_contain_text(text)
    expect(audit.locator(".ins-source")).to_have_count(1)
    expect(audit.locator("[role=alert]")).to_have_count(0)
    (row,) = db.exam_library()
    assert db.exam_result(row["run_id"]).holdout_source == "synthetic_reference"
    audit.get_by_role("button", name="捕获 8").click()
    expect(audit).to_contain_text("捕获（8）")
    print("考官自检", audit.get_by_text(re.compile(r"捕获 8/8")).inner_text())
    close_drawer(page)
    nav(page, "home")
    developer(page, "人手同卷实验")
    qr = page.get_by_role("dialog").locator(".qr")
    qr.evaluate("el => el.decode()")
    expect(qr).to_be_in_viewport(ratio=1)
    code = zxingcpp.read_barcode(Image.open(io.BytesIO(qr.screenshot(path=OUT / "qr.png"))))
    assert code and code.text == url + "mobile", code
    phone.goto(code.text)
    expect(phone.locator("#rounds")).to_have_text("5/5 轮")
    expect(phone.locator("#status")).to_have_text("已连接")
    expect(phone.locator("#rtt")).to_have_text(re.compile(r"[0-9.]+ ms"))
    print("4 个主导航，14 节公式，屏幕二维码解码成功，5 轮校时", phone.locator("#rtt").inner_text())
    phone.screenshot(path=OUT / "mobile.png")
    report = mirror(page, phone, db)
    cloth(page, phone, url)
    page.bring_to_front()
    assess(page, mock)
    nav(page, "hardware")
    flow = page.locator(".workflow")
    expect(flow).not_to_contain_text(re.compile("人手|同题|挑战|模拟|离线"))
    expect(flow.get_by_role("heading", name="标准校准")).to_be_visible()
    page.get_by_text("装机 30 秒速检").click()
    expect(flow).to_contain_text("9 题")
    expect(page.locator("#physical-start")).to_be_disabled()
    page.screenshot(path=OUT / "hardware.png")
    nav(page, "home")
    expect(page.locator(".ins-checkup")).to_be_visible()
    run_paper(page)
    nav(page, "library")
    rows = page.locator("tr[data-row-key]")
    expect(rows).to_have_count(3)
    page.get_by_text("机器答卷（仿人）", exact=True).first.click()
    expect(rows).to_have_count(2)
    page.get_by_text("开发记录", exact=True).first.click()
    expect(rows).to_have_count(4)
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
    developer(page, "离线模拟试跑")
    expect(page.locator(".progress")).to_contain_text("正在分析顺序轮换", timeout=90000)
    motion(page)
    expect(page.locator(".progress .slot-grid")).to_have_count(0)
    page.screenshot(path=OUT / "demo-grading.png", animations="disabled")
    close_drawer(page)
    resume = page.locator(".resume")
    expect(resume.locator("time")).to_be_visible()
    resume.click()
    expect(page.locator(".progress")).to_contain_text("正在分析分段轮换", timeout=90000)
    motion(page)
    diff = page.frame_locator(".full-frame")
    expect(diff.locator("main > .sources")).to_have_count(1, timeout=90000)
    expect(diff.locator("main > .origin")).to_have_count(0)
    page.screenshot(path=OUT / "demo-report.png")
    close_drawer(page)
    nav(page, "library")
    expect(rows).to_have_count(3)
    print("离线示例两轮分析和最小化恢复通过，合成记录隔离，来源折叠为一条")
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


def check(db: SessionStore, url: str, mock: Stage) -> None:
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
            exercise(page, phone, db, url, mock)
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
    with stage() as mock, tempfile.TemporaryDirectory(dir=OUT) as directory:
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
                    **mock.config,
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
                check(db, url, mock)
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
