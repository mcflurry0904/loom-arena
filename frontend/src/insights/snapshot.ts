import { format } from './experiments'

export interface ReportProps {
  kind: 'behavior' | 'physical' | 'audit'
  id: string
  baseline?: string
  htmlUrl: string
  jsonUrl?: string
  onCompare: () => void
  compareLabel?: string
  onRecord: () => void
}

interface Source {
  provenance?: 'production_live' | 'virtual_stage' | 'probe_or_synthetic_ref'
  banner?: string
}

export const unknownSource = '内部联调参考 · 旧报告没有记录采集来源，无法验证实战表现。'

export interface PhysicalCheck {
  module: string
  metric: string
  value: number | null
  unit: string
  threshold: string
  status: 'PASS' | 'FAIL' | 'N/A'
}

export type Point = [number, number]
export interface Action {
  group: number
  label: string
  trace_id: string
  status: 'completed' | 'error' | 'rejected'
  metrics: Record<string, number | null>
  l1_intent: { phone_id: string; start_px?: Point; pixel_xy?: Point }
  l2_projected_px: Point[]
  l4_strokes: { events: { x_px: number; y_px: number; t_host_ms: number }[] }[]
  anomalies: string[]
}

export interface Physical extends Source {
  run_id: string
  overall_status: 'PASS' | 'WARN' | 'FAIL'
  mode: 'virtual_stage' | 'puppet_phone' | 'offline_replay' | 'human_mirror'
  patch_yaml: string
  summary: { title?: string }
  suite_name: string
  slots?: Partial<Record<string, { screen_resolution: Point }>>
  actions: Action[]
  checks: PhysicalCheck[]
  recommendations: string[]
  mirror?: { human_id: string } | null
}

export interface AuditCase {
  name: string
  fault: boolean
  evidence: Record<string, unknown>
  verdict: string
}

export interface Audit extends Source {
  run_id: string
  verdict: 'PASS' | 'FAIL'
  notes: string[]
  holdout_source: string
  cases: AuditCase[]
  matrix: { tp: number; tn: number; fp: number; fn: number; inconclusive: number }
}

export const areas = {
  l1_micro: '手部动作',
  l2_session: '会话节奏',
  l3_matrix: '多机配合',
  ensemble_ml: '综合模型',
}

export type Area = keyof typeof areas
export const layers = Object.keys(areas) as Area[]
export interface Behavior extends Source {
  verdict: 'PASS' | 'WARN' | 'HIGH_RISK' | 'insufficient_data'
  baseline_source?: string
  candidate: { name: string; run_id: string }
  baseline: { name: string; run_id: string }
  total_score: number | null
  counts: { strokes: number; slots: number }
  health?: {
    valid_swipes?: number
    candidate_swipes?: number
    ml_missing?: number
    gaps?: string[]
  }
  layers: Record<
    Area,
    {
      score: number | null
      status: string
      risks: Record<string, number>
      metrics: Record<string, unknown>
    }
  >
  weights: Partial<Record<Area, number>>
  attribution: Record<string, number>
  hints: {
    finding: string
    target_repo: string
    contribution: number
    parameter: string
    recommendation: string
  }[]
  drift: Record<
    string,
    { candidate: number; baseline: number; score: number; ks_d: number; wasserstein_norm: number }
  >
  charts: { candidate?: { lanes?: Record<string, Point[]> } }
}

export type Snapshot = Physical | Behavior | Audit

export function nameOf(s: Snapshot) {
  if ('layers' in s) {
    const name = s.candidate.name
    if (name === 'naive_round_robin') return '顺序轮换'
    if (name === 'burst_randomized') return '分段轮换'
    return name
  }
  if ('actions' in s) return s.summary.title || s.suite_name
  return '考官自检'
}

/** 仅复制与排查有关的读数和配置建议，排除轨迹、聊天文本及原生设备元数据。 */
export function summary(s: Snapshot) {
  const head = {
    名称: nameOf(s),
    来源: s.banner || unknownSource,
    编号: 'candidate' in s ? s.candidate.run_id : s.run_id,
    结论: 'actions' in s ? s.overall_status : s.verdict,
  }
  if ('matrix' in s)
    return JSON.stringify(
      {
        ...head,
        留出来源: s.holdout_source,
        混淆矩阵: s.matrix,
        备注: s.notes,
        样本: s.cases.map(({ fault, name, verdict }) => ({ fault, name, verdict })),
      },
      null,
      2,
    )
  if ('actions' in s)
    return JSON.stringify(
      {
        ...head,
        运行方式: s.mode,
        动作数: s.actions.length,
        门禁: s.checks,
        建议: s.recommendations,
      },
      null,
      2,
    )
  return JSON.stringify(
    {
      ...head,
      参考卷: s.baseline.name,
      动作数: s.counts.strokes,
      暴露风险分: s.total_score,
      缺项: s.health?.gaps ?? ['历史快照未记录样本覆盖情况'],
      分层: layers.map((k) => ({
        名称: areas[k],
        得分: s.layers[k].score,
        权重: s.weights[k] ?? 0,
      })),
      前五项排查建议: s.hints.slice(0, 5),
    },
    null,
    2,
  )
}

export function contribution(r: Behavior, k: Area) {
  return (r.weights[k] ?? 0) * (r.layers[k].score ?? 0)
}

export function equation(r: Behavior) {
  const terms = layers.flatMap((k) => {
    const share = r.weights[k]
    const score = r.layers[k].score
    return share && score != null ? [format(score, 2) + ' × ' + format(share, 4)] : []
  })
  return terms.length
    ? terms.join(' + ') + ' ≈ ' + format(r.total_score, 2)
    : '可参与计分的样本不足，暂不计算总分。'
}
