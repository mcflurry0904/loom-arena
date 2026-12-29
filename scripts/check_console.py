"""可选浏览器验收。只在内存建考卷，浏览器只允许访问本地测试端口。"""

import socket
import threading
import time
from contextlib import ExitStack
from pathlib import Path

import uvicorn
from playwright.sync_api import BrowserContext, Page, expect, sync_playwright

from loom_arena.config import load_config
from loom_arena.server import create_app
from loom_arena.storage import SessionStore

OUT = Path("output/playwright")


def fits(page: Page, selector: str = "html") -> None:
    """检查页面和抽屉内容，不把可横向滚动的公式误当作页面溢出。"""
    element = page.locator(selector)
    expect(element).to_be_visible()
    assert element.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), (page.url, selector)


def check_hardware_indicator(context: BrowserContext, url: str) -> None:
    """只模拟就绪状态，不接入或驱动实体网关。"""
    page = context.new_page()
    page.route(
        url + "api/v1/console/environment",
        lambda route: route.fulfill(
            json={"stage": [], "gateway": "nonvirtual", "hardware_ready": True}
        ),
    )
    page.goto(url)
    expect(page.locator("#environment .dot.connected")).to_be_visible()
    page.locator("#environment").click()
    expect(page.locator(".env")).to_contain_text("实体机柜空闲")
    page.close()


def check_partial_baseline(page: Page, rid: str) -> None:
    """只有一次点击的卷子须先确认缺项，切换自由选卷后可以回到检查步骤。"""
    page.get_by_text("任务引导", exact=True).click()
    page.locator("[data-task=test]").click()
    page.get_by_text("操作像不像人", exact=True).click()
    expect(page.locator(".sample-check")).to_contain_text("还差 20 条")
    proceed = page.get_by_role("button", name="下一步，检查环境")
    expect(proceed).to_be_disabled()
    page.get_by_role("checkbox", name="先测已有项目").check()
    proceed.click()
    expect(page.locator(".workflow")).to_contain_text("请在本机启动 3D 舞台")
    expect(page.locator("#behavior-start")).to_be_disabled()
    current = page.url
    assert rid in current
    page.get_by_text("自由选卷", exact=True).click()
    expect(page.locator("[data-exam]")).to_have_count(6)
    page.get_by_text("任务引导", exact=True).click()
    expect(page).to_have_url(current)
    expect(page.locator("#behavior-start")).to_be_disabled()
    page.get_by_text("自由选卷", exact=True).click()


def check_formulas(page: Page, url: str) -> None:
    """两个指标同时展开、关闭再打开，只请求一次教材，每项只展示本节。"""
    requests = []

    def count(request):
        if request.url == url + "api/v1/console/lessons":
            requests.append(request)

    page.on("request", count)
    report = page.locator(".ins-report")
    report.get_by_role("button", name="了解溯源等级").hover()
    expect(page.locator(".definition:visible")).to_contain_text("实战级")
    report.get_by_text("总分怎么算", exact=True).click()
    total = report.locator("details").filter(has_text="总分怎么算")
    total.get_by_text("看公式和例子").click()
    expect(total.locator(".ins-formula math")).to_be_visible()
    report.get_by_text("多机配合", exact=True).click()
    row = report.locator(".ins-row").filter(has_text="多机互斥")
    row.locator(".ins-metric").click()
    row.get_by_text("看公式和例子").click()
    expect(row.locator(".ins-formula math")).to_be_visible()
    expect(report.locator(".ins-formula math")).to_have_count(2)
    expect(report.locator("iframe")).to_have_count(0)
    row.get_by_text("收起原理").click()
    row.get_by_text("看公式和例子").click()
    expect(row.locator(".ins-formula math")).to_be_visible()
    page.remove_listener("request", count)
    assert len(requests) == 1, len(requests)
    page.set_viewport_size({"width": 390, "height": 844})
    fits(page, ".ins-report")
    page.set_viewport_size({"width": 1280, "height": 720})


