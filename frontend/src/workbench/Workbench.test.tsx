import { afterEach, expect, it, vi } from 'vitest'
import { fireEvent, cleanup, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Hardware from './Hardware'

afterEach(() => {
  cleanup()
  history.replaceState(null, '', '/')
})

function mount(hardware = true) {
  history.replaceState(null, '', '#hardware')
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
    environment: !hardware
      ? { gateway: 'ready', stage: ['slot1'] }
      : { gateway: 'nonvirtual', hardware_ready: true, stage: [] },
    library: { runs: [] },
    archive: [],
    exams,
    phones: [{ slot_id: 'slot1', mode: 'puppet', rtt_ms: 2 }],
  }))
    client.setQueryData([k], v)
  render(
    <QueryClientProvider client={client}>
      <Hardware />
    </QueryClientProvider>,
  )
  return screen.getByRole('button', { name: /开始校准/ }) as HTMLButtonElement
}

it('chooses standard calibration on an idle virtual rack and hides all experiments', () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  const start = mount(false)
  expect(start.disabled).toBe(false)
  expect(screen.getByText('3D 虚拟舞台', { selector: 'span[title]' })).toBeTruthy()
  expect(screen.queryByText(/离线|挑战|人手/)).toBeNull()
  expect(screen.getByRole('heading', { name: '标准校准' })).toBeTruthy()
  expect(fetch).not.toHaveBeenCalled()
})
it('binds the hardware confirmation to the selected exam and phone', async () => {
  const start = mount()
  expect(start.disabled).toBe(true)
  const consent = screen.getByRole('checkbox') as HTMLInputElement
  fireEvent.click(consent)
  expect(start.disabled).toBe(false)
  fireEvent.click(screen.getByText('装机 30 秒速检'))
  await screen.findByText('quick_check')
  expect(consent.checked).toBe(false)
  expect(start.disabled).toBe(true)
})
