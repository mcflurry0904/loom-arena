import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { Boundary } from '../Boundary'
import { go, readRoute } from '../navigation'
import Guided, { previousMachine } from './Guided'
import { indicator, missing } from './readiness'

afterEach(() => {
  cleanup()
  history.replaceState(null, '', '/')
})

it('distinguishes a connected phone, a verified hardware rack, and a virtual pair', () => {
  expect(indicator(undefined, 1).connected).toBe(true)
  expect(indicator({ gateway: 'offline', stage: [] }, 0).connected).toBe(false)
  expect(indicator({ gateway: 'nonvirtual', stage: [] }, 0).connected).toBe(false)
  expect(indicator({ gateway: 'nonvirtual', stage: [], hardware_ready: true }, 0).connected).toBe(
    true,
  )
  expect(indicator({ gateway: 'ready', stage: ['A'] }, 0).connected).toBe(true)
  expect(indicator({ gateway: 'busy', stage: ['A'] }, 0).connected).toBe(false)
})

it('keeps passive capture independent of virtual probe slots and active driver checks', () => {
  const busy = { gateway: 'busy' as const, stage: ['A'] }
  expect(missing('capture', busy, ['A', 'B'])).toEqual([])
  expect(missing('gateway', busy, ['A', 'B'])).toHaveLength(2)
  expect(missing('virtual_stage', { ...busy, gateway: 'ready' }, ['A'])).toEqual([])
  expect(missing('puppet_phone', { gateway: 'nonvirtual', stage: [] }, [])).toHaveLength(1)
  expect(missing('human_mirror', undefined, [])).toEqual([])
  expect(missing('sim_local', undefined, [])).toEqual([])
})

it('preserves the submitted assessment across report, formula and comparison links', () => {
  const route = 'home?baseline=B&candidate=cand'
  history.replaceState(null, '', '#' + route)
  go('report', { candidate: 'cand', baseline: 'B' })
  const report = location.hash
  go('lessons', { chapter: '2' })
  expect(readRoute(location.hash).args.get('returnTo')).toBe(report.slice(1))
  history.replaceState(null, '', report)
  go('diff', { candidate: 'cand', compare: 'behavior' })
  const parsed = readRoute(location.hash)
  expect(parsed.desk).toBe(route)
  expect(parsed.section).toBe('home')
  expect(readRoute('#record?from=lessons').section).toBe('home')
  expect(readRoute('#report?back=https://other').desk).toBe('')
  history.replaceState(null, '', '#library?tab=dev')
  go('progress', { id: 'job' })
  go('report', { candidate: 'C' })
  expect(readRoute(location.hash).desk).toBe('library?tab=dev')
})

it('keeps a broken view contained and lets the user retry or return', () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  function injected(event: ErrorEvent) {
    if (event.error?.message === 'legacy snapshot') event.preventDefault()
  }
  let broken = true
  const back = vi.fn()
  function Broken(): ReactNode {
    if (broken) throw Error('legacy snapshot')
    return <p>页面已恢复</p>
  }
  window.addEventListener('error', injected)
  try {
    render(
      <Boundary onBack={back}>
        <Broken />
      </Boundary>,
    )
  } finally {
    window.removeEventListener('error', injected)
  }
  fireEvent.click(screen.getByText('返回上一页'))
  expect(back).toHaveBeenCalledOnce()
  broken = false
  fireEvent.click(screen.getByText('重试显示'))
  expect(screen.getByText('页面已恢复')).toBeTruthy()
})

function mount(hash: string, stage: string[] = [], phase?: 'grading' | 'done') {
  history.replaceState(null, '', hash)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addListener() {}, removeListener() {} }))
  const cache = new QueryClient({ defaultOptions: { queries: { enabled: false, retry: false } } })
  if (phase)
    cache.setQueryData(['job'], {
      id: 'active',
      mode: 'capture',
      phase,
      baseline: 'fresh',
      candidate: 'machine',
    })
  const ref = {
    role: 'human_baseline',
    baseline_source: 'recorded_human',
    stroke_count: 5,
    created_at_ms: 100,
    run_id: 'fresh',
    name: '刚录的卷',
  }
  for (const [key, value] of Object.entries({
    exams: [
      {
        id: 'feed_scroll_audit',
        kind: 'behavioral',
        title: '刷屏',
        seconds: 180,
        steps: [],
        focus: [],
      },
    ],
    library: {
      default: 'fresh',
      runs: [
        { ...ref, run_id: 'other', name: '合成参考', baseline_source: 'synthetic_reference' },
        ref,
      ],
    },
    archive: [],
    phones: [],
    settings: { slots: ['A'], actions: 16 },
    environment: { gateway: 'offline', stage },
  }))
    cache.setQueryData([key], value)
  cache.setQueryData(['activity', 'fresh'], {
    ended: true,
    online: 0,
    slots: { A: 5 },
    valid_swipes: 4,
  })
  const fetch = vi.fn(async (url: string) => {
    if (url.includes('/activity')) return Response.json(cache.getQueryData(['activity', 'fresh']))
    return Response.json({ id: 'job1', phase: 'preparing', mode: 'capture', baseline: 'fresh' })
  })
  vi.stubGlobal('fetch', fetch)
  render(
    <QueryClientProvider client={cache}>
      <Guided />
    </QueryClientProvider>,
  )
  return fetch
}

