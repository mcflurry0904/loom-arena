import { createElement, type PropsWithChildren } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, renderHook } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { client, params, resultPath } from './client'
import { problem } from './http'
import { useAction } from './hooks'
import type { PhysicalStart, Start } from './types'

const displayError = vi.hoisted(() => vi.fn())
vi.mock('antd', () => ({ App: { useApp: () => ({ message: { error: displayError } }) } }))

function mockApi() {
  const fetch = vi
    .fn<typeof window.fetch>()
    .mockImplementation(async () => Response.json({ ok: true }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

it('escapes query parameters separately from path segments and omits empty filters', () => {
  expect(params({ run_id: 'A+B & 2', id: '', kind: undefined })).toBe('?run_id=A%2BB+%26+2')
  expect(params({})).toBe('')
  expect(resultPath('slot/1#2')).toBe('/api/v1/console/exam-results/slot%2F1%232.html')
  expect(resultPath('a b', 'json')).toBe('/api/v1/console/exam-results/a%20b.json')
})

it('forwards cancellation and disables caching for live state, lists and polling', async () => {
  const fetch = mockApi()
  const controller = new AbortController()
  const signal = controller.signal
  await Promise.all([
    client.settings(signal),
    client.environment(signal),
    client.library(signal),
    client.archive(signal),
    client.exams(signal),
    client.phones(signal),
    client.job(signal),
    client.activity('a?b=2 & 3', signal),
  ])
  const paths = [
    'settings',
    'environment',
    'library',
    'exam-results',
    'exams',
    'phones',
    'jobs',
    'activity?run_id=a%3Fb%3D2+%26+3',
  ]
  expect(fetch.mock.calls.map(([url]) => url)).toEqual(
    paths.map((path) => '/api/v1/console/' + path),
  )
  for (const [, options] of fetch.mock.calls) {
    expect(options?.cache).toBe('no-store')
    expect(options?.signal).toBe(signal)
  }
  fetch.mockImplementationOnce(
    (_url, options) =>
      new Promise((_resolve, reject) => {
        options?.signal?.addEventListener('abort', () => reject(options.signal?.reason))
      }),
  )
  const job = client.job(signal)
  controller.abort()
  await expect(job).rejects.toMatchObject({ name: 'AbortError' })
})

it('keeps creation, remote control, archive edits and starts on their original API contracts', async () => {
  const fetch = mockApi()
  const capture: Start = {
    mode: 'capture',
    baseline: 'h',
    exam_id: 'matrix_anti_mutex',
    duration: 60,
    weaver_port: 8791,
  }
  const physical: PhysicalStart = { mode: 'human_mirror', exam: 'quick_check', slot_id: 'phone_01' }
  await client.create('午休 & 晚间')
  await client.switchPhone('A/3', 'swipe', 'h')
  await client.switchPhone('A/3', 'puppet')
  await client.edit('h#1', { name: '补录', make_default: true })
  await client.remove('h#2')
  await client.removeExam('audit#3')
  await client.start(capture)
  await client.physical(physical)
  await client.audit()
  await client.stop('j?1')
  const sent = fetch.mock.calls.map(([url, init]) => {
    expect(init?.headers).toMatchObject({ 'Content-Type': 'application/json' })
    return [url, init?.method, init?.body ? JSON.parse(String(init.body)) : undefined]
  })
  expect(sent).toEqual([
    [
      '/api/v1/runs',
      'POST',
      { name: '午休 & 晚间', role: 'human_baseline', baseline_source: 'recorded_human' },
    ],
    ['/api/v1/console/phones/A%2F3/switch', 'POST', { mode: 'swipe', run_id: 'h' }],
    ['/api/v1/console/phones/A%2F3/switch', 'POST', { mode: 'puppet' }],
    ['/api/v1/console/runs/h%231', 'PATCH', { name: '补录', make_default: true }],
    ['/api/v1/console/runs/h%232', 'DELETE', undefined],
    ['/api/v1/console/exam-results/audit%233', 'DELETE', undefined],
    ['/api/v1/console/jobs', 'POST', capture],
    ['/api/v1/console/physical', 'POST', physical],
    ['/api/v1/console/self-audit', 'POST', undefined],
    ['/api/v1/console/jobs/j%3F1/stop', 'POST', undefined],
  ])
})

it.each([
  [400, 'Bad Request', '请求参数有误'],
  [400, '请选择当前电脑的局域网地址和真人卷。', '局域网地址'],
  [403, 'forbidden', '127.0.0.1'],
  [404, 'missing', '未找到记录'],
  [409, '终端已断开', '终端已断开'],
  [409, 'conflict', '当前状态'],
  [422, [{ msg: 'validation' }], '数字范围'],
  [503, null, '暂时不可用'],
] as const)('explains %i errors and never resubmits the command', async (status, detail, hint) => {
  const fetch = mockApi()
  fetch.mockResolvedValueOnce(
    detail ? Response.json({ detail }, { status }) : new Response('offline', { status }),
  )
  await expect(client.audit()).rejects.toThrow(hint)
  expect(fetch).toHaveBeenCalledOnce()
})

it('also disables mutation retries in React Query when a physical request loses its response', async () => {
  const fetch = mockApi()
  const lost = new TypeError('network unavailable')
  fetch.mockRejectedValue(lost)
  const clientCache = new QueryClient({
    defaultOptions: { mutations: { retry: 2, retryDelay: 0 } },
  })
  const wrapper = ({ children }: PropsWithChildren) =>
    createElement(QueryClientProvider, { client: clientCache }, children)
  const hook = renderHook(() => useAction(client.physical), { wrapper })
  try {
    await act(async () => {
      await expect(
        hook.result.current.mutateAsync({
          mode: 'puppet_phone',
          exam: 'quick_check',
          slot_id: 'phone_01',
        }),
      ).rejects.toBe(lost)
    })
    expect(fetch).toHaveBeenCalledOnce()
    expect(displayError).toHaveBeenCalledWith(problem(lost))
    expect(problem(lost)).toContain('连接中断')
  } finally {
    hook.unmount()
    clientCache.clear()
  }
})
