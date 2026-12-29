import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { Boundary } from '../Boundary'
import { go, readRoute } from '../navigation'
import Guided from './Guided'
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

it('carries the original wizard through progress, report and comparison without nesting hashes', () => {
  const route = 'guide?task=test&baseline=B&kind=behavior&step=check'
  history.replaceState(null, '', '#' + route)
  go('progress', { id: 'job' })
  go('report', { candidate: 'cand', baseline: 'B' })
  go('diff', { candidate: 'cand', compare: 'behavior' })
  const parsed = readRoute(location.hash)
  expect(parsed.desk).toBe(route)
  expect(parsed.section).toBe('home')
  expect(readRoute('#record?from=lessons').section).toBe('lessons')
  expect(readRoute('#report?back=https://other').desk).toBe('')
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

function mount(hash: string) {
  history.replaceState(null, '', hash)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addListener() {}, removeListener() {} }))
  const cache = new QueryClient({ defaultOptions: { queries: { enabled: false, retry: false } } })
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
    library: { default: 'other', runs: [{ ...ref, run_id: 'other', name: '上次默认' }, ref] },
    archive: [],
    phones: [],
    settings: { slots: ['A'], actions: 16 },
    environment: { gateway: 'offline', stage: [] },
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
    return Response.json({ id: 'job1', phase: 'preparing' })
  })
  vi.stubGlobal('fetch', fetch)
  render(
    <QueryClientProvider client={cache}>
      <Guided />
    </QueryClientProvider>,
  )
  return fetch
}

it('keeps task entry readable without presenting exams or dispatching actions', () => {
  const fetch = mount('#home')
  expect(screen.getByText('你这次想做什么？')).toBeTruthy()
  expect(document.querySelectorAll('[data-task]')).toHaveLength(4)
  expect(document.querySelectorAll('[data-exam]')).toHaveLength(0)
  expect(fetch).not.toHaveBeenCalled()
})

it('retains the exact supplied baseline through an explicit sample-gap decision and a local launch', async () => {
  const fetch = mount('#guide?task=test&kind=behavior&baseline=fresh')
  const next = screen.getByRole('button', { name: /下一步/ }) as HTMLButtonElement
  expect(next.disabled).toBe(true)
  expect(screen.getByText(/综合模型还差 16 条/)).toBeTruthy()
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(next)
  fireEvent.click(await screen.findByText('没有舞台？切换到离线模拟'))
  fireEvent.click(screen.getByText('开始仿人考'))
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
})