def check_progress(context: BrowserContext, url: str, slot_count: int) -> None:
    """真实轮询，分阶段固定响应，检查计数和 DOM 稳定性。"""
    page = context.new_page()
    endpoint = url + "api/v1/console/jobs"
    job = {"id": "capture", "mode": "capture", "phase": "preparing", "duration": 60}
    page.route(endpoint, lambda route: route.fulfill(json=job))
    page.goto(url + "#progress?id=capture")
    phase = page.locator(".progress h2")
    bar = page.locator(".progress [role=progressbar]")
    expect(phase).to_have_text("正在准备")
    expect(bar).to_be_hidden()
    job.update(phase="running", elapsed=12.47, slots={"phone_01": 5})
    expect(bar).to_have_attribute("aria-valuenow", "20")
    expect(page.locator(".progress")).to_contain_text("剩余 48 秒")
    original = bar.element_handle()
    with page.expect_response(endpoint):
        pass
    job.update(elapsed=13.1, slots={"phone_01": 6})
    expect(bar).to_have_attribute("aria-valuenow", "21")
    expect(page.locator(".slot-grid strong")).to_have_text("6")
    assert original.evaluate("el=>el.isConnected")
    job.update(phase="grading")
    expect(phase).to_have_text("正在评分")
    expect(bar).to_be_hidden()
    expect(page.locator(".progress")).not_to_contain_text("剩余")
    job = {"id": "probe", "mode": "gateway", "phase": "running", "target": 20, "slots": {}}
    page.goto(url + "#progress?id=probe")
    expect(bar).to_have_attribute("aria-valuenow", "0")
    expect(page.locator(".progress")).to_contain_text("0 / " + str(20 * slot_count))
    page.close()


