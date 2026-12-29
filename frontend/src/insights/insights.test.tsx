import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App } from 'antd'
import Lessons, { Lab } from './Lessons'
import { Formula, textbook } from './Formula'
import { Trajectory } from './Charts'
import Report from './Report'
import { clampStep, experiments, format } from './experiments'
import { auditBucket, BehaviorReview } from './Diagnostics'
import { evidence, gateInfo } from './math'
import { equation, summary, type Behavior, type Physical } from './snapshot'

afterEach(cleanup)

const sample: Behavior = {
  candidate: { run_id: 'candidate', name: '本次测试' },
  baseline: { run_id: 'base', name: '对照' },
  provenance: 'probe_or_synthetic_ref',
  banner: '内部联调参考',
  counts: { slots: 2, strokes: 100 },
  total_score: 45,
  verdict: 'WARN',
  weights: { l1_micro: 0.5, l2_session: 0.5 },
  health: { valid_swipes: 10, ml_missing: 10, gaps: ['参考卷还缺 10 条有效滑动'] },
  hints: [],
  charts: { candidate: { lanes: { phone_01: [[12, 212]], phone_02: [[212, 450]] } } },
  layers: {
    l1_micro: { score: 60, status: 'ok', risks: { smoothness: 60 }, metrics: {} },
    l2_session: { score: 30, status: 'ok', risks: { cadence: 30 }, metrics: { iai_cv: 0.25 } },
    l3_matrix: { score: null, status: 'not_applicable', risks: {}, metrics: {} },
    ensemble_ml: { score: null, status: 'insufficient_data', risks: {}, metrics: {} },
  },
  attribution: { 'l1_micro.smoothness': 30, 'l2_session.cadence': 15 },
  drift: { ldlj: { baseline: 2, candidate: 3, ks_d: 0.5, wasserstein_norm: 0, score: 27.5 } },
}

const replay: Physical = {
  run_id: 'trial',
  suite_name: 'standard',
  mode: 'offline_replay',
  overall_status: 'FAIL',
  summary: { title: '体能示例' },
  provenance: 'probe_or_synthetic_ref',
  banner: '合成回放',
  patch_yaml: '',
  checks: [
    {
      module: 'touch_health',
      status: 'N/A',
      metric: 'contact_area_cv',
      unit: '',
      value: null,
      threshold: '≤ 0.35',
    },
    {
      module: 'grid_accuracy',
      status: 'FAIL',
      metric: 'max_mm',
      unit: 'mm',
      value: 3,
      threshold: '≤ 2.5',
    },
    {
      module: 'touch_health',
      status: 'PASS',
      metric: 'samples',
      unit: '',
      value: 1,
      threshold: '≥ 1',
    },
  ],
  recommendations: [],
  slots: { phone_01: { screen_resolution: [390, 844] } },
  actions: [
    {
      group: 1,
      trace_id: 'trace',
      label: '中心',
      status: 'completed',
      metrics: { error_px: 45 },
      anomalies: [],
      l1_intent: { phone_id: 'phone_01', pixel_xy: [195, 422] },
      l2_projected_px: [[195, 422]],
      l4_strokes: [
        {
          events: [
            { x_px: 240, y_px: 422, t_host_ms: 12 },
            { x_px: 240, y_px: 422, t_host_ms: 97 },
          ],
        },
      ],
    },
  ],
}

