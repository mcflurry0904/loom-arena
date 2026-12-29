import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App } from 'antd'
import Lessons from './Lessons'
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
})

describe('本机诊断', () => {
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
