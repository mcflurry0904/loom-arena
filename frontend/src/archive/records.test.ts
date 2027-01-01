import { afterEach, expect, it } from 'vitest'
import type { Entry, Library, Run } from '../api/types'
import { readRoute } from '../navigation'
import { action, filterRows, isOfficial, merge, pair, show, type Row } from './records'

function run(id: string, created: number, fields: Partial<Run> = {}): Run {
  return {
    run_id: id,
    name: id,
    role: 'human_baseline',
    baseline_source: 'recorded_human',
    created_at_ms: created,
    stroke_count: 15,
    online: false,
    ...fields,
  }
}

function entry(id: string, created: number, fields: Partial<Entry> = {}): Entry {
  return {
    run_id: id,
    created,
    kind: 'physical',
    title: '装机速检',
    exam_id: 'quick_check',
    mode: 'virtual_stage',
    verdict: 'PASS',
    provenance: 'virtual_stage',
    ...fields,
  }
}

const candidate = { role: 'loom_candidate', baseline_source: 'sim_probe' } as const

function archive() {
  const library: Library = {
    default: 'h',
    runs: [
      run('h', 1),
      run('b', 8, {
        ...candidate,
        name: 'naive_round_robin',
        report: { score: 0, verdict: 'PASS', baseline: 'h' },
      }),
      run('b2', 7, { ...candidate, report: null }),
      run('s', 4, { name: 'reference_20', baseline_source: 'synthetic_reference' }),
      run('h2', 5, { online: true, name: 'reference_20' }),
    ],
  }
  const exams = [
    entry('p', 6),
    entry('m', 9, {
      kind: 'human_mirror',
      mode: 'human_mirror',
      provenance: 'probe_or_synthetic_ref',
    }),
    entry('o', 2, { kind: 'audit', title: '考官自检', provenance: 'probe_or_synthetic_ref' }),
    entry('p2', 3, { mode: 'puppet_phone', provenance: 'production_live' }),
  ]
  const rows = merge(library, exams)
  const byId = (id: string) => rows.find((r) => r.id === id)!
  return { library, exams, rows, byId }
}

afterEach(() => {
  history.replaceState(null, '', '/')
})

it('merges six record types by timestamp without sorting either API response in place', () => {
  const { library, exams, rows, byId } = archive()
  expect(rows.map((r) => r.id)).toEqual(['m', 'b', 'b2', 'p', 'h2', 's', 'p2', 'o', 'h'])
  expect(library.runs.map((r) => r.run_id)).toEqual(['h', 'b', 'b2', 's', 'h2'])
  expect(exams.map((r) => r.run_id)).toEqual(['p', 'm', 'o', 'p2'])
  expect(byId('b')).toMatchObject({
    title: '顺序轮换',
    kind: 'behavior',
    score: 0,
    verdict: 'PASS',
  })
  expect(byId('b').detail).toContain('模拟')
  expect(byId('h2')).toMatchObject({ title: 'reference_20', kind: 'human' })
  expect(byId('s')).toMatchObject({ title: '合成示例 20', kind: 'reference' })
  expect(byId('p').detail).toContain('虚拟闭环参考')
  expect(byId('m').detail).toContain('内部联调参考')
  expect(byId('p2').detail).toContain('实战级验收')
  expect(byId('o').detail).toContain('本机自检')
  expect(rows.filter(isOfficial).map((r) => r.id)).toEqual(['p', 'h2', 'p2', 'h'])
})

