import { afterEach, expect, it, vi } from 'vitest'
import { fireEvent, cleanup, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Workbench from './Workbench'

afterEach(() => {
  cleanup()
  history.replaceState(null, '', '/')
})

function mount(mode: string) {
  history.replaceState(null, '', '#physical?mode=' + mode)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addListener() {}, removeListener() {} }))
  const client = new QueryClient({ defaultOptions: { queries: { enabled: false, retry: false } } })
  const exams = ['quick_check', 'standard_physical'].map((id) => ({
    id,
    kind: 'physical',
    title: id,
    steps: [],
    seconds: 30,
    focus: [],
    purpose: '检查执行偏差',
  }))
  for (const [k, v] of Object.entries({
    settings: { slots: ['slot1'], actions: 20 },
    environment: { gateway: 'nonvirtual', hardware_ready: true, stage: [] },
    library: { runs: [] },
    archive: [],
    exams,
    phones: [{ slot_id: 'slot1', mode: 'puppet', rtt_ms: 2 }],
  }))
    client.setQueryData([k], v)
  render(
    <QueryClientProvider client={client}>
      <Workbench />
    </QueryClientProvider>,
  )
  return screen.getByRole('button', { name: /开始体能考/ }) as HTMLButtonElement
}

it('preselects offline replay and previews the chosen paper without sending a command', () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  const start = mount('')
  expect(start.disabled).toBe(false)
  fireEvent.click(screen.getByText('全科体能'))
  expect(screen.getByText('standard_physical')).toBeTruthy()
  expect(fetch).not.toHaveBeenCalled()
})

it('binds the hardware confirmation to the selected exam and phone', () => {
  const start = mount('puppet_phone')
  expect(start.disabled).toBe(true)
  const consent = screen.getByRole('checkbox') as HTMLInputElement
  fireEvent.click(consent)
  expect(start.disabled).toBe(false)
  fireEvent.click(screen.getByText('全科体能'))
  expect(consent.checked).toBe(false)
  expect(start.disabled).toBe(true)
})
