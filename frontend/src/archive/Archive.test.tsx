import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { afterEach, expect, it, vi } from 'vitest'
import type { Entry, Job, Run } from '../api/types'
import { readRoute } from '../navigation'
import Archive from './Archive'
import Compare, { FileView } from './Compare'

afterEach(() => {
  cleanup()
  history.replaceState(null, '', '/')
})

const hand: Entry = {
  run_id: 'hand',
  title: '人手挑战',
  created: 1,
  exam_id: 'puppet_human_mirror',
  kind: 'human_mirror',
  mode: 'human_mirror',
  verdict: 'PASS',
  provenance: 'probe_or_synthetic_ref',
}

const human: Run = {
  role: 'human_baseline',
  run_id: 'me',
  name: '日常浏览',
  baseline_source: 'recorded_human',
  created_at_ms: 1,
  online: false,
  stroke_count: 27,
}
const fake: Run = {
  ...human,
  run_id: 'fake',
  name: '合成对照',
  baseline_source: 'synthetic_reference',
}
const live: Run = {
  ...human,
  role: 'loom_candidate',
  run_id: 'live',
  name: '机器记录',
  baseline_source: 'gateway_probe',
}

function mount(hash: string, child: ReactNode, entries: Entry[], runs: Run[] = [], job: Job = {}) {
  history.replaceState(null, '', hash)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addListener() {}, removeListener() {} }))
  // Ant Design measures scrollbar pseudo-elements, which jsdom doesn't implement.
  const style = window.getComputedStyle
  vi.spyOn(window, 'getComputedStyle').mockImplementation((el) => style(el))
  const client = new QueryClient({ defaultOptions: { queries: { enabled: false, retry: false } } })
  client.setQueryData(['archive'], entries)
  client.setQueryData(['library'], { runs })
  client.setQueryData(['job'], job)
  const fetch = vi
    .fn()
    .mockImplementation(async (url: string) =>
      Response.json(
        url.includes('/activity')
          ? { sessions: 2, valid_swipes: 17, slots: { phone_01: 27 } }
          : { id: 'job' },
      ),
    )
  vi.stubGlobal('fetch', fetch)
  render(
    <QueryClientProvider client={client}>
      <ConfigProvider theme={{ token: { motion: false } }}>
        <App>{child}</App>
      </ConfigProvider>
    </QueryClientProvider>,
  )
  return fetch
}

it('starts with the three real categories and isolates search and selection on tab switch', async () => {
  const fetch = mount(
    '#library',
    <Archive />,
    [
      hand,
      {
        ...hand,
        run_id: 'hw',
        kind: 'physical',
        mode: 'virtual_stage',
        exam_id: 'quick_check',
        title: '装机速检',
      },
    ],
    [human, fake, live],
  )
  expect(screen.getByText('日常浏览')).toBeTruthy()
  expect(screen.getByText('装机速检')).toBeTruthy()
  expect(screen.queryByText('人手挑战')).toBeNull()
  expect(screen.queryByText('合成对照')).toBeNull()
  fireEvent.click(screen.getByLabelText('选择 日常浏览'))
  expect((screen.getByLabelText('选择 机器记录') as HTMLInputElement).disabled).toBe(true)
  fireEvent.change(screen.getByLabelText('搜索档案'), { target: { value: '日常' } })
  expect(screen.queryByText('机器记录')).toBeNull()
  fireEvent.click(screen.getByText('开发记录'))
  expect(await screen.findByText('人手挑战')).toBeTruthy()
  expect(screen.getByText('合成对照')).toBeTruthy()
  expect(screen.queryByText('已选 1/2')).toBeNull()
  expect(screen.queryByText('日常浏览')).toBeNull()
  fireEvent.click(screen.getByLabelText('管理 合成对照'))
  expect(await screen.findByText('用于离线模拟')).toBeTruthy()
  expect(screen.queryByText('设为默认标准卷')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})

it('uses real recording data for samples and does not submit a human for grading', async () => {
  const fetch = mount(
    '#diff?compare=samples&candidate=me&previous=older',
    <Compare />,
    [],
    [human, { ...human, run_id: 'older', name: '上次录制' }],
  )
  await waitFor(() => expect(screen.getAllByText('17 / 20')).toHaveLength(2))
  expect(screen.getAllByText(/还差 3 条/)).toHaveLength(2)
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    '/api/v1/console/activity?run_id=older',
    '/api/v1/console/activity?run_id=me',
  ])
})

it('does not offer simulated answers for real machine comparisons', () => {
  const fetch = mount(
    '#diff?compare=behavior&candidate=live&previous=prior',
    <Compare />,
    [],
    [live, { ...live, run_id: 'prior' }, fake],
  )
  expect((screen.getByText('开始对比').closest('button') as HTMLButtonElement).disabled).toBe(true)
  expect(screen.queryByText(/合成对照/)).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})