def check(url: str, slot_count: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, ExitStack() as stack:
        browser = pw.chromium.launch(channel="chrome")
        stack.callback(browser.close)
        context = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
        stack.callback(context.close)
        external, errors = [], []

        def intercept(route):
            if route.request.url.startswith(url):
                route.continue_()
            else:
                external.append(route.request.url)
                route.abort()

        def watch(p):
            p.on("pageerror", lambda error: errors.append(str(error)))
            p.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            p.on(
                "websocket",
                lambda ws: None if ws.url.startswith("ws" + url[4:]) else external.append(ws.url),
            )

        context.route("**/*", intercept)
        context.on("page", watch)
        expect.set_options(timeout=15000)
        context.set_default_timeout(20000)
        check_progress(context, url, slot_count)
        check_hardware_indicator(context, url)
        page = context.new_page()
        page.goto(url)

        def click(name):
            page.get_by_text(name, exact=True).first.click()

        def close():
            page.locator(".ant-drawer-close").click()
            expect(page.get_by_role("dialog")).to_have_count(0)

        expect(page.locator("[data-task]")).to_have_count(4)
        expect(page.locator("[data-exam]")).to_have_count(0)
        page.set_viewport_size({"width": 360, "height": 800})
        fits(page)
        page.get_by_role("button", name="考场说明书").click()
        guide = page.get_by_role("dialog")
        expect(guide).to_contain_text("只有电脑")
        expect(guide).to_contain_text("有实体机架")
        guide.get_by_label("搜索术语").fill("Weaver")
        expect(guide.get_by_role("heading", name="Weaver 旁路直采")).to_be_visible()
        expect(guide).to_contain_text("考场只读")
        expect(guide.get_by_role("heading", name="人手同卷")).to_have_count(0)
        fits(page, ".manual-content")
        close()
        page.set_viewport_size({"width": 1280, "height": 720})
        click("自由选卷")
        expect(page.locator("[data-exam]")).to_have_count(6)
        expect(page.locator("#environment .dot.connected")).to_have_count(0)
        click("录真人标准卷")
        page.locator("[aria-label=录制备注]").fill("浏览器验收")
        click("创建录制链接")
        expect(page.locator("#qr")).to_have_attribute("alt", "统一手机入口二维码")
        with page.expect_popup() as popup:
            page.locator('a[href^="/mobile?run_id="]').click()
        phone = popup.value
        phone.set_viewport_size({"width": 390, "height": 844})
        phone.wait_for_url(url + "mobile?run_id=*")
        expect(phone.locator("#rounds")).to_have_text("5/5 轮")
        expect(page.locator("#environment .dot.connected")).to_be_visible()
        fits(phone)
        phone.locator("#cloth").click()
        phone.wait_for_url(url + "cloth/?*")
        rid = phone.locator('[name="run_id"]').input_value()
        assert rid.startswith("run_")
        fits(phone)
        phone.get_by_text("探索卡片").click()
        expect(phone.locator("[data-recorder][data-session-id]")).to_have_attribute(
            "data-run-id", rid
        )
        expect(page.locator("#live")).to_contain_text("正在录制")
        phone.locator("#checklist summary").click()
        expect(phone.locator("#checklist ul")).to_be_visible()
        fits(phone)
        phone.locator("#checklist summary").click()
        phone.locator("#btn_like").click()
        expect(page.locator("#live")).to_contain_text("1 次动作")
        expect(phone.locator("[data-check=cards]")).to_contain_text("1 / 20")
        phone.get_by_text("结束并保存").click()
        expect(page.locator("#live")).to_contain_text("手机已保存")
        phone.close()
        click("保存并设为默认标准卷")
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(page.locator(".recent")).to_contain_text("默认")
        page.locator("#environment").click()
        expect(page.locator(".env")).to_contain_text("浏览器验收")
        expect(page.locator(".env")).to_contain_text("未连接")
        page.locator("#environment").click()
        check_partial_baseline(page, rid)
        click("仿人考")
        page.locator(".ant-select:has(#capture-mode) .ant-select-selector").click()
        click("离线模拟")
        page.locator("#actions").fill("16")
        page.locator("#run-name").fill("第一次模拟")
        page.locator("#behavior-start").click()
        expect(page.locator(".ins-report h2").first).to_contain_text("第一次模拟", timeout=90000)
        expect(page.locator(".ins-report")).to_contain_text("还差 20 条")
        check_formulas(page, url)
        click("复制诊断摘要")
        expect(page.get_by_text("已复制到剪贴板")).to_be_visible()
        assert "暴露风险分" in page.evaluate("navigator.clipboard.readText()")
        click("原始报告")
        frame = page.frame_locator("#paper")
        expect(frame.locator("h1")).to_have_text("第一次模拟")
        expect(frame.locator("svg")).to_have_count(5)
        frame.locator("summary").filter(has_text="LDLJ").click()
        expect(frame.locator("math").nth(1)).to_be_visible()
        with page.expect_download() as download:
            click("下载离线报告")
        assert download.value.suggested_filename == "arena_report.html"
        assert "暴露风险分" in download.value.path().read_text(encoding="utf8")
        close()
        page.locator("#demo").click()
        diff = page.frame_locator(".full-frame")
        expect(diff.locator("h1")).to_contain_text("分段轮换", timeout=90000)
        expect(diff.locator("body")).to_contain_text("风险下降")
        close()
        click("考卷档案")
        rows = page.locator("tbody tr:has(.doc-title)")
        expect(rows).to_have_count(5)
        choices = page.locator('tbody input[type="checkbox"]')
        expect(choices).to_have_count(3)
        choices.nth(0).check()
        choices.nth(1).check()
        click("前后对比")
        click("开始对比")
        expect(diff.locator("h1")).to_contain_text("→", timeout=90000)
        close()
        click("公式实验室")
        frame = page.frame_locator("#lessons-paper")
        expect(frame.locator("math")).to_have_count(14)
        expect(frame.locator("svg")).to_have_count(5)
        expect(page.locator(".ins-chapter")).to_have_count(14)
        page.locator(".ins-chapter").last.click()
        expect(frame.locator("section").last).to_be_visible()
        slider = page.locator(".ins-lab [role=slider]")
        value = slider.get_attribute("aria-valuenow")
        slider.press("ArrowRight")
        expect(slider).not_to_have_attribute("aria-valuenow", value)
        page.locator("#environment").click()
        page.locator(".env").get_by_text("继续补录", exact=True).click()
        expect(page.locator("#live")).to_contain_text("1 次动作")
        assert rid in page.url
        close()
        expect(page).to_have_url(url + "#lessons")
        expect(frame.locator("section").last).to_be_visible()
        click("考试工作台")
        expect(page.locator(".recent-row")).to_have_count(4)
        page.screenshot(path=OUT / "arena-desktop.png", full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path=OUT / "arena-mobile.png", full_page=True)
        fits(page)
        click("考卷档案")
        page.get_by_role("button", name="管理 第一次模拟").click()
        click("修改备注名")
        page.locator('input[aria-label="备注名"]').fill("改名测试")
        page.get_by_role("dialog").get_by_role("button", name="保 存").click()
        page.get_by_role("button", name="管理 改名测试").click()
        click("删除考卷")
        click("确认删除")
        expect(rows).to_have_count(4)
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
        "通过任务引导、术语速查、环境灯、补录返回、录制与进度、模拟考试、摘要、下载、对比、"
        "公式按需加载、改名、删除、窄屏和离线资源检查。"
    )
