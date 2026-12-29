# 进度

## M0 · 完成

从干净的 main（领先 origin/main 一个提交）建立 feat/unified-exam-hall。已按 AGENT.md 阅读文档和配置，分工只读核对同级源码与测试，详见 DECISIONS。使用仓库 .venv，ruff check src tests 通过，mypy src 31 文件通过，pytest -v 实际 92 通过（209.51 秒，1 条依赖警告）。data/loom_arena.sqlite3 初始 34 卷，6 张表，integrity_check=ok，foreign_key_check 为空。

## M1 · 完成

加入自包含四层模型、DLT、时钟、按槽归因、虚拟舞台与真实网关适配、手动镜像、合成与保存触控回放、物理指标和机手对照。背隙 0.5 mm，余震均差 1.5 mm，槽间 RMS 极差 1 mm，串扰为零。ruff check src tests、mypy src 45 文件通过，52 个物理测试通过，physical 覆盖 99.73%。四种物理注入均有检测断言，未驱动实体机柜。

## M2 · 完成

10 份 YAML、条件查询、单独的 exam_results 追加表、同卷自动匹配、溯源和三类行为专项审查、自检 JSON/HTML 已落地。原 6 表逐行摘要全部一致（34 卷、248 会话、12169 笔、22957 事件、5 份快照），两项 PRAGMA 正常。真实库 25 条有效滑动合并后按时间奇偶两折对调，L1 分数 35.103（WARN）和 33.026（PASS），均值 34.065。因归一化依赖训练组，保留两折明细、按均值与固定门槛判定，不声称通过 ML。无真人数据时明确标识合成留出。合成留出自检 8/8、0 误报。Ruff、mypy 52 文件、37 项测试通过。

## M3 · 完成

统一 /mobile 二维码、/puppet/ 引导和 /cloth/ 轻量清单上线。五轮校时、断连中止、触控批次、回执、独立清单、同一考试互斥、本机管理与 LAN 采集分离。局域网只读场景参数从 ingest/scene 获取，完整配置、卷管理与干扰注入锁定本机；旧 API 测试显式用回环客户端。Ruff、mypy 53 文件、31 项测试通过。初步 Chrome 视口与槽位切换通过，完整真实流程留给 M6。

## M4 · 完成

新增体能 JSON/HTML、六幅 SVG、体能 Diff 和三轨独立联考总单。行为报告和前后对比包含来源、样本缺口、补录地址及专项读数。课堂 14 节，保留行为报告原 9 个公式。Ruff、mypy 59 文件及 21 项报告/对照/公平性测试通过，覆盖 XML 解析、CSP、转义、历史快照与标签不变性。

## M5 · 完成

七个控制台入口、扫码遥控、行为专项、体能实时流、自检、归档筛选、双轨 Diff、同卷和联考总单已接入。增加 eval-list、eval-run、eval-diff、self-audit、evaluate 别名。可选 Weaver 端口通过只读 traces 查询将每笔舞台触控与同槽意图、回执时间窗和终点核对。独立 capture_traces 表不随原始 JSONL 导入，不能凭卷名抬升等级。首次回归发现空库多出 valid_swipes 字段，现仅有默认卷时返回，保留原空库契约。Ruff、mypy 62 文件、57 项 API/CLI/回环门禁全部通过。