it('partitions real and development work by measured source, even with misleading names', () => {
  const { library, exams } = archive()
  const rows = merge(
    {
      ...library,
      runs: [
        ...library.runs,
        run('real', 13, { ...candidate, name: '离线模拟', baseline_source: 'gateway_probe' }),
        run('fake', 14, { ...candidate, name: '真人', baseline_source: 'synthetic_reference' }),
      ],
    },
    [
      ...exams,
      entry('replay', 11, { mode: 'offline_replay', title: '虚拟舞台' }),
      entry('mirrorMachine', 10, { exam_id: 'puppet_human_mirror' }),
    ],
  )
  const ids = (items: Row[]) => items.map((r) => r.id)
  expect(ids(filterRows(rows, 'all', ''))).toEqual(['real', 'p', 'h2', 'p2', 'h'])
  expect(ids(filterRows(rows, 'human', ''))).toEqual(['h2', 'h'])
  expect(ids(filterRows(rows, 'behavior', ''))).toEqual(['real'])
  expect(ids(filterRows(rows, 'physical', ''))).toEqual(['p', 'p2'])
  expect(ids(filterRows(rows, 'dev', ''))).toEqual([
    'fake',
    'replay',
    'mirrorMachine',
    'm',
    'b',
    'b2',
    's',
    'o',
  ])
  expect(ids(filterRows(rows, 'dev', 'SIM_PROBE '))).toEqual(['b', 'b2'])
  expect(ids(filterRows(rows, 'all', 'SIM_PROBE '))).toEqual([])
  expect(pair(rows[0], rows[1])).toBeUndefined()
  expect(
    pair(
      rows[2],
      rows.find((r) => r.id === 'p')!,
    ),
  ).toBeUndefined()
})

it('handles empty data and preserves equal-time ordering with missing scores and empty baselines', () => {
  expect(merge({ default: null, runs: [] }, [])).toEqual([])
  const rows = merge(
    {
      default: null,
      runs: [
        run('empty', 10, { stroke_count: 0 }),
        run('n', 10, {
          ...candidate,
          report: { score: null, verdict: 'insufficient_data', baseline: 'empty' },
        }),
      ],
    },
    [entry('physical', 10)],
  )
  expect(rows.map((r) => r.id)).toEqual(['empty', 'n', 'physical'])
  expect(rows[1].score).toBeNull()
  expect(rows[1].verdict).toBe('insufficient_data')
  expect(rows[0].detail).toContain('0 次动作')
})

it('separates sample coverage from machine grading and matches papers in either order', () => {
  const { rows } = archive()
  const allowed: Record<string, string> = {
    'b/b2': 'behavior',
    'p/p2': 'diff',
    'm/p': 'mirror',
    'm/p2': 'mirror',
    'h/h2': 'samples',
  }
  for (const a of rows) {
    for (const b of rows) {
      const key = [a.id, b.id].sort().join('/')
      expect(pair(a, b), key).toBe(allowed[key])
    }
  }
})

it('rejects incomplete and mismatched papers but permits same-kind experimental comparisons', () => {
  const { byId } = archive()
  const unknown: Row = { ...byId('p'), id: 'missing', entry: undefined }
  const mismatch = merge({ runs: [], default: null }, [
    entry('other', 5, { exam_id: 'standard_physical' }),
  ])[0]
  expect(mismatch.title).toBe(byId('p').title)
  for (const r of [byId('m'), byId('p')]) {
    expect(pair(unknown, r)).toBeUndefined()
    expect(pair(r, mismatch)).toBeUndefined()
  }
  expect(pair(byId('m'), { ...byId('m'), id: 'm2' })).toBe('diff')
  expect(pair(byId('o'), { ...byId('o'), id: 'o2' })).toBe('audit')
})

it('directs unfinished runs to the correct next step and opens saved reports with their reference', () => {
  const { byId } = archive()
  expect(action(byId('h'))).toBe('查看样本')
  expect(action(byId('h2'))).toBe('查看样本')
  expect(action(byId('s'))).toBe('查看样本')
  expect(action(byId('b2'))).toBe('分析')
  expect(action(byId('b'))).toBe('查看报告')
  show(byId('b'), 'library')
  const route = readRoute(location.hash)
  expect(route.view).toBe('report')
  expect(route.section).toBe('library')
  expect(Object.fromEntries(route.args)).toMatchObject({
    candidate: 'b',
    baseline: 'h',
    from: 'library',
  })
  show(byId('b2'), 'home')
  expect(readRoute(location.hash).view).toBe('analyze')
  show(byId('h'), 'library')
  expect(readRoute(location.hash).args.get('compare')).toBe('samples')
  show(byId('p'), 'library')
  expect(readRoute(location.hash).args.get('rid')).toBe('p')
  show(byId('s'), 'home')
  expect(readRoute(location.hash).args.get('candidate')).toBe('s')
})
