import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { afterEach, expect, it, vi } from 'vitest'
import type { Entry, Run } from '../api/types'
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

function mount(hash: string, child: ReactNode, entries: Entry[], runs: Run[] = []) {
  history.replaceState(null, '', hash)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addListener() {}, removeListener() {} }))
  // Ant Design measures scrollbar pseudo-elements, which jsdom doesn't implement.
  const style = window.getComputedStyle
  vi.spyOn(window, 'getComputedStyle').mockImplementation((el) => style(el))
  const client = new QueryClient({ defaultOptions: { queries: { enabled: false, retry: false } } })
  client.setQueryData(['archive'], entries)
  client.setQueryData(['library'], { runs })
  const fetch = vi.fn().mockImplementation(async () => Response.json({ id: 'job' }))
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

it('requires explicit confirmation before deleting a snapshot, using its own endpoint', async () => {
  const fetch = mount('#library', <Archive />, [hand])
  fireEvent.click(screen.getByRole('button', { name: '管理 人手挑战' }))
  fireEvent.click(await screen.findByText('删除考卷'))
  expect(screen.queryByText('修改备注名')).toBeNull()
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
  expect(location.hash).toBe('#guide?task=pk&human=hand')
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
    Object.defineProperty(frame, 'contentDocument', {
      value: {
        URL: frame.getAttribute('src'),
        body: { innerText: '摘要' },
        querySelector: () => ok,
      },
    })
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
