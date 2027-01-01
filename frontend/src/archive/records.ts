import type { Run, Entry, Library } from '../api/types'
import { title, labels, source } from '../common'
import { go, type Section } from '../navigation'

export const kinds = {
  human: '我的答卷（真人）',
  behavior: '机器答卷（仿人）',
  reference: '合成参考卷',
  physical: '硬件校准单',
  human_mirror: '人手同卷实验',
  audit: '考官自检',
}
export type Kind = keyof typeof kinds
export interface Row {
  id: string
  kind: Kind
  title: string
  date: number
  detail: string
  verdict?: string
  score?: number | null
  run?: Run
  entry?: Entry
}

// 名称可改，不能用名称或成绩判定来源。旁路和主动虚拟探针共用 gateway_probe。
export const isHuman = (r: Run) =>
  r.role === 'human_baseline' && r.baseline_source === 'recorded_human'
export const isMachine = (r: Run) =>
  r.role === 'loom_candidate' && r.baseline_source === 'gateway_probe'
export const isCalibration = (e: Entry) =>
  e.kind === 'physical' &&
  e.exam_id !== 'puppet_human_mirror' &&
  (e.mode === 'virtual_stage' || e.mode === 'puppet_phone')
export const isOfficial = (r: Row) =>
  r.run ? isHuman(r.run) || isMachine(r.run) : !!r.entry && isCalibration(r.entry)

export const filters = {
  all: '真实记录',
  human: kinds.human,
  behavior: kinds.behavior,
  physical: kinds.physical,
  dev: '开发记录',
}
export type Filter = keyof typeof filters
export function filterRows(all: Row[], filter: Filter, term: string) {
  const needle = term.toLowerCase().trim()
  return all.filter(
    (r) =>
      (filter === 'dev'
        ? !isOfficial(r)
        : isOfficial(r) && (filter === 'all' || filter === r.kind)) &&
      [
        r.id,
        r.title,
        r.run?.name,
        r.entry?.exam_id,
        r.verdict,
        r.detail,
        kinds[r.kind],
        r.run?.baseline_source,
        r.entry?.mode,
        r.entry?.provenance,
      ]
        .join(' ')
        .toLowerCase()
        .includes(needle),
  )
}

function describe(run: Run) {
  const origin =
    {
      recorded_human: '手机录制',
      gateway_probe: '舞台采集',
      sim_probe: '离线模拟',
      synthetic_reference: '合成示例',
    }[run.baseline_source] ?? '来源待核实'
  return origin + ' · ' + run.stroke_count + ' 次动作' + (run.online ? ' · 录制中' : '')
}

export function merge(library: Library, archive: Entry[]): Row[] {
  const runs: Row[] = library.runs.map((r) => ({
    id: r.run_id,
    run: r,
    title: title(r),
    date: r.created_at_ms,
    kind: isHuman(r) ? 'human' : r.role === 'loom_candidate' ? 'behavior' : 'reference',
    detail: describe(r),
    verdict: r.report?.verdict,
    score: r.report?.score,
  }))
  const exams: Row[] = archive.map((e) => ({
    id: e.run_id,
    entry: e,
    title: e.title,
    date: e.created,
    kind: e.kind,
    detail:
      (e.kind === 'audit' ? '本机自检' : labels[e.mode]) +
      ' · ' +
      (source[e.provenance] ?? '来源待核实'),
    verdict: e.verdict,
  }))
  return runs.concat(exams).sort((a, b) => b.date - a.date)
}
export function pair(a: Row, b: Row) {
  if (a.id === b.id) return
  if (a.kind === b.kind && isOfficial(a) !== isOfficial(b)) return
  if (a.run && b.run && a.kind === b.kind) return a.kind === 'behavior' ? 'behavior' : 'samples'
  if (!a.entry || !b.entry || a.entry.exam_id !== b.entry.exam_id) return
  if (a.kind === b.kind) return a.kind === 'audit' ? 'audit' : 'diff'
  if (
    (a.kind === 'physical' && b.kind === 'human_mirror') ||
    (a.kind === 'human_mirror' && b.kind === 'physical')
  )
    return 'mirror'
}
export function show(r: Row, from: Section) {
  if (r.entry) go('result', { rid: r.id, from })
  else if (r.kind === 'reference' || r.kind === 'human')
    go('diff', { candidate: r.id, compare: 'samples', from })
  else
    go(r.run?.report ? 'report' : 'analyze', {
      candidate: r.id,
      baseline: r.run?.report?.baseline,
      from,
    })
}
export const action = (r: Row) =>
  r.kind === 'human' || r.kind === 'reference'
    ? '查看样本'
    : r.kind === 'behavior' && !r.run?.report
      ? '分析'
      : '查看报告'