it('permits setting only a recorded human as the default', async () => {
  const fetch = mount('#library', <Archive />, [], [human])
  fireEvent.click(screen.getByLabelText('管理 日常浏览'))
  fireEvent.click(await screen.findByText('设为默认标准卷'))
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/console/runs/me',
      expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ make_default: true }) }),
    ),
  )
})

it.each([
  [{ id: 'j', phase: 'grading' } as Job, false, '任务进行中'],
  [{} as Job, true, '录制中'],
] as const)('disables deletion while the run is protected', async (job, online, reason) => {
  const fetch = mount('#library', <Archive />, [], [{ ...human, online }], job)
  fireEvent.click(screen.getByLabelText('管理 日常浏览'))
  const item = await screen.findByText('删除考卷（' + reason + '）')
  expect(item.closest('[role="menuitem"]')?.getAttribute('aria-disabled')).toBe('true')
  fireEvent.click(item)
  expect(screen.queryByText('确认删除')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})

it('renames the archive label of an exam snapshot without posting a changed report', async () => {
  const fetch = mount('#library?tab=dev', <Archive />, [hand])
  fireEvent.click(screen.getByLabelText('管理 人手挑战'))
  fireEvent.click(await screen.findByText('修改备注名'))
  const input = await screen.findByLabelText('备注名')
  fireEvent.change(input, { target: { value: '  新备注  ' } })
  fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' })
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/console/exam-results/hand',
      expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ name: '新备注' }) }),
    ),
  )
})

it('requires explicit confirmation before deleting a snapshot, using its own endpoint', async () => {
  const fetch = mount('#library?tab=dev', <Archive />, [hand])
  fireEvent.click(screen.getByRole('button', { name: '管理 人手挑战' }))
  fireEvent.click(await screen.findByText('删除考卷'))
  expect(await screen.findByText(/其他报告中已保存的对照数据/)).toBeTruthy()
  expect(fetch).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: '确认删除' }))
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/console/exam-results/hand',
      expect.objectContaining({ method: 'DELETE' }),
    ),
  )
  expect(fetch).toHaveBeenCalledOnce()
})

it('keeps the human label and gives a machine handoff when only the human paper exists', () => {
  const fetch = mount('#diff?physical=hand&compare=mirror', <Compare />, [hand])
  expect(screen.getByText('人手与机器逐题对照')).toBeTruthy()
  expect(screen.queryByText('体能前后对比')).toBeNull()
  expect((screen.getByRole('button', { name: '生成机手对照' }) as HTMLButtonElement).disabled).toBe(
    true,
  )
  fireEvent.click(screen.getByText('让机器做这套题'))
  expect(readRoute(location.hash).view).toBe('mirror')
  expect(readRoute(location.hash).args.get('human')).toBe('hand')
  expect(fetch).not.toHaveBeenCalled()
})

it('uses the empty exam ID for the default unrestricted behavior comparison', async () => {
  const candidate: Run = {
    role: 'loom_candidate',
    run_id: 'one',
    name: '机器一',
    baseline_source: 'sim_probe',
    created_at_ms: 1,
    online: false,
    stroke_count: 3,
  }
  const fetch = mount(
    '#diff?compare=behavior&candidate=two&previous=one',
    <Compare />,
    [],
    [
      candidate,
      { ...candidate, run_id: 'two', name: '机器二' },
      {
        ...candidate,
        role: 'human_baseline',
        run_id: 'base',
        baseline_source: 'synthetic_reference',
      },
    ],
  )
  fireEvent.click(screen.getByText('开始对比'))
  await waitFor(() => expect(fetch).toHaveBeenCalledOnce())
  expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({
    mode: 'diff',
    baseline: 'base',
    previous: 'one',
    candidate: 'two',
    exam_id: '',
  })
})

it('resets iframe errors and copied text before the next report loads', () => {
  const view = render(<FileView url="/first" title="对照" />)
  const loaded = (ok: boolean) => {
    const frame = screen.getByTitle('对照')
    const doc = new DOMParser().parseFromString(
      ok ? '<main>摘要</main>' : '<p>404</p>',
      'text/html',
    )
    Object.defineProperty(doc, 'URL', { value: frame.getAttribute('src') })
    Object.defineProperty(frame, 'contentDocument', { value: doc })
    fireEvent.load(frame)
  }
  const disabled = () =>
    (screen.getByRole('button', { name: /复制诊断摘要/ }) as HTMLButtonElement).disabled
  loaded(false)
  expect(screen.getByText(/未找到可比记录/)).toBeTruthy()
  view.rerender(<FileView url="/second" title="对照" />)
  expect(screen.queryByText(/未找到可比记录/)).toBeNull()
  loaded(true)
  expect(disabled()).toBe(false)
  view.rerender(<FileView url="/third" title="对照" />)
  expect(disabled()).toBe(true)
})