describe('教材实验', () => {
  it('14 项实验在起点、端点和全量步长内均有有限结果', () => {
    expect(experiments).toHaveLength(14)
    for (const exp of experiments) {
      expect(clampStep(exp, -0.5)).toBe(exp.min)
      expect(clampStep(exp, 1.5)).toBe(exp.max)
      expect(Number.isFinite(exp.predict(exp.start))).toBe(true)
      for (let i = 0; i <= 100; i++)
        expect(Number.isFinite(exp.predict(clampStep(exp, i / 100)))).toBe(true)
    }
    expect(experiments[6].predict(40)).toBe(39)
    expect(experiments[8].predict(60)).toBe(47.5)
    expect(experiments[11].predict(0)).toBe(2)
    expect(format(null)).toBe('—')
    expect(format(0.000001)).toBe('1.00e-6')
  })
  it('可切课、键盘微调与重置，公式继续取自本机教材', () => {
    render(<Lessons />)
    expect(screen.getByTitle('考官公式课教材').getAttribute('src')).toBe('/api/v1/console/lessons')
    fireEvent.click(screen.getByRole('button', { name: /跨键打字/ }))
    expect(screen.getByRole('status').textContent).toBe('2')
    fireEvent.keyDown(screen.getByRole('slider'), { key: 'ArrowRight', keyCode: 39 })
    expect(screen.getByRole('status').textContent).not.toBe('2')
    fireEvent.click(screen.getByText('重置'))
    expect(screen.getByRole('status').textContent).toBe('2')
    fireEvent.click(screen.getByText('下一课'))
    expect(screen.getByRole('heading', { name: '固定节拍' })).toBeTruthy()
  })
  it('小数步长不会因浮点误差漏掉曲线的最右端', () => {
    const exp = { ...experiments[1], max: 0.3, start: 0.1, step: 0.1 }
    const { container } = render(<Lab exp={exp} />)
    const data = container.querySelector('polyline')!.getAttribute('points')!.split(' ')
    expect(data).toHaveLength(4)
    expect(data.at(-1)).toMatch(/^374,/)
  })
  it('报告同时展开多节只读一次教材，各显示本节的 MathML 和 SVG', async () => {
    const response = new Response(`<style>svg{display:block}</style><main>
      <section id="lesson0"><h2>滑动</h2><math><mi>x</mi></math></section>
      <section id="lesson1"><h2>微颤</h2><svg><path /></svg></section></main>`)
    const get = vi.fn().mockResolvedValue(response)
    vi.stubGlobal('fetch', get)
    const client = new QueryClient()
    const renderChapters = (chapters: number[]) => (
      <QueryClientProvider client={client}>
        {chapters.map((chapter) => (
          <Formula key={chapter} chapter={chapter} />
        ))}
      </QueryClientProvider>
    )
    const { container, rerender } = render(renderChapters([0, 1]))
    const excerpts = () =>
      [...container.querySelectorAll('.ins-formula')].map((el) => el.shadowRoot!)
    await waitFor(() => expect(excerpts()).toHaveLength(2))
    expect(excerpts()[0].querySelector('math')).toBeTruthy()
    expect(excerpts()[0].querySelector('svg')).toBeNull()
    expect(excerpts()[1].querySelector('svg')).toBeTruthy()
    expect(container.querySelector('iframe')).toBeNull()
    rerender(renderChapters([]))
    rerender(renderChapters([1, 7]))
    expect(excerpts()[0].querySelector('h2')?.textContent).toBe('微颤')
    expect(screen.getByRole('link').getAttribute('href')).toBe(textbook + '#lesson7')
    expect(get).toHaveBeenCalledOnce()
    expect(get.mock.calls[0][0]).toBe(textbook)
    client.clear()
  })
})

