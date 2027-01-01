"""可选浏览器验收。只在内存建考卷，浏览器只允许访问本地测试端口。"""

import re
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
    """仅有一次点击，明示不含综合模型，允许检查已有项目。主考场不提供演示卷。"""
    flow = page.locator(".workflow")
    expect(flow).to_have_attribute("data-step", "1")
    expect(flow).to_contain_text("还差 20 条")
    flow.get_by_role("button", name="先测已有项目").click()
    expect(flow).to_have_attribute("data-step", "2")
    expect(flow).to_contain_text("本次不含综合模型")
    expect(flow).to_contain_text("请在本机启动 3D 舞台")
    expect(flow.locator("#behavior-start")).to_be_disabled()
    assert rid in page.url
    expect(flow.locator("#capture-mode")).to_be_hidden()
    flow.get_by_text("高级设置 / 切换方式").click()
    flow.get_by_text("旁路记录正在运行的 Weaver（只读）", exact=True).click()
    page.get_by_text("虚拟机柜主动探针（仅限空闲虚拟驱动）", exact=True).click()
    expect(flow).to_contain_text("需要空闲的虚拟网关")
    expect(flow.locator("#behavior-start")).to_be_disabled()
    expect(flow).not_to_contain_text("离线模拟")
    flow.get_by_text("上一步，换答卷").click()
    expect(flow).to_have_attribute("data-step", "1")
    expect(flow.locator("#live")).to_contain_text("浏览器验收")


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
    original = page.url
    row.get_by_text("去公式实验室动手试").click()
    expect(page.locator(".ins-lecture h2")).to_have_text("跨机互斥")
    expect(page.locator(".ins-lab [role=slider]")).to_be_visible()
    page.get_by_text("返回报告", exact=True).click()
    expect(page).to_have_url(original)
    expect(report.locator("h2").first).to_contain_text("第一次模拟")


