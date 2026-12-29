import type { Area, Behavior } from './snapshot'
import { format } from './experiments'

type Principle = [string, string, string, number?, string?]

// 面板只解释后端快照与记分口径，不在前端重算门禁或改写判定。
export const physical: Record<string, Principle> = {
  samples: [
    '完成动作数',
    '网关成功执行的动作数，人手或离线按已交卷的动作数统计。',
    'N = Σ 1[已完成]',
  ],
  execution_errors: [
    '执行异常',
    '先检查网关回执。被拒绝或中止的指令也计入。',
    '指令总数 − 已完成数',
  ],
  unobserved: [
    '未观测触控',
    '已经完成的动作里，屏幕没有回传主笔画的次数。',
    '已完成数 − 有主笔画数',
  ],
  miss_rate: [
    '漏点率',
    '屏幕上没有检测到落笔。先核对触点来源和实际接触。',
    '漏点动作数 ÷ 已完成数',
  ],
  split_touch_rate: ['断触率', '一次动作中留下了多段笔画。', '断触动作数 ÷ 已完成数'],
  stuck_touch_rate: ['粘手率', '存在未正常抬笔或无法归到某一笔的触点。', '粘手动作数 ÷ 已完成数'],
  contact_area_cv: [
    '接触面积波动',
    '比较接触椭圆长短轴乘积的离散程度，只有两轴都有效时才采纳。',
    'σ(长轴 × 短轴) ÷ μ(长轴 × 短轴)',
  ],
  rms: ['落点均方根误差', '以规划为基准，较远的偏差对这个数影响更大。', '√(Σ‖L4 − L2‖² ÷ n)', 9],
  max: ['最远落点误差', '找出点击中实际触点与规划距离最远的一次。', 'max ‖L4 − L2‖', 9],
  frechet: [
    '最大 Fréchet 距离',
    '依照顺序匹配两条轨迹，比较最坏位置。几何计算先按 0.5 mm 补点。',
    'max(各笔最优保序配对的最大距离)',
    11,
  ],
  mean_normal: [
    '最大平均法向误差',
    '先算一笔中各触点到规划折线的最近距离，再找平均值最大的一笔。',
    'max(平均点到折线距离)',
    11,
  ],
  velocity_corr: [
    '最低速度相关性',
    '规划与实测各取 20 个归一化时刻的速度。越接近 1，同步变化越明显。',
    'min Pearson(v₂, v₄)',
  ],
  sample_rate_hz: [
    '最低采样率',
    '按不同时间戳数统计，不把几何补点算作原始采样。',
    'min [(时间戳数 − 1) ÷ 时长（秒）]',
  ],
  backlash_x_mm: [
    'X 轴回程差',
    '同一个锚点从左右两侧靠近，先扣除规划，再比较偏差。',
    '|平均(正向偏差 − 反向偏差)|',
    10,
  ],
  backlash_y_mm: [
    'Y 轴回程差',
    '同一个锚点从上下两侧靠近，减少固定标定偏移的干扰。',
    '|平均(正向偏差 − 反向偏差)|',
    10,
  ],
  mean_dwell_bias_ms: [
    '平均按压偏差',
    '正数代表抬起较晚，负数代表较早。门禁取绝对值。',
    '平均(t₄ − t₂)',
    12,
  ],
  dwell_rmse_ms: [
    '按压均方根误差',
    '将正向和负向的时长误差都计入，避免互相抵消。',
    '√(Σ(t₄ − t₂)² ÷ n)',
    12,
  ],
  slope: [
    '脉宽响应斜率',
    '斜率接近 1 说明时长随规划同步变化。严重偏离时先检查时钟。',
    'a = cov(t₂, t₄) ÷ var(t₂)',
    12,
  ],
  burst_success_rate: ['连点成功率', '只统计正常结束、无异常的连点。', '完整连点数 ÷ 连点总数'],
  burst_safety_violation: [
    '触发连点保护',
    '若出现安全拒绝，请核对冷却边界和网关回执。',
    '任一次触发记 1，否则为 0',
  ],
  burst_min_gap_ms: [
    '最短连点间隔',
    '同组连续两次接触之间，屏幕没有被按住的最短时间。',
    'min(下一次按下 − 本次抬起)',
  ],
  settling_error_mm: [
    '空移后余震误差',
    '检查远距离移动后落点与实际规划的偏差。',
    '平均 ‖L4 − L2‖',
    9,
  ],
  cross_slot_phantom_count: [
    '非目标槽串扰',
    '动作归属窗口内，非目标槽出现了多少次落笔。',
    'Σ 非目标槽 down 次数',
  ],
  slot_rms_spread_mm: [
    '槽间精度差',
    '用误差最大的槽位减去最小的槽位，至少需要两个槽位。',
    'max RMS − min RMS',
    9,
  ],
}

