"""可选浏览器验收。只在内存建考卷，浏览器只允许访问本地测试端口。"""

import socket
import threading
import time
from contextlib import ExitStack
from pathlib import Path

import uvicorn
from playwright.sync_api import BrowserContext, expect, sync_playwright

from loom_arena.config import load_config
from loom_arena.server import create_app
from loom_arena.storage import SessionStore

OUT = Path("output/playwright")


def check_progress(context: BrowserContext, url: str, slot_count: int) -> None:
    """让浏览器按正常节奏轮询，固定每一阶段的数据，检查有没有从头重画。"""
    page = context.new_page()
    endpoint = url + "api/v1/console/jobs"
    job = {"id": "capture", "mode": "capture", "phase": "preparing", "duration": 60}
    page.route(endpoint, lambda route: route.fulfill(json=job))
    page.goto(url + "#progress?id=capture")
    bar = page.locator("#progress progress")
    expect(page.locator("#phase")).to_have_text("准备数据和连接")
    expect(bar).to_be_hidden()
    expect(page.locator("progress:indeterminate")).to_have_count(0)

    job.update(phase="running", elapsed=12.47, slots={"phone_01": 5})
    expect(bar).to_be_visible()
    expect(bar).to_have_js_property("value", 12.47)
    expect(bar).to_have_js_property("max", 60)
    expect(page.locator("#timing")).to_have_text("剩余 48 秒")
    original = bar.element_handle()
    with page.expect_response(endpoint):
        pass  # 相同数据再返回一次，随后只让时间和动作数前进。
    job.update(elapsed=13.1, slots={"phone_01": 6})
    expect(bar).to_have_js_property("value", 13.1)
    assert original.evaluate("el => el === document.querySelector('#progress progress')")
    job.update(phase="grading")
    expect(page.locator("#phase")).to_have_text("正在评分")
    expect(bar).to_be_hidden()
    expect(page.locator("progress:indeterminate")).to_have_count(0)
    expect(page.locator("#timing")).to_be_empty()

    # 第一个槽位先报到时，就应按所有配置的槽位算总量。
    job = {
        "id": "probe",
        "mode": "gateway",
        "phase": "running",
        "target": 20,
        "elapsed": 1,
        "slots": {},
    }
    page.goto(url + "#progress?id=probe")
    expect(bar).to_be_visible()
    expect(bar).to_have_js_property("max", 20 * slot_count)
    expect(bar).to_have_js_property("value", 0)
    job.update(slots={"phone_01": 4})
    expect(bar).to_have_js_property("value", 4)
    expect(bar).to_have_js_property("max", 20 * slot_count)
    page.close()


