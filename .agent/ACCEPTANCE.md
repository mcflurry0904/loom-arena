# 验收记录

2026-12-29 · Windows · Python 3.14.7 · Chrome 159.0.8154.113

## 首轮完整门禁

在项目虚拟环境按以下顺序执行。基线 92 项通过，本轮净增 106 项。保留原来的 FastAPI / Starlette 测试客户端弃用警告。

| 命令 | 退出码 | 结果 |
| --- | ---: | --- |
| `ruff check src tests` | 0 | 无错误 |
| `mypy src` | 0 | 62 个文件 |
| `pytest -v --cov=loom_arena --cov-report=term-missing` | 0 | 198 项通过，83.54 秒，4,926 / 5,010 条语句，98.32% |
| `loom-arena validate-config` | 0 | 默认 8790，10 卷 |
| `loom-arena validate-config --preset virtual` | 0 | 8790，10 卷 |
| `loom-arena validate-config --preset cloth_web` | 0 | 8790，10 卷 |
| `loom-arena eval-list` | 0 | 6 份体能卷与 4 份行为及审查卷 |
| `loom-arena self-audit` | 0 | 8/8 捕获，2/2 正常，误报 0，未决 0，真人 L1 留出 |
| `loom-arena demo-offline` | 0 | 合成参考。86.44 → 21.52，行为 JSON、HTML 与 Diff 已产生 |

体能包含报告共覆盖 1,479 / 1,484 条语句（99.66%）。未改覆盖统计范围。原始标签置换、L2 偏移隔离、故障原始触点重算、评分层失效反证、XML 与 CSP、增量迁移、回环权限和跨仓配置均有断言。

## 隔离复验

将手机协议测试的 HTML 输出改到 pytest 临时目录后复跑。中途一次 `test_reports_and_roles` 等待行为 Diff 超过 60 秒，当次 197 通过、1 超时。未改超时或判定，单独复测调用耗时 1.51 秒通过。随后按上述顺序完整复验，198 项通过，耗时 96.49 秒，覆盖统计与首轮一致。最后六条 CLI 在仓库内使用相同配置的独立空库运行，全部退出 0。空库明确提示距 L1 双向留出还缺 16 条，标记 `synthetic_reference`，自检捕获 8/8、正常 2/2、误报 0。再次核对原库计数、摘要与两项 PRAGMA 均未变化。

## 自检解读

物理 4 类 FAIL，行为 4 类分别在 L1、L1、L2、L3 触发 HIGH_RISK。健康回放 PASS。真人 25 条滑动按时间奇偶分组，13 对 12 和 12 对 13。最初单向 35.103 为 WARN，后采用对称两折，另一向 33.026 为 PASS，按原阈值 35 判均分 34.065 为 PASS。设计是在看到首次结果后确定的，须以新录制数据独立复验。最小折差 8 条才到 ML 门槛。本项仅验证 L1。详细数值见 [交付报告](../reports/unified_exam_hall_summary.md)。

## 存量库

对 `data/loom_arena.sqlite3` 使用只读连接。迁移前后逐表按 rowid 计算整行 SHA-256 摘要，核对原有键和摘要仍为新表的子集。未清库、改名或修改原卷。首轮运行后核对如下。

| 表 | 迁移前 | 首轮门禁后 |
| --- | ---: | ---: |
| runs | 34 | 37 |
| sessions | 248 | 272 |
| touch_strokes | 12,169 | 14,089 |
| ui_events | 22,957 | 26,580 |
| arena_default | 0 | 0 |
| arena_results | 5 | 7 |

增建 `exam_results` 和 `capture_traces`。新增卷来自离线演示，未设默认真人卷。原有记录全部一致，`PRAGMA integrity_check` 仅返回 `ok`，`PRAGMA foreign_key_check` 为空。

## 浏览器与本机启动

- `python scripts/check_console.py`、`python scripts/check_unified.py` 均退出 0。真实 FastAPI 配合临时端口及内存库。七个页面、14 节公式、二维码截图解码、校时、遥控、20 题 22 笔与 20 次动画、自然录制清单四项、行为卷、自检、机手配对、双轨 Diff、联考总单均通过。无页面脚本错误和外部请求。
- 初次脚本的字符串等待被 CSP 拦截，改为调用图片的 decode()，未放宽 CSP。手机视口用浏览器原生指针驱动，所有模拟操作与实际数据库隔离。
- 另在 8790 回环口启动临时考场，实调 `打开考场.cmd` 的已有服务路径，用无头 Chrome 打开 `serve --open` 交出的地址和四份离线 HTML。首次辅助检查在环境探测尚未完成时切页，出现 Windows 连接重置和退出等待超时。等待探测结束后重测通过，确认服务正常退出。未操作用户的默认浏览器。
- 测试触控按键、手机尺寸与 RTT 为本地浏览器数据。未实测实体机架、手机 LAN、原生触控桥、上游运行中的网关、3D 舞台或真实 Weaver 巡航。协议核对与本地模拟接口通过不代表实机验收。