export function gateInfo(key: string): Principle {
  return (
    physical[key] ??
    physical[key.replace(/_(mm|px)$/, '')] ?? [key, '查看本次实测与门槛。', '按原始报告判定']
  )
}

export const risks: Record<string, Principle> = {
  smoothness: [
    '平滑度与微颤',
    '滑动是否总是过分平滑，是否还保留细微侧向修正？',
    '平均风险(LDLJ、残差、微颤占比)',
    0,
    'ldlj residual_rms tremor_psd_ratio',
  ],
  curvature: [
    '弯曲与换向',
    '滑动的方向变化是自然分散，还是总在重复？',
    '平均风险(曲率熵、换向率)',
    5,
    'curvature_entropy sign_flip_rate',
  ],
  velocity: [
    '速度峰值',
    '峰速出现的时刻是否过分一致？',
    'max(速度分布风险, R(1 − 峰值位置标准差 ÷ 0.07))',
    5,
    'velocity_peak_ratio velocity_skew peak_std',
  ],
  tap: [
    '点击落点与停留',
    '同一目标下，落点和按压时间与参考卷相比如何？',
    '平均风险(点击半径、停留时长)',
    5,
    'tap_radius tap_dwell_ms',
  ],
  boundary: [
    '触控边缘聚集',
    '落点是否都挤在一圈边界？只有样本数足够的目标参与计算。',
    '各目标 max(边缘陡降风险, 边缘占比风险) 的中位数',
    undefined,
    'targets',
  ],
  ellipse: [
    '接触椭圆',
    '接触面积过于恒定时，先检查设备能否真实报告长短轴。',
    'max(R(1 − 面积变异系数 ÷ 0.08), R(1 − 包络变化 ÷ 0.12))',
    undefined,
    'area_cv envelope_change',
  ],
  keyboard: [
    '跨键距离与耗时',
    '手指移得更远时，打字耗时有没有一起增加？',
    '综合考虑 Fitts 相关、回删与长停顿；无相关性读数时仅评高停顿样本。',
    2,
    'fitts_corr backspace_rate long_pause_rate',
  ],
  timing_drift: [
    '时间分布',
    '做决定、阅读和应对弹窗所用时间是否普遍偏离参考卷？',
    '决策与停留等可比时间分布的平均风险',
    5,
    'decision_iai_sec content_dwell_ms read_latency_ms reaction_ms',
  ],
  cadence: [
    '操作节拍',
    '即使间隔有长有短，也可能按固定周期重复。',
    'max(间隔过于均匀风险, 周期相关风险, 整体过快风险)',
    3,
    'iai_cv ljung_box_p iai_median_ratio',
  ],
  content: [
    '内容与停留',
    '内容更复杂或消息更长时，有没有多花些时间？',
    'R((0.38 − 可用相关系数均值) ÷ 0.36)',
    undefined,
    'content_dwell_corr read_corr',
  ],
  decisions: [
    '决策模式',
    '动作选择的组合、顺序和比例是否太固定？',
    'max(三连组合风险, 游程风险, 喜好比例偏差)',
    undefined,
    'like_ratio baseline_like_ratio runs_p trigram_entropy',
  ],
  markov: [
    '动作转换',
    '上一步做完后，下一步的选择和参考卷相差多大？',
    'R(转移分布 JS 散度 ÷ 0.25)',
    undefined,
    'markov_jsd',
  ],
  popup: [
    '突发干扰',
    '弹窗出现后，处理是否过快或过于整齐？',
    'max(R((400 − 响应中位数) ÷ 120), 响应变异过小风险)',
    undefined,
    'reaction_median_ms reaction_cv',
  ],
  mutex: [
    '多机互斥',
    '比较实测重叠与随机错开后的重叠，必要时也检查阅读窗口。',
    'R(重叠抑制率) × min(1, 0.02 ÷ p)',
    4,
    'observed_overlap_ms expected_overlap_ms mutex_p_value window_mutex_p_value',
  ],
  synchrony: [
    '同步与排队',
    '按五秒分窗，找出经常一起动或总是错开的设备。',
    'max(同步风险, 分时独占风险)',
    4,
    'cohort_corr cohort_cosine multi_slot_window_rate',
  ],
  floor: [
    '换机空档',
    '检查连最快的几次换机是否都留有明显空档。',
    '空移下界风险 × max(0.25, 互斥支持度)',
    undefined,
    'switch_floor_ms sub100_rate',
  ],
  travel: [
    '空移与距离',
    '设备隔得越远，换机空档是否越长？',
    'max(距离相关风险, 远近下界差风险)',
    undefined,
    'travel_distance_corr travel_p travel_floor_gap_ms travel_floor_p',
  ],
  order: [
    '换槽顺序',
    '从同一台出发，下一台的选择是否过于固定？',
    'R(1 − 槽位转移熵 ÷ 0.9)',
    undefined,
    'slot_order_entropy',
  ],
  relay: [
    '接力频率',
    '每台设备是不是才做一个动作就换下一台？',
    'R((4 − 平均连续动作数) ÷ 3) × 互斥支持度',
    4,
    'macro_batch_size',
  ],
  isolation_forest: [
    '孤立森林',
    '有多少滑动容易与正常样本分开？',
    'R(0.75 × 越线比例 + 0.25 × tanh(平均超出幅度))',
    6,
    'outlier_rate mean_excess',
  ],
  lof: [
    '局部离群因子',
    '每个动作附近的同类样本是否稀少？',
    'R(0.75 × 越线比例 + 0.25 × tanh(平均超出幅度))',
    6,
    'outlier_rate mean_excess',
  ],
  mahalanobis: [
    '马氏距离',
    '单个特征都很普通时，组合起来是否反常？',
    'R(0.75 × 越线比例 + 0.25 × tanh(平均超出幅度))',
    6,
    'outlier_rate mean_excess',
  ],
  mode_collapse: [
    '动作过于相似',
    '大部分特征是否都集中在很窄的范围内？',
    '超过半数跨度比小于 0.45 时，下限为 R(1 − 跨度比中位数)，只补差额。',
    7,
    'collapsed_fraction median_ratio',
  ],
}