it('starts with just the selected human answer and shows its shortfall', () => {
  const fetch = mount('#home')
  expect(screen.getByText(/你的操作是标准答案/)).toBeTruthy()
  expect(screen.getByRole('heading', { name: '刚录的卷' })).toBeTruthy()
  expect(screen.getByText(/还差 16 条/)).toBeTruthy()
  expect(screen.getByText('手机扫码补录')).toBeTruthy()
  expect(screen.queryByText(/合成参考|人手|模拟|自检|硬件/)).toBeNull()
  expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/api/v1/console/activity?run_id=fresh'])
})

it('blocks unconfirmed short samples and never offers simulated data on a disconnected stage', async () => {
  mount('#home?step=machine&baseline=fresh')
  expect(screen.queryByText(/旁路记录/)).toBeNull()
  fireEvent.click(screen.getByText(/先测已有项目/))
  await screen.findByText(/请在本机启动 3D 舞台/)
  expect(document.querySelector<HTMLButtonElement>('#behavior-start')?.disabled).toBe(true)
  expect(document.querySelector('.workflow')?.getAttribute('data-step')).toBe('2')
  expect(screen.queryByText(/离线模拟/)).toBeNull()
  fireEvent.click(screen.getByText(/上一步，换答卷/))
  await screen.findByText(/先测已有项目/)
  expect(document.querySelector('.workflow')?.getAttribute('data-step')).toBe('1')
})

it('keeps the human answer through launch and displays the actual running phase inline', async () => {
  const fetch = mount('#home?baseline=fresh', ['A'])
  fireEvent.click(screen.getByText(/先测已有项目/))
  fireEvent.click(await screen.findByText('旁路记录正在运行的 Weaver'))
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/console/jobs',
      expect.objectContaining({
        body: expect.stringContaining('"baseline":"fresh"'),
        method: 'POST',
      }),
    ),
  )
  expect(fetch.mock.calls.filter(([url]) => url.includes('/jobs'))).toHaveLength(1)
  await screen.findByText('正在准备')
  expect(readRoute(location.hash).args.get('job')).toBe('job1')
  expect(screen.queryByRole('dialog')).toBeNull()
})
it('rejoins grading on the home page without reopening the recording controls', async () => {
  mount('#home', [], 'grading')
  await screen.findByText('考官阅卷中')
  await waitFor(() => expect(readRoute(location.hash).args.get('job')).toBe('active'))
  expect(document.querySelector('.workflow')?.getAttribute('data-step')).toBe('3')
  expect(screen.queryByText('手机扫码补录')).toBeNull()
})

it('offers recovery instead of a permanent spinner for a deleted result', async () => {
  mount('#home?job=active', [], 'done')
  await screen.findByText(/请检查是否已删除/)
  expect(screen.queryByLabelText('任务进行中')).toBeNull()
  fireEvent.click(screen.getByText('重新选择答卷'))
  await screen.findByText('手机扫码补录')
})

it('only compares previously collected nonempty machine answers with their own source group', () => {
  const row = {
    role: 'loom_candidate' as const,
    name: '',
    baseline_source: 'gateway_probe',
    run_id: 'a',
    created_at_ms: 1,
    online: false,
    stroke_count: 42,
  }
  expect(
    previousMachine(
      [
        row,
        { ...row, created_at_ms: 3, run_id: 'c' },
        { ...row, created_at_ms: 2, baseline_source: 'sim_probe', run_id: 'b' },
      ],
      'c',
    ),
  ).toBe('a')
})