describe('本机诊断', () => {
  it('旧报告缺失样本覆盖与来源、判定未知时保留实测分并提醒复核', async () => {
    const old = { ...sample, health: undefined, banner: undefined }
    expect(JSON.parse(summary(old)).缺项).toEqual(['历史快照未记录样本覆盖情况'])
    const get = vi
      .fn()
      .mockResolvedValue({ ok: true, json: async () => ({ ...old, verdict: 'constructor' }) })
    vi.stubGlobal('fetch', get)
    const provider = new QueryClient()
    render(
      <QueryClientProvider client={provider}>
        <App>
          <Report
            id="trial"
            kind="behavior"
            htmlUrl="/test.html"
            onRecord={vi.fn()}
            onCompare={vi.fn()}
            compareLabel="和上一次对比"
          />
        </App>
      </QueryClientProvider>,
    )
    expect(await screen.findByText(/未知判定.*constructor/)).toBeTruthy()
    expect(screen.getByText('和上一次对比')).toBeTruthy()
    expect(screen.getByText(/旧报告未记录样本覆盖情况/)).toBeTruthy()
    expect(screen.getByText(/旧报告没有记录采集来源/)).toBeTruthy()
    expect(screen.getByText('45 / 100')).toBeTruthy()
    provider.clear()
  })
  it('槽位缺失时保留读数，断触留下的单点也有标记', () => {
    const { rerender } = render(<Trajectory report={{ ...replay, slots: {} }} />)
    expect(screen.getByText(/无法还原轨迹/)).toBeTruthy()
    expect(screen.getByText('45 px')).toBeTruthy()
    const action = replay.actions[0]
    const actions = [
      {
        ...action,
        l4_strokes: [
          ...action.l4_strokes,
          { events: [{ x_px: 72, y_px: 120, t_host_ms: 200 }] },
          { events: [] },
        ],
      },
    ]
    rerender(<Trajectory report={{ ...replay, actions }} />)
    const svg = screen.getByRole('img', { name: '意图、规划和触控轨迹' })
    expect(svg.querySelectorAll('polyline[stroke-linecap="round"]')).toHaveLength(2)
    expect(svg.querySelectorAll('circle[cx="72"][cy="120"]')).toHaveLength(2)
    expect(svg.querySelectorAll('circle title')).toHaveLength(4)
  })
  it('保留原分与缺项，结构化摘要排除图表和原始触控', () => {
    expect(equation(sample)).toBe('60 × 0.5 + 30 × 0.5 ≈ 45')
    expect(equation({ ...sample, weights: {}, total_score: null })).toContain('不足')
    expect(evidence(sample, 'l1_micro', 'smoothness')[0]).toContain('27.5')
    expect(gateInfo('max_mm')).toEqual(gateInfo('max_px'))
    expect(JSON.parse(summary(sample)).暴露风险分).toBe(45)
    expect(summary(sample)).not.toContain('phone_01')
    expect(summary(replay)).not.toContain('t_host_ms')
    expect(auditBucket({ name: 'a', fault: false, verdict: 'WARN', evidence: {} })).toBe(
      'inconclusive',
    )
    expect(auditBucket({ name: 'b', fault: true, verdict: 'WARN', evidence: {} })).toBe('fn')
  })
  it('点击风险查看实测值，切换层与聚焦槽位不会改分', () => {
    const onRecord = vi.fn()
    render(<BehaviorReview s={sample} onRecord={onRecord} />)
    fireEvent.click(screen.getByText('平滑度与微颤'))
    expect(screen.getByText(/滑动平滑度.*27.5/)).toBeTruthy()
    fireEvent.click(screen.getByText('会话节奏'))
    fireEvent.click(screen.getByText('操作节拍'))
    expect(screen.getByText('间隔变异系数 0.25')).toBeTruthy()
    fireEvent.click(screen.getByText('phone_01'))
    expect(screen.getByText('phone_01').getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByText('补录真人标准卷'))
    expect(onRecord).toHaveBeenCalledOnce()
    expect(screen.getByText('45 / 100')).toBeTruthy()
  })
  it('实际加载快照、筛选缺测和失败，能切回原报告并下载', async () => {
    const get = vi.fn().mockResolvedValue({ ok: true, json: async () => replay })
    vi.stubGlobal('fetch', get)
    const provider = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={provider}>
        <App>
          <Report
            id="trial"
            kind="physical"
            htmlUrl="/test.html"
            onRecord={vi.fn()}
            onCompare={vi.fn()}
          />
        </App>
      </QueryClientProvider>,
    )
    fireEvent.click(await screen.findByText('只查异常与缺测'))
    expect(get.mock.calls[0][0]).toBe('/api/v1/console/exam-results/trial.json')
    expect(screen.queryByText('完成动作数')).toBeNull()
    expect(screen.getByText('接触面积波动')).toBeTruthy()
    fireEvent.click(screen.getByText('最远落点误差'))
    expect(screen.getByText('max ‖L4 − L2‖')).toBeTruthy()
    fireEvent.click(screen.getByText('原始报告'))
    expect(document.querySelector('iframe[title="原始报告"]')?.getAttribute('src')).toBe(
      '/test.html',
    )
    expect(screen.getByText('下载离线报告').closest('a')?.getAttribute('href')).toBe(
      '/test.html?download=true',
    )
    provider.clear()
  })
})
