import type { Run, Entry, Library } from '../api/types'
import { human, title, labels, source } from '../common'
import { go, type Section } from '../navigation'

export const kinds = {
  human: '真人标准卷',
  behavior: '机器行为卷',
  reference: '合成参考卷',
  physical: '体能卷',
  human_mirror: '人手同卷',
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
export function merge(library: Library, archive: Entry[]): Row[] {
  const runs: Row[] = library.runs.map((r) => ({
    id: r.run_id,
    run: r,
    title: title(r),
    date: r.created_at_ms,
    kind: human(r) ? 'human' : r.role === 'loom_candidate' ? 'behavior' : 'reference',
    detail:
      r.stroke_count +
      ' 次动作' +
      (r.online ? ' · 录制中' : r.baseline_source === 'sim_probe' ? ' · 模拟' : ''),
    verdict: r.report?.verdict,
    score: r.report?.score,
  }))
  const exams: Row[] = archive.map((e) => ({
    id: e.run_id,
    entry: e,
    title: e.title,
    date: e.created,
    kind: e.kind,
    detail: (e.kind === 'audit' ? '本机自检' : labels[e.mode]) + ' · ' + source[e.provenance],
    verdict: e.verdict,
  }))
  return runs.concat(exams).sort((a, b) => b.date - a.date)
}
export const comparable = (r: Row) => ['physical', 'human_mirror', 'behavior'].includes(r.kind)
export function pair(a: Row, b: Row) {
  if (a.id === b.id) return
  if (a.kind === 'behavior' && b.kind === 'behavior') return 'behavior'
  if (!a.entry || !b.entry || a.entry.exam_id !== b.entry.exam_id) return
  if (a.kind === 'physical' && b.kind === 'physical') return 'diff'
  if (
    (a.kind === 'physical' && b.kind === 'human_mirror') ||
    (a.kind === 'human_mirror' && b.kind === 'physical')
  )
    return 'mirror'
}
export function show(r: Row, from: Section) {
  if (r.entry) go('result', { rid: r.id, from })
  else if (r.kind === 'reference') go('exam', { baseline: r.id })
  else if (r.kind === 'human') go('record', { id: r.id, from })
  else
    go(r.run?.report ? 'report' : 'analyze', {
      candidate: r.id,
      baseline: r.run?.report?.baseline,
      from,
    })
}
export const action = (r: Row) =>
  r.kind === 'human'
    ? r.run?.online
      ? '查看进度'
      : '继续录制'
    : r.kind === 'reference'
      ? '模拟考试'
      : r.kind === 'behavior' && !r.verdict
        ? '分析'
        : '查看报告'
