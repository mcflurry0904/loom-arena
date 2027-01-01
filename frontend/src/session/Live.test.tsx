import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { Prompt, Feedback } from '../api/types'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from '@testing-library/react'
import { metrics, TaskStatus } from './Live'
import { Slots } from './Slots'

afterEach(cleanup)
it('counts only answered questions against their original slot', () => {
  const step: Prompt = {
    type: 'step_prompt',
    step: 1,
    trace: 'first',
    label: '中心',
    exam: 'quick_check',
    total: 9,
    screen: [390, 844],
    intent: { phone_id: 'A' },
  }
  const reply: Feedback = {
    type: 'step_feedback',
    step: 1,
    trace: 'first',
    total: 9,
    status: 'PASS',
    anomalies: [],
    error_px: 0,
    dwell_error_ms: 2,
    frechet_px: null,
  }
  const next = { ...step, step: 2, trace: 'second', intent: { phone_id: 'B' } }
  const m = metrics({ mode: 'physical', current: next, events: [step, reply, next] }, 8)
  expect(m.slots).toEqual({ A: 1, B: 0 })
  expect(m.results).toEqual([reply])
  expect(m.percent).toBe(11)
})
it('uses elapsed time for capture, action counts for probes and two runs for demos', () => {
  expect(metrics({ mode: 'capture', duration: 60, elapsed: 17, slots: { A: 82 } }, 2).percent).toBe(
    28,
  )
  expect(metrics({ mode: 'gateway', target: 20, slots: { A: 10, B: 20 } }, 2).percent).toBe(75)
  expect(metrics({ mode: 'demo', previous: 'old' }, 1).percent).toBe(50)
  expect(metrics({ mode: 'capture', duration: 30, elapsed: 32 }, 0).percent).toBe(100)
})
it('keeps the selected phone in focus while new samples arrive and clears it on demand', async () => {
  const user = userEvent.setup()
  const { rerender } = render(<Slots slots={{ A: 0, B: 0 }} />)
  const slot = screen.getByTitle('A · 0 次动作')
  await user.click(slot)
  expect(slot.getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByText(/0\.0%/)).toBeTruthy()
  rerender(<Slots slots={{ A: 3, B: 1 }} />)
  expect(screen.getByText(/75\.0%/)).toBeTruthy()
  await user.click(screen.getByText('取消聚焦'))
  expect(slot.getAttribute('aria-pressed')).toBe('false')
  expect(screen.queryByText(/75\.0%/)).toBeNull()
})
it.each(['demo', 'self-audit', 'analyze', 'diff', 'gateway', 'capture', 'physical'] as const)(
  'keeps %s grading animated, with a timer and no frozen devices',
  (mode) => {
    vi.useFakeTimers()
    try {
      render(
        <QueryClientProvider client={new QueryClient()}>
          <TaskStatus
            job={{
              id: 'task',
              mode,
              phase: 'grading',
              detail: '正在检验 (2/2)',
              total_elapsed: 2,
              slots: { A: 80 },
            }}
            slotCount={1}
          />
        </QueryClientProvider>,
      )
      expect(screen.getByText('正在检验 (2/2)')).toBeTruthy()
      expect(screen.getByText('已用 2.0 秒')).toBeTruthy()
      act(() => {
        vi.advanceTimersByTime(1200)
      })
      expect(screen.getByText('已用 3.2 秒')).toBeTruthy()
      expect(document.querySelector('.busy-track')).toBeTruthy()
      expect(document.querySelector('.slot-grid')).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  },
)
