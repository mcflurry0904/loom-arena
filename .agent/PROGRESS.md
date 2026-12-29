# 进度

## M0 · 完成

从干净的 main（领先 origin/main 一个提交）建立 feat/unified-exam-hall。已按 AGENT.md 阅读文档和配置，分工只读核对同级源码与测试，详见 DECISIONS。使用仓库 .venv，ruff check src tests 通过，mypy src 31 文件通过，pytest -v 实际 92 通过（209.51 秒，1 条依赖警告）。data/loom_arena.sqlite3 初始 34 卷，6 张表，integrity_check=ok，foreign_key_check 为空。

## M1 · 完成

加入自包含四层模型、DLT、时钟、按槽归因、虚拟舞台与真实网关适配、手动镜像、合成与保存触控回放、物理指标和机手对照。背隙 0.5 mm，余震均差 1.5 mm，槽间 RMS 极差 1 mm，串扰为零。ruff check src tests、mypy src 45 文件通过，52 个物理测试通过，physical 覆盖 99.73%。四种物理注入均有检测断言，未驱动实体机柜。
