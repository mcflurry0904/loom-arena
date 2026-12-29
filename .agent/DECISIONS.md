# 协议核验与设计依据

- 保留独立 8790。workspace scripts/config.py 的 arena_config 通过绝对 base_config 覆盖为 8791，并覆盖 host、网关、舞台 HTTP/WS、槽位。watch 使用 readonly 与 /weaver-owns-gateway，不绕过。旁路只订阅，不能仅凭舞台有数据声称真实 Weaver。
- 读过 loom-eval 的 src 与 tests。继承严格凸校验、均距 √2 的 Hartley 归一化、条件数 1e8 上限及逆投影。五次握手取低 RTT 样本偏移中位。按槽位和时间水位静默归因，逐指针切笔，孤儿、取消、未闭合单列。L2 取 z_down 前最后 rapid 至 z_up，保留 dwell 和运动原时序。几何比较先细化至 0.5 mm。图表区分意图、规划、实测，分差按指标方向处理，缺项不算改善。
- 读过 gateway 的 /api/v1/racks/{rack_id} 下 status（driver/state/z_is_down）、slots（slots[] 内 screen_resolution、calibration_points.pixel/physical_mm、safe_margin_mm）及 actions。用唯一 X-Loom-Trace-Id，intent 为 tap(pixel_xy,dwell_ms)、swipe(start_px,end_px,duration_ms) 或 move(target_mm)，options.profile=human_default、include_plan=true。记录 plan_snapshot.segments、timing.accepted_at_ms/finished_at_ms、execution、gcode_lines。/ws/v1/racks/{rack_id}/events 按 trace_id 归集，报警中止，不重试实体动作。
- virtual-loom-3d 的 /ws/mock-phone/{slot_id} 给 type=touch、action、u/v、pointer_id、ts_ms，/ws/stage 给 mock_phone_touch 和 slot_id。优先源时间，缺失才用宿主接收时间。跨槽用同一舞台时间轴。
- 生产规划会抖动端点并改变按压，最低实际脉宽受 45 ms 限制。30 ms 是请求，报告以实际规划为准。接触净偏差不能唯一确定吸合及释放两项延迟，只给带假设的候选补丁，绝不写上游。滑动速度范围 20–250 mm/s，连续通电上限 1500 ms，留出线圈余量。
- 原库三份 recorded_human 分别只有 12、9、4 条满足初筛的滑动。独立自测须区分真实留出、可复现的合成留出以及不足的证据，禁止改写来源。
- L1 归一化取决于训练侧四分位距。最初的单向留出出现 WARN，故将两组交换，用双向均值与原阈值比较。两次原始分及风险原因都写入结果。这是观察首批样本后做的方法选择，尚待新录制独立复验。自检不等同于 ML 整卷验收。
- 浏览器验收用独立内存库和本地 Chrome，截图解码依赖仅放在可选 browser 组。模拟指针产生的标准卷与镜像触控不进入用户历史库。自检与 demo-offline 按 CLI 原行为追加归档，复验另用空库。
