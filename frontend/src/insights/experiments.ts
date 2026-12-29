/** 单变量教学样例，参数与档案、后端评分完全隔离。 */
export interface Experiment {
  title: string
  control: string
  unit?: string
  min: number
  max: number
  step: number
  start: number
  result: string
  predict: (x: number) => number
  context: string
  explain: (x: number) => string
}

export const experiments: Experiment[] = [
  {
    title: '滑动顿挫',
    control: '顿挫能量',
    min: 1,
    max: 60,
    start: 15,
    step: 1,
    result: '平滑度 LDLJ',
    predict: (x) => -Math.log(x + 1e-9),
    context: '固定滑动时长和峰速为 1，单独改变加速度变化率的平方积分。',
    explain: (x) => `−ln(${x} + ε) 同一段滑动，能量越大，曲线越不平滑。`,
  },
  {
    title: '微颤频带',
    control: '6–15 Hz 内能量',
    unit: '份',
    min: 0,
    max: 10,
    start: 3,
    step: 0.5,
    result: '能量占比',
    predict: (x) => x / (10 + 1e-9),
    context: '1–20 Hz 总能量固定为 10 份，看看有多少落在微颤频带内。',
    explain: (x) => `${x} ÷ (10 + ε) 约占 ${x * 10}%。真实读数还取决于采样率与滤波。`,
  },
  {
    title: '跨键打字',
    control: '两键中心距',
    unit: 'px',
    min: 40,
    max: 320,
    start: 120,
    step: 10,
    result: '目标难度 ID',
    predict: (x) => Math.log2(1 + x / 40),
    context: '目标键宽 40 px，手指要跨越多远？',
    explain: (x) =>
      `log₂(1 + ${x} ÷ 40) 距离拉长后难度会增加。还要用多次击键比较难度与耗时的排名。`,
  },
  {
    title: '固定节拍',
    control: '相邻间隔相关系数',
    min: -0.5,
    max: 0.5,
    start: 0.3,
    step: 0.01,
    result: '第一拍对 Q 的贡献',
    predict: (x) => (20 * 22 * x ** 2) / 19,
    context: '取 20 个操作间隔，只看错开一拍的项。负相关也可能暴露循环节奏。',
    explain: (x) => `20 × 22 × (${x})² ÷ 19 完整检验还会合并其他拍数，再求 p 值。`,
  },
  {
    title: '跨机互斥',
    control: '重叠不超过实测的次数',
    unit: '次',
    min: 0,
    max: 40,
    start: 1,
    step: 1,
    result: '互斥检验 p 值',
    predict: (x) => (x + 1) / 401,
    context: '随机错开时钟 400 次。其中有几次的重叠时间和实测一样少、甚至更少？',
    explain: (x) => `(1 + ${x}) ÷ 401 次数越少，当前重叠量越罕见。分子加一，避免 p 值变成零。`,
  },
  {
    title: '两卷分布',
    control: '标准化搬运距离 W',
    min: 0,
    max: 5,
    start: 1,
    step: 0.05,
    result: '单项分布风险',
    predict: (x) => 100 * (0.55 * 0.5 + 0.45 * Math.tanh(0.65 * x)),
    context: '固定两卷累计分布的最大距离 KS 为 0.5，逐渐拉大搬运距离。',
    explain: (x) => `100 × (0.55 × 0.5 + 0.45 × tanh(0.65 × ${x})) 距离很大时，增加的分数趋缓。`,
  },
  {
    title: '模型合议',
    control: '孤立森林分数',
    min: 0,
    max: 100,
    start: 40,
    step: 1,
    result: '加权模型分',
    predict: (x) => 0.35 * x + 0.35 * 20 + 0.3 * 60,
    context: '固定局部离群因子 20 分、马氏距离 60 分。先看三个模型如何表决。',
    explain: (x) => `0.35 × ${x} + 0.35 × 20 + 0.30 × 60 下一课再考虑整批动作的相似程度。`,
  },
  {
    title: '方差坍缩',
    control: '特征跨度比中位数',
    min: 0,
    max: 0.44,
    start: 0.3,
    step: 0.01,
    result: '修正后模型分',
    predict: (x) => Math.max(65, 100 * (1 - x)),
    context: '原始模型分为 65，且已有超过一半的特征跨度比小于 0.45。',
    explain: (x) => `max(65, 100 × (1 − ${x})) 模型只补足差额，原分更高就保留原分。`,
  },
  {
    title: '总分与缺项',
    control: '手部动作分数',
    min: 0,
    max: 100,
    start: 60,
    step: 1,
    result: '总风险分',
    predict: (x) => (35 * x + 25 * 30) / 60,
    context: '只有手部动作和会话节奏能计分。节奏固定 30 分，原始权重分别为 35 和 25。',
    explain: (x) => `(35 × ${x} + 25 × 30) ÷ 60 缺失两项后，手部实际权重为 35/60。`,
  },
  {
    title: '执行与规划',
    control: '实测落点 L4',
    unit: 'px',
    min: 96,
    max: 120,
    start: 110,
    step: 0.5,
    result: '执行误差 / px',
    predict: (x) => Math.abs(x - 108),
    context: '横轴意图 L1 为 100 px，逆投影后的规划 L2 为 108 px，三点纵坐标相同。',
    explain: (x) => `|${x} − 108| 执行误差随落点变化，规划偏移始终是 8 px。`,
  },
  {
    title: '双向背隙',
    control: '反向平均偏差',
    unit: 'mm',
    min: -1,
    max: 1,
    start: -0.2,
    step: 0.01,
    result: '单锚点回程差 / mm',
    predict: (x) => Math.abs(0.4 - x),
    context: '从正向靠近时，偏差为 +0.4 mm。将同一锚点的反向靠近结果移到左右两侧。',
    explain: (x) => `|0.4 − (${x})| 两个方向偏到同一位置时，回程差为零，绝对偏差仍可能存在。`,
  },
  {
    title: '轨迹配对',
    control: '实测平行偏移',
    unit: 'mm',
    min: 0,
    max: 4,
    start: 0,
    step: 0.1,
    result: '粗采样配对距离 / mm',
    predict: (x) => Math.hypot(2, x),
    context: '两条长 4 mm 的平行线。规划只记录两个端点，实测每 0.5 mm 记录一点。',
    explain: (x) => `√(2² + ${x}²) 规划也按 0.5 mm 补点后，离散 Fréchet 距离降至真实偏移 ${x} mm。`,
  },
  {
    title: '电磁铁时序',
    control: '实际规划脉宽',
    unit: 'ms',
    min: 60,
    max: 500,
    start: 150,
    step: 5,
    result: '预计接触时长 / ms',
    predict: (x) => 1.05 * x + 10,
    context: '假设在稳定触发范围内，拟合斜率为 1.05，截距为 10 ms，忽略单次残差。',
    explain: (x) => `1.05 × ${x} + 10 净偏差随脉宽增长。截距不能区分吸合和释放两个延迟。`,
  },
  {
    title: '混淆矩阵',
    control: '漏检故障',
    unit: '项',
    min: 0,
    max: 8,
    start: 0,
    step: 1,
    result: '故障捕获率 / %',
    predict: (x) => ((8 - x) / 8) * 100,
    context: '在 8 项故障中，漏检一项会怎样？正常对照的误报要另算。',
    explain: (x) => `(8 − ${x}) ÷ 8 × 100% 每漏检一项，捕获率下降 12.5 个百分点。`,
  },
]

export function format(value: number | null | undefined, precision = 3) {
  if (value == null || !Number.isFinite(value)) return '—'
  if (Math.abs(value) < 10 ** -precision && value !== 0) return value.toExponential(2)
  return String(Number(value.toFixed(precision)))
}

export function clampStep(exp: Experiment, fraction: number) {
  const f = Math.max(0, Math.min(1, fraction))
  return Number((exp.min + exp.step * Math.round((f * (exp.max - exp.min)) / exp.step)).toFixed(5))
}
