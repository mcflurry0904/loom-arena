# 一次动作怎样变成体检单

```text
手机 /cloth/  →  arena-bridge.js  →  server.py  →  触控组装  ┐
舞台触控流    →  virtual_bridge.py  →  场景映射              ├→ SQLite
离线模拟      →  local_sim.py 或合成参考卷                    ┘
电脑 / 或 CLI  →  选两份记录  →  engine/analyzer.py  →  报告与对比
```

## 入口和数据流

- `cli.py` 保留所有命令。`serve` 把最终生效的监听地址、端口和原始配置路径交给 `server.create_app`。`config.py` 先读基础配置，继而合并预设、工作区覆盖和显式命令参数。默认数据在 `data/loom_arena.sqlite3`。
- `server.py` 托管手机场景、时钟校准、触控上报和在线连接。`ingest/stroke_assembler.py` 按会话与手指编号拼接从按下到抬起的动作。写入整批成功后才更新手指状态，未抬手的触控不计入进度。
- `console.py` 挂载 `/`、`/console/` 和本机管理接口。`console_web/` 是静态文件，使用浏览器原生模块。电脑每秒查一次手机连接和各槽已落库的动作。连接数来自 WebSocket，动作数来自 SQLite，两者可能暂时不同。
- `ingest/capture.py` 是 CLI 和网页共用的旁路录制入口。`red_probe/runner.py` 按相同策略选择本地模拟或虚拟机柜。`gateway_client.py` 只允许空闲虚拟驱动。设备时长保护会考虑标定、端点偏移、变速和按压余量。
- `engine/analyzer.py` 对两卷提取特征。`scorer.py` 只接收测量结果和配置，评分后才整理排查建议。`report/` 负责 HTML、JSON、公式和图表。

## SQLite 如何兼容旧库

数据库启用 WAL 和外键。打开旧库时使用 `CREATE TABLE IF NOT EXISTS`，不删除、复制或改写已有记录。所有时间戳按 Unix 纪元毫秒保存。

| 表 | 内容 |
| --- | --- |
| `runs` | 一份卷子的编号、备注、角色、来源、策略、创建时间及元数据 |
| `sessions` | 同一台设备一次连续录制。包含账号、槽位、场景、屏幕大小、可选物理坐标和起止时间 |
| `touch_strokes` | 按下到抬起的完整轨迹。点列依次为 x、y、时间、接触长轴、短轴、压力 |
| `ui_events` | 页面当时发生的事，例如展示、切图、选择、发消息 |
| `arena_default` | 最多一条默认标准卷引用。只接受有动作的真人卷 |
| `arena_results` | 按机器卷与参考卷编号保存最近一次报告、分数和判定。列表取最新结果，打开时显示当前备注 |

改备注不改编号或来源。重新录制后请重新分析，已出报告保留评分时的样本数。删除会级联清除关联会话、动作、事件、默认指针和报告快照。独立导出的文件仍在。JSONL 的导出与回放只处理原始记录，保留 ID 和来源，冲突时整批回滚。

## 控制台接口

以下路径都在 `/api/v1/console` 下。连接地址和 Host 必须是本机，跨站来源不能执行管理操作。手机继续用原始协议，详见 [PROTOCOL_CLOTH_SDK](PROTOCOL_CLOTH_SDK.md)。

| 方法 | 用途 |
| --- | --- |
| `GET /settings`、`GET /environment` | 实际端口、可用局域网地址、默认考试选项，以及舞台槽位和网关驱动状态 |
| `GET /library` | 列表、默认卷、在线状态和最新报告摘要 |
| `GET /qr?host=…&run_id=…` | 仅为本机已发现地址和指定真人卷生成本地 PNG 二维码 |
| `GET /activity?run_id=…` | 在线数、是否结束及每台设备的已保存动作数 |
| `PATCH /runs/{rid}`、`DELETE /runs/{rid}` | 改 `name`、设置 `make_default` 或删除。在线录制和考试期间有删除保护 |
| `POST /jobs`、`GET /jobs` | 启动考试并读取最近一次进度。模式为 `capture`、`gateway`、`sim_local`、`analyze`、`diff` 或 `demo` |
| `POST /jobs/{job_id}/stop` | 让旁路录制提前结束，随后自动评分 |
| `GET /report`、`GET /report.json` | 指定 `candidate` 和 `baseline`。HTML 另支持 `previous` 对比及 `download=true` 下载 |
| `GET /lessons` | 带原生 MathML 的完整公式课 |

服务按单进程运行。任务状态和在线连接在进程内，刷新网页能继续查看，重启服务不会恢复进行中的任务。一次接收一个网页任务，重复请求返回 409。耗时的模拟和评分在工作线程执行，结束后可从库中再次打开结果。