const labels: Record<string, string> = {
  ldlj: '滑动平滑度',
  residual_rms: '横向残差',
  tremor_psd_ratio: '微颤能量占比',
  curvature_entropy: '曲率熵',
  sign_flip_rate: '转向频率',
  velocity_peak_ratio: '峰速位置',
  velocity_skew: '速度偏度',
  peak_std: '峰速位置标准差',
  tap_radius: '落点半径',
  tap_dwell_ms: '点击停留 (ms)',
  area_cv: '接触面积变异系数',
  envelope_change: '接触包络变化',
  fitts_corr: '按键难度与耗时相关性',
  backspace_rate: '回删率',
  long_pause_rate: '长停顿率',
  decision_iai_sec: '决策间隔 (s)',
  content_dwell_ms: '内容停留 (ms)',
  read_latency_ms: '阅读延迟 (ms)',
  reaction_ms: '干扰响应 (ms)',
  iai_cv: '间隔变异系数',
  ljung_box_p: '周期检验 p 值',
  iai_median_ratio: '中位间隔比',
  content_dwell_corr: '内容与停留相关性',
  read_corr: '消息与阅读时间相关性',
  like_ratio: '喜欢比例',
  baseline_like_ratio: '参考喜欢比例',
  runs_p: '游程检验 p 值',
  trigram_entropy: '三连组合熵',
  markov_jsd: '转移分布差异',
  reaction_median_ms: '干扰响应中位数 (ms)',
  reaction_cv: '干扰响应变异系数',
  observed_overlap_ms: '实际重叠 (ms)',
  expected_overlap_ms: '期望重叠 (ms)',
  mutex_p_value: '互斥检验 p 值',
  window_mutex_p_value: '阅读窗口互斥 p 值',
  cohort_corr: '跨机相关系数',
  cohort_cosine: '分窗余弦相似度',
  multi_slot_window_rate: '多机活跃窗口占比',
  switch_floor_ms: '换机耗时 P05 (ms)',
  sub100_rate: '小于 100 ms 的占比',
  travel_distance_corr: '距离与耗时相关性',
  travel_p: '距离相关检验 p 值',
  travel_floor_gap_ms: '远近下界差 (ms)',
  travel_floor_p: '下界差检验 p 值',
  slot_order_entropy: '槽位转移熵',
  macro_batch_size: '同槽连续动作数',
  outlier_rate: '越线比例',
  mean_excess: '平均超出幅度',
  collapsed_fraction: '低跨度占比',
  median_ratio: '跨度比中位数',
}

export function evidence(r: Behavior, area: Area, risk: string): string[] {
  const m = r.layers[area].metrics
  const child = m[risk === 'ellipse' ? 'native_ellipse' : risk]
  const record = child && typeof child === 'object' ? (child as Record<string, unknown>) : m
  if (risk === 'boundary' && m.target_stats) {
    const stats = m.target_stats as Record<string, { n: number; p_edge?: number }>
    return Object.entries(stats)
      .filter(([, row]) => row.n >= 10 && row.p_edge != null)
      .map(([id, row]) => id + ' 边缘占比 ' + format((row.p_edge ?? 0) * 100) + '%')
  }
  return (
    risks[risk]?.[4]?.split(' ').flatMap((key) => {
      const d = r.drift[key]
      const title = labels[key] ?? key
      if (d)
        return [
          `${title} 参考 ${format(d.baseline)} → 实测 ${format(d.candidate)}，分布风险 100 × (0.55 × ${format(d.ks_d)} + 0.45 × tanh(0.65 × ${format(d.wasserstein_norm)})) ≈ ${format(d.score, 2)}`,
        ]
      const value = record[key]
      return typeof value === 'number' ? [title + ' ' + format(value, 5)] : []
    }) ?? []
  )
}