def check_motion(page: Page) -> None:
    """即使两次轮询得到相同读数，指示器和计时器仍在运行。"""
    progress = page.locator(".progress")
    spinner = progress.get_by_label("任务进行中")
    expect(spinner).to_be_visible()
    assert spinner.evaluate(
        "el => el.getAnimations({subtree: true}).some(a => a.playState === 'running')"
    )
    timer = progress.locator("time")
    expect(timer).to_have_text(re.compile(r"已用 \d+\.\d 秒"))
    expect(timer).not_to_have_text(timer.inner_text())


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
    check_motion(page)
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
    job.update(
        phase="grading", detail="正在验证综合模型", slots={f"phone_{n}": 80 for n in range(8)}
    )
    expect(phase).to_have_text("考官阅卷中")
    expect(bar).to_be_hidden()
    expect(page.locator(".progress .slot-grid")).to_have_count(0)
    expect(page.locator(".progress")).to_contain_text("正在验证综合模型")
    expect(page.locator(".progress")).not_to_contain_text("剩余")
    check_motion(page)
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
            page.get_by_role("dialog").get_by_role("button", name="关闭", exact=True).click()
            expect(page.get_by_role("dialog")).to_have_count(0)

        def developer(item):
            page.get_by_role("button", name="开发与自检").click()
            page.get_by_role("menuitem", name=item).click()

        expect(page.locator("nav a")).to_have_text(
            ["仿人评测", "硬件校准", "考卷档案", "公式实验室"]
        )
        flow = page.locator(".workflow")
        expect(flow).to_have_attribute("data-step", "1")
        expect(flow).not_to_contain_text(re.compile("自检|模拟|人手同卷"))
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
        expect(page.locator("#environment .dot.connected")).to_have_count(0)
        page.locator("[aria-label=录制备注]").fill("浏览器验收")
        click("手机扫码作答")
        expect(flow.locator("img.qr")).to_have_attribute("alt", "统一手机入口二维码")
        expect(page.get_by_role("dialog")).to_have_count(0)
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
        click("设为默认标准卷")
        expect(page.locator("#live")).to_contain_text("默认标准卷")
        click("收起扫码区")
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(flow.locator("img.qr")).to_have_count(0)
        page.locator("#environment").click()
        expect(page.locator(".env")).to_contain_text("浏览器验收")
        expect(page.locator(".env")).to_contain_text("未连接")
        page.locator("#environment").click()
        check_partial_baseline(page, rid)
        developer("自选模拟卷")
        page.locator("#actions").fill("16")
        page.locator("#run-name").fill("第一次模拟")
        page.locator("#behavior-start").click()
        expect(page.locator(".ins-report h2").first).to_contain_text("第一次模拟", timeout=90000)
        expect(page.locator(".ins-report")).to_contain_text("还差 20 条")
        expect(page.locator(".ins-report .ins-source")).to_have_count(1)
        expect(page.locator(".ins-report [role=alert]")).to_have_count(0)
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
        offline = download.value.path().read_text(encoding="utf8")
        assert "暴露风险分" in offline and "评测溯源" in offline
        close()
        expect(flow).to_have_attribute("data-step", "1")
        developer("离线模拟试跑")
        status = page.locator(".progress")
        expect(status).to_contain_text("正在分析顺序轮换", timeout=90000)
        check_motion(page)
        expect(status.locator(".slot-grid")).to_have_count(0)
        expect(status).to_contain_text("正在分析分段轮换", timeout=90000)
        check_motion(page)
        diff = page.frame_locator(".full-frame")
        expect(diff.locator("h1")).to_contain_text("分段轮换", timeout=90000)
        expect(diff.locator("body")).to_contain_text("风险下降")
        expect(diff.locator("main > .origin")).to_have_count(0)
        expect(diff.locator(".sources summary")).to_contain_text("合成标准卷")
        expect(diff.locator(".sources .origin")).to_have_count(2)
        expect(diff.locator(".sources .origin").first).to_be_hidden()
        diff.locator(".sources summary").click()
        expect(diff.locator(".sources .origin").first).to_be_visible()
        with page.expect_download() as download:
            click("下载离线报告")
        offline = download.value.path().read_text(encoding="utf8")
        assert offline.count('class="origin ') == 2 and "synthetic_reference" in offline
        close()
        expect(flow).to_have_attribute("data-step", "1")
        page.locator('nav a[data-page="library"]').click()
        rows = page.locator("tbody tr:has(.doc-title)")
        expect(rows).to_have_count(1)
        expect(rows).to_contain_text("浏览器验收")
        page.locator("main").get_by_text("开发记录", exact=True).click()
        expect(rows).to_have_count(4)
        page.get_by_role("checkbox", name=re.compile("选择 .*顺序轮换")).check()
        expect(page.get_by_role("checkbox", name="选择 合成示例")).to_be_disabled()
        page.get_by_role("checkbox", name=re.compile("选择 .*分段轮换")).check()
        click("前后对比")
        click("开始对比")
        expect(diff.locator("h1")).to_contain_text("→", timeout=90000)
        close()
        expect(rows).to_have_count(4)
        page.locator('nav a[data-page="lessons"]').click()
        frame = page.frame_locator("#lessons-paper")
        expect(frame.locator("math")).to_have_count(14)
        expect(frame.locator("svg")).to_have_count(5)
        expect(page.locator(".ins-chapter")).to_have_count(14)
        for index in range(14):
            page.locator(".ins-chapter").nth(index).click()
            expect(frame.locator("section").nth(index).locator("math")).to_be_visible()
            slider = page.locator(".ins-lab [role=slider]")
            value = slider.get_attribute("aria-valuenow")
            slider.press(
                "ArrowLeft" if value == slider.get_attribute("aria-valuemax") else "ArrowRight"
            )
            expect(slider).not_to_have_attribute("aria-valuenow", value)
        page.locator('nav a[data-page="home"]').click()
        click("手机扫码补录")
        expect(flow.locator("img.qr")).to_be_visible()
        expect(page.locator("#live")).to_contain_text("1 次动作")
        assert rid in page.url
        click("收起扫码区")
        expect(flow).to_have_attribute("data-step", "1")
        page.screenshot(path=OUT / "arena-desktop.png", full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path=OUT / "arena-mobile.png", full_page=True)
        fits(page)
        page.locator('nav a[data-page="library"]').click()
        page.locator("main").get_by_text("开发记录", exact=True).click()
        page.get_by_label("搜索档案").fill("第一次模拟")
        expect(rows).to_have_count(1)
        page.get_by_label("搜索档案").fill("")
        page.get_by_role("button", name="管理 第一次模拟").click()
        click("修改备注名")
        page.locator('input[aria-label="备注名"]').fill("改名测试")
        page.get_by_role("dialog").get_by_role("button", name="保 存").click()
        page.get_by_role("button", name="管理 改名测试").click()
        click("删除考卷")
        click("确认删除")
        expect(rows).to_have_count(3)
        click("真实记录")
        expect(rows).to_have_count(1)
        expect(rows).to_contain_text("浏览器验收")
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
        "通过四区导航、术语、环境灯、补录、计时与动画、分阶段阅卷、溯源展示、摘要、下载、"
        "对比、14 节实验及公式往返、改名、删除、窄屏和离线资源检查。"
    )
