import { expect, it, vi } from 'vitest'
import mobile from '../../mobile/index.html?raw'
import puppet from '../../puppet/index.html?raw'
import { byId } from './dom'
import type { Feedback, Message, Prompt } from './protocol'
import { describe, guide, instruction, target } from './targets'

function render(template: string) {
  const page = new DOMParser().parseFromString(template, 'text/html')
  document.body.replaceChildren(...page.body.childNodes)
}

it('unlocks modes only after synchronization and keeps the slot editor functional offline', async () => {
  render(mobile)
  const navigate = vi.fn()
  let receive!: (message: Message) => void
  vi.doMock('./channel', () => ({
    navigate,
    currentSlot: () => 'phone_02',
    connect: (mode: string, notify: typeof receive) => {
      expect(mode).toBe('mobile')
      receive = notify
    },
  }))
  await import('./landing')
  const enter = byId<HTMLButtonElement>('puppet')
  expect(enter.disabled).toBe(true)
  receive({ type: 'sync_ready', slot_id: 'phone_02', rounds: 5, rtt_ms: 12.75 })
  expect(byId('rtt').textContent).toBe('12.8 ms')
  expect(document.querySelectorAll('.channel circle.complete')).toHaveLength(5)
  enter.click()
  expect(navigate).toHaveBeenCalledWith('puppet')
  receive({ type: 'offline', detail: '正在重连' })
  expect(enter.disabled).toBe(true)
  expect(byId('detail').textContent).toBe('正在重连')
  byId('change-slot').click()
  expect(byId('editor').hidden).toBe(false)
  byId('presets').querySelector('button')!.click()
  expect(byId<HTMLInputElement>('slot-input').value).toBe('phone_01')
  byId('editor').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
  expect(byId('editor').hidden).toBe(true)
  vi.doUnmock('./channel')
})

const prompt: Prompt = {
  type: 'step_prompt',
  mode: 'human_mirror',
  count: 1,
  trace: 'a',
  exam: '校验',
  module: 'swipe_fidelity',
  label: '滑动',
  screen: [1080, 2400],
  direction: '',
  step: 1,
  total: 2,
  intent: {
    type: 'swipe',
    phone_id: 'phone_01',
    start_px: [540, 1200],
    end_px: [810, 600],
    duration_ms: 700,
  },
}

it('positions guide targets in viewport CSS pixels and explains hold, swipe and fault feedback', () => {
  render(puppet)
  const canvas = byId<HTMLCanvasElement>('paper')
  vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 390, 844))
  expect(target(prompt, 390, 844)).toEqual({ start: [195, 422], end: [292.5, 211], duration: 700 })
  guide(canvas, prompt)
  expect(byId('flow').getAttribute('d')).toBe('M195,422L292.5,211')
  expect(instruction(prompt)).toContain('700 ms')
  expect(instruction({ ...prompt, mode: 'puppet_phone' })).toContain('请勿触屏')
  const hold: Prompt = {
    ...prompt,
    module: 'timing_solenoid',
    step: 2,
    intent: { type: 'tap', phone_id: 'phone_01', pixel_xy: [540, 1200], dwell_ms: 300 },
  }
  guide(canvas, hold)
  expect(byId('hold').hasAttribute('hidden')).toBe(false)
  expect(byId('route').hasAttribute('hidden')).toBe(true)
  expect(instruction(hold)).toContain('300 ms')
  guide(canvas, { ...hold, count: 2 })
  expect(byId('burst').hasAttribute('hidden')).toBe(false)
  expect(byId('hold').hasAttribute('hidden')).toBe(true)
  guide(canvas, { ...hold, module: 'backlash', direction: 'y-' })
  expect(byId('approach').getAttribute('transform')).toBe('rotate(-90)')
  const feedback: Feedback = {
    type: 'step_feedback',
    trace: 'a',
    step: 2,
    total: 2,
    anomalies: ['split', 'split'],
    status: 'FAIL',
    error_px: 8.24,
    frechet_px: null,
    dwell_error_ms: 60,
  }
  expect(describe(feedback, hold)).toBe('× 偏差 8.2 px · 断触 · 时差 60 ms')
})
