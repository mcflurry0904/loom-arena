import { readFileSync } from 'node:fs'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { chat } from './chat'
import { swipe } from './swipe'
import { slider } from './interference'
import { byId, type Layout } from './layout'

const layout: Layout = JSON.parse(readFileSync('public/cloth/layout.json', 'utf8'))
const events: WindowEventMap['cloth:event']['detail'][] = []
const collect = (e: WindowEventMap['cloth:event']) => {
  events.push(e.detail)
}

function page(name: string) {
  const html = readFileSync('cloth/' + name + '.html', 'utf8')
  document.body.innerHTML = new DOMParser().parseFromString(html, 'text/html').body.innerHTML
}

function pointer(target: HTMLElement, kind: string, pointerId = 1, clientX = 20) {
  target.dispatchEvent(
    new PointerEvent('pointer' + kind, {
      pointerId,
      clientX,
      isPrimary: true,
      bubbles: true,
      button: 0,
    }),
  )
}

beforeEach(() => {
  events.length = 0
  vi.useFakeTimers()
  window.addEventListener('cloth:event', collect)
  vi.stubGlobal(
    'fetch',
    vi.fn(() => {
      throw Error('Scene accessed the network')
    }),
  )
  vi.stubGlobal(
    'WebSocket',
    vi.fn(() => {
      throw Error('Scene used a socket')
    }),
  )
  Object.assign(HTMLElement.prototype, {
    setPointerCapture: vi.fn(),
    hasPointerCapture: () => true,
  })
})
afterEach(() => {
  window.removeEventListener('cloth:event', collect)
  document.body.replaceChildren()
  Reflect.deleteProperty(HTMLElement.prototype, 'setPointerCapture')
  Reflect.deleteProperty(HTMLElement.prototype, 'hasPointerCapture')
  vi.useRealTimers()
})

it('swipes stay neutral, reset on cancellation, preserve targets and distinguish photos from decisions', () => {
  page('swipe')
  swipe(layout)
  const card = byId('deck')
  expect(card.dataset.targetId).toBe('card')
  expect(card.style.left).toBe('4%')
  pointer(card, 'down')
  pointer(card, 'move', 1, 400)
  expect(card.style.transform).toContain('380px')
  pointer(card, 'cancel')
  expect(card.style.transform).toBe('')
  expect(byId('stamp').textContent).toBe('')
  pointer(card, 'up', 1, 400)
  expect(events.map((row) => row.event_type)).toEqual(['card.shown'])
  pointer(card, 'down')
  pointer(card, 'up')
  expect(events[1].event_type).toBe('card.photo_switch')
  pointer(card, 'down')
  pointer(card, 'up', 1, innerWidth - 5)
  expect(events[2]).toMatchObject({
    event_type: 'swipe.decision',
    payload: { decision: 'like', trigger: 'drag' },
  })
  byId('btn_like').click()
  expect(events).toHaveLength(3)
  vi.advanceTimersByTime(250)
  byId('btn_nope').click()
  expect(events[4]).toMatchObject({
    event_type: 'swipe.decision',
    payload: { decision: 'nope', trigger: 'button' },
  })
})

it('preserves overlapping finger presses, cancellations and message metadata without a recorder', () => {
  page('chat')
  chat(layout)
  const a = byId('key_a')
  const b = byId('key_b')
  pointer(a, 'down')
  vi.advanceTimersByTime(5)
  pointer(b, 'down', 2)
  vi.advanceTimersByTime(50)
  pointer(a, 'up')
  vi.advanceTimersByTime(40)
  pointer(b, 'up', 2)
  pointer(a, 'down')
  pointer(a, 'cancel')
  pointer(a, 'up')
  expect(byId<HTMLInputElement>('input').value).toBe('ab')
  expect(
    events.filter((r) => r.event_type === 'chat.key_press').map((r) => r.payload.flight_ms),
  ).toEqual([null, -50])
  byId('key_backspace').click()
  byId('btn_send').click()
  expect(events.at(-1)).toMatchObject({
    event_type: 'chat.msg_sent',
    payload: { char_count: 1, backspace_count: 1 },
  })
  byId('mode').click()
  expect(byId<HTMLInputElement>('input').readOnly).toBe(false)
})

it('uses measured geometry for the slider and ignores motion from a cancelled pointer', () => {
  const btn = document.createElement('button')
  vi.spyOn(btn, 'getBoundingClientRect').mockReturnValue(new DOMRect(10, 10, 200, 40))
  const done = vi.fn()
  slider(btn, done)
  pointer(btn, 'down')
  pointer(btn, 'move', 1, 200)
  expect(btn.style.getPropertyValue('--x')).toBe('160px')
  pointer(btn, 'cancel')
  expect(btn.style.getPropertyValue('--x')).toBe('0px')
  pointer(btn, 'up', 1, 200)
  expect(done).not.toHaveBeenCalled()
  pointer(btn, 'down')
  pointer(btn, 'up', 1, 180)
  expect(done).toHaveBeenCalledWith(true)
})
