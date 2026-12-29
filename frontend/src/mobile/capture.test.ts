import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { collect } from './capture'
import type { Sample } from './protocol'

const canvas = document.createElement('canvas')
const dispatched: Sample[][] = []
let capture: ReturnType<typeof collect>

function pointer(type: string, ts: number, props: object = {}) {
  const event = new Event('pointer' + type)
  Object.defineProperty(event, 'timeStamp', { value: ts })
  canvas.dispatchEvent(
    Object.assign(event, {
      pointerId: 7,
      clientX: 12,
      clientY: 42,
      width: 1,
      height: 1,
      ...props,
    }),
  )
}

beforeEach(() => {
  vi.useFakeTimers()
  dispatched.length = 0
  capture = collect(canvas, vi.fn(), (batch) => dispatched.push(batch))
  capture.setReady(true)
})

afterEach(() => {
  capture.dispose()
  vi.useRealTimers()
})

describe('precision target capture', () => {
  it('preserves sub-frame timestamps, radius fallback, capture geometry and cancellation', () => {
    vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue(new DOMRect(2, 2))
    pointer('down', 1500)
    canvas.dispatchEvent(
      Object.assign(new Event('touchstart'), {
        changedTouches: [{ identifier: 403, radiusX: 5, radiusY: 7 }],
      }),
    )
    pointer('move', 1512, {
      getCoalescedEvents: () => [
        { clientX: 20, clientY: 25, timeStamp: 1505.5, width: 3, height: 4, pressure: 0.35 },
        { clientX: 30, clientY: 25, timeStamp: 1512, width: 1, height: 1 },
      ],
    })
    pointer('cancel', 1518)
    pointer('up', 1520)
    pointer('move', 1520)
    expect(dispatched).toHaveLength(1)
    const [events] = dispatched
    expect(events.map((p) => p.action)).toEqual(['down', 'move', 'move', 'cancel'])
    expect(events.map((p) => p.ts_ms - events[0].ts_ms)).toEqual([0, 5.5, 12, 18])
    expect(events[0]).toMatchObject({ x_px: 10, y_px: 40, touch_major: 14, touch_minor: 10 })
    expect(events[1]).toMatchObject({ touch_major: 4, touch_minor: 3, pressure: 0.35 })
    expect(events[2].touch_major).toBe(14)
    pointer('down', 1600)
    pointer('up', 1650)
    expect(dispatched[1][0].touch_major).toBeUndefined()
  })

  it('does not infer another finger’s ellipse and clears active pointers between questions', () => {
    pointer('down', 1)
    pointer('down', 2, { pointerId: 8 })
    canvas.dispatchEvent(
      Object.assign(new Event('touchstart'), {
        changedTouches: [{ identifier: 1, radiusX: 9, radiusY: 8 }],
      }),
    )
    pointer('up', 40, { pointerId: 8 })
    expect(dispatched[0].every((event) => event.touch_major == null)).toBe(true)
    capture.reset()
    pointer('up', 150)
    expect(dispatched).toHaveLength(1)
  })

  it('scales native batches, anchors a boot clock once, and ignores duplicate pointers', () => {
    const bridge = window.__LOOM_NATIVE_TOUCH__!
    pointer('down', 0)
    bridge({ action: 'move', x: NaN, y: 20 })
    bridge({
      screen_px: [innerWidth * 2, innerHeight * 2],
      events: [
        { action: 'down', x: 120, y: 60, touchMajor: 12, touchMinor: 6, ts_ms: 505 },
        { action: 'up', x: 123, y: 62, t_client_ms: 524 },
      ],
    })
    pointer('down', 100)
    pointer('up', 145)
    expect(dispatched).toHaveLength(1)
    const [a, b] = dispatched[0]
    expect(a).toMatchObject({ native: true, x_px: 60, y_px: 30, touch_major: 6, touch_minor: 3 })
    expect(b.ts_ms - a.ts_ms).toBe(19)
    bridge([{ action: 'cancel', x_px: 1, y_px: 2, ts_ms: 1700000000123 }])
    expect(dispatched[1][0].ts_ms).toBe(1700000000123)
    capture.setReady(false)
    bridge({ action: 'up', x: 1, y: 1 })
    expect(dispatched).toHaveLength(2)
  })

  it('caps each batch at 256 and drops queued data on disconnect', () => {
    const bridge = window.__LOOM_NATIVE_TOUCH__!
    bridge(Array.from({ length: 600 }, () => ({ action: 'move', x: 5, y: 3 }) as const))
    bridge({ action: 'up', x: 4, y: 5 })
    expect(dispatched.map((b) => b.length)).toEqual([256, 256, 89])
    bridge({ action: 'down', x: 2, y: 3 })
    capture.setReady(false)
    vi.advanceTimersByTime(50)
    expect(dispatched).toHaveLength(3)
  })

  it('maps native screen and pointer coordinates to the same offset canvas origin', () => {
    vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue(new DOMRect(2.5, 7, 400, 720))
    pointer('down', 1)
    pointer('up', 3)
    window.__LOOM_NATIVE_TOUCH__!({
      screen_px: [innerWidth * 4, innerHeight],
      events: [
        { action: 'down', x: 48, y: 42, touch_major: 12, touch_minor: 8 },
        { action: 'up', x: 48, y: 42 },
      ],
    })
    const [browser, native] = dispatched
    expect(browser[0]).toMatchObject({ x_px: 9.5, y_px: 35 })
    expect(native[0]).toMatchObject({
      x_px: browser[0].x_px,
      y_px: browser[0].y_px,
      touch_major: 6,
      touch_minor: 4,
    })
  })
})