def check(url: str, slot_count: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, ExitStack() as stack:
        browser = pw.chromium.launch(channel="chrome")
        stack.callback(browser.close)
        context = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
        stack.callback(context.close)
        external = []
        errors = []

        def intercept(route):
            if route.request.url.startswith(url):
                route.continue_()
            else:
                external.append(route.request.url)
                route.abort()

        context.route("**/*", intercept)
        context.on("page", lambda p: p.on("pageerror", lambda error: errors.append(str(error))))
        context.set_default_timeout(30000)
        check_progress(context, url, slot_count)
        page = context.new_page()
        page.goto(url)

        def click(name):
            page.get_by_text(name, exact=True).first.click()

        click("录真人标准卷")
        page.locator("dialog input").fill("录制流程测试")
        click("创建录制链接")
        with page.expect_popup() as popup:
            click("本机打开录制页")
        phone = popup.value
        phone.set_viewport_size({"width": 390, "height": 844})
        # 先在统一入口校时，进入标准卷后复用电脑生成的编号。
        phone.wait_for_url(url + "mobile?run_id=*")
        expect(phone.locator("#rounds")).to_have_text("5/5 轮")
        phone.locator("#cloth").click()
        phone.wait_for_url(url + "cloth/?*")
        rid = phone.locator('[name="run_id"]').input_value()
        assert rid.startswith("run_")
        phone.get_by_text("探索卡片").click()
        expect(phone.locator("[data-recorder][data-session-id]")).to_have_attribute(
            "data-run-id", rid, timeout=15000
        )
        expect(page.locator("#live")).to_contain_text("已连接", timeout=15000)
        phone.locator("#checklist summary").click()
        expect(phone.locator("#checklist ul")).to_be_visible()
        phone.locator("#checklist summary").click()
        phone.locator("#btn_like").click()
        expect(page.locator("#live .big")).to_have_text("1")
        expect(phone.locator("[data-check=cards]")).to_contain_text("1 / 20")
        phone.get_by_text("结束并保存").click()
        expect(page.locator("#live")).to_contain_text("手机已保存")
        phone.close()
        page.locator("#save input").fill("浏览器验收")
        click("保存并设为默认标准卷")
        expect(page.locator(".strip")).to_contain_text("浏览器验收")
        click("给机器考试")
        click("离线模拟")
        page.locator('[name="actions"]').fill("16")
        page.locator('#exam [name="name"]').fill("第一次模拟")
        click("开始考试")
        frame = page.frame_locator("#paper")
        expect(frame.locator("h1")).to_have_text("第一次模拟", timeout=60000)
        expect(frame.locator("svg")).to_have_count(5)
        frame.locator("summary").filter(has_text="LDLJ").click()
        expect(frame.locator("math").nth(1)).to_be_visible()
        click("复制诊断摘要")
        expect(page.locator("#toast")).to_contain_text("已复制")
        with page.expect_download() as download:
            click("下载离线报告")
        assert download.value.suggested_filename == "arena_report.html"
        assert "暴露风险分" in download.value.path().read_text(encoding="utf8")
        click("考场总览")
        click("试跑离线示例")
        expect(frame.locator("h1")).to_contain_text("分段轮换", timeout=90000)
        expect(frame.locator("body")).to_contain_text("风险下降")
        page.locator("nav").get_by_text("前后对比").click()
        expect(page.locator("[name=previous] option")).to_have_count(3)
        click("开始对比")
        expect(frame.locator("h1")).to_contain_text("→", timeout=60000)
        click("考官公式课")
        expect(frame.locator("math")).to_have_count(14)
        expect(frame.locator("svg")).to_have_count(5)
        frame.locator("nav a").last.click()
        expect(frame.locator("section").last).to_be_in_viewport()
        click("考场总览")
        expect(page.locator("tbody tr")).to_have_count(5)
        expect(page.locator("#stage")).to_contain_text("未连接", timeout=10000)
        page.screenshot(path=OUT / "arena-desktop.png", full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path=OUT / "arena-mobile.png", full_page=True)
        assert page.locator("body").evaluate("el => el.scrollWidth <= innerWidth")
        click("考卷库")
        page.get_by_role("button", name="管理 第一次模拟").click()
        click("修改备注名")
        page.locator("dialog input").fill("改名测试")
        click("保存")
        page.get_by_role("button", name="管理 改名测试").click()
        click("删除考卷")
        click("确认删除")
        expect(page.locator("tbody tr")).to_have_count(4)
        assert not errors and not external, (errors, external)


if __name__ == "__main__":
    cfg = load_config()
    cfg.arena.host = "127.0.0.1"
    cfg.gateway.base_url = cfg.virtual_stage.http_base_url = "http://127.0.0.1:1"
    cfg.cloth.interference.enabled = False
    with SessionStore(":memory:") as db, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        cfg.arena.port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(cfg, db), log_level="error"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                assert worker.is_alive() and time.monotonic() < deadline
                time.sleep(0.05)
            check(f"http://127.0.0.1:{cfg.arena.port}/", len(cfg.probe.slots))
        finally:
            server.should_exit = True
            worker.join(timeout=30)
            assert not worker.is_alive(), "测试服务未正常退出"
    print(
        "通过：考试进度、录制、计数、设默认、模拟考试、摘要、下载、对比、公式、改名、删除、窄屏和离线资源。"
    )
