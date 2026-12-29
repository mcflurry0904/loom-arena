import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { capture, epoch } from './capture'
import { type Batch, emit, type Point, type UiEvent } from './events'
import { SampleCounters } from './counters'

const rows: (Point | UiEvent)[] = []
let stop: () => void
let button: HTMLButtonElement

function pointer(
  el: HTMLElement,
  action: Point['action'],
  id: number,
  stamp: number,
  samples?: PointerEvent[],
) {
  const event = new PointerEvent('pointer' + action, {
    pointerId: id,
    bubbles: true,
    clientX: 15,
    clientY: 30,
    pressure: 0.25,
  })
  Object.defineProperty(event, 'timeStamp', { value: stamp })
  if (samples) Object.defineProperty(event, 'getCoalescedEvents', { value: () => samples })
  el.dispatchEvent(event)
  return event
}

beforeEach(() => {
  document.body.innerHTML =
    '<button data-target-id="key_a">A</button><div data-recorder><span>save</span></div>'
  button = document.querySelector('button')!
  vi.spyOn(button, 'getBoundingClientRect').mockReturnValue(new DOMRect(10, 20, 40, 40))
  rows.length = 0
  stop = capture((row) => rows.push(row), false)
})
afterEach(() => {
  stop()
  document.body.replaceChildren()
})

it('uses independent coalesced times and only associates synchronous actions with the active pointer', () => {
  pointer(button, 'down', 2, 4980)
  const stamps = [5000, 5000.5, 5010]
  const samples = stamps.map(
    (timeStamp, n) => ({ timeStamp, clientX: 17 + n, clientY: 30, pressure: 0.4 }) as PointerEvent,
  )
  pointer(button, 'move', 2, 5010, samples)
  button.onpointerup = () => emit('chat.input_focus', { read_latency_ms: 3 })
  pointer(button, 'up', 2, 5022)
  emit('chat.input_focus', { read_latency_ms: 6 })
  expect(rows.slice(0, 5).map((p) => p.ts_ms - rows[0].ts_ms)).toEqual([0, 20, 20.5, 30, 42])
  expect(rows[2]).toMatchObject({ action: 'move', x_px: 18, pointer_id: 2, pressure: 0.4 })
  expect(rows[5]).toMatchObject({
    payload: { target_id: 'key_a', target_bbox_px: [10, 20, 50, 60], read_latency_ms: 3 },
  })
  expect((rows[6] as UiEvent).payload).toEqual({ read_latency_ms: 6 })
  expect(epoch(1700000000000)).toBe(1700000000000)
})

it('ignores recorder controls, releases on cancel and preserves the other finger', () => {
  const span = document.querySelector('span')!
  pointer(span, 'down', 1, 30)
  pointer(button, 'up', 1, 40)
  pointer(button, 'down', 2, 50)
  pointer(button, 'down', 3, 51)
  pointer(button, 'cancel', 2, 55)
  pointer(button, 'move', 2, 58)
  pointer(button, 'move', 3, 60, [])
  pointer(button, 'up', 3, 62)
  expect((rows as Point[]).map((p) => p.action)).toEqual(['down', 'down', 'cancel', 'move', 'up'])
})

it('native-only mode accepts single points, envelopes, pressure and aliases, and ignores excluded native fingers', () => {
  stop()
  stop = capture((p) => rows.push(p), true)
  pointer(button, 'down', 8, 100)
  pointer(button, 'up', 8, 140)
  const hit = vi.fn(() => document.querySelector('span') as Element)
  Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: hit })
  const native = window.__LOOM_NATIVE_TOUCH__!
  native({ action: 'down', pointerId: 1, x: 24, y: 33 })
  hit.mockReturnValue(button)
  native({ action: 'up', pointer_id: 1, x_px: 24, y_px: 33 })
  native({
    events: [
      { action: 'down', pointerId: 9, x: 30, y: 60, touchMajor: 12, touchMinor: 6, pressure: 0.6 },
    ],
    screen_px: [innerWidth * 2, innerHeight * 2],
  })
  native([{ action: 'up', pointer_id: 9, x_px: 24, y_px: 33, touch_major: 7, touch_minor: 4 }])
  expect(rows).toHaveLength(2)
  expect(rows[0]).toMatchObject({
    pointer_id: 9,
    target_id: 'key_a',
    x_px: 15,
    touch_major: 6,
    touch_minor: 3,
    pressure: 0.6,
  })
  expect(rows[1]).toMatchObject({ action: 'up', x_px: 24, touch_major: 7, touch_minor: 4 })
  Reflect.deleteProperty(document, 'elementFromPoint')
})

it('scales contact axes uniformly on stretched viewports and drops unreliable ellipses', () => {
  const hit = vi.fn(() => button)
  Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: hit })
  try {
    const point = { action: 'move', x: 120, y: 30 } as const
    window.__LOOM_NATIVE_TOUCH__!({
      screen_px: [innerWidth * 4, innerHeight],
      events: [
        { ...point, touchMajor: 12, touchMinor: 10 },
        { ...point, touch_major: 10, touch_minor: 12 },
        { ...point, touchMajor: 8, touchMinor: 0 },
        { ...point, touchMinor: 6 },
        { ...point, touchMajor: 3, touchMinor: Infinity },
        { ...point, screen_px: [0, innerHeight] },
      ],
    })
    expect(hit).toHaveBeenCalledWith(30, 30)
    expect(rows).toHaveLength(5)
    for (const sample of rows.slice(0, 2)) {
      expect(sample).toMatchObject({ x_px: 30, y_px: 30, touch_major: 6, touch_minor: 5 })
    }
    for (const sample of rows.slice(2) as Point[]) {
      expect(sample.touch_major).toBeUndefined()
      expect(sample.touch_minor).toBeUndefined()
    }
  } finally {
    Reflect.deleteProperty(document, 'elementFromPoint')
  }
})

const drag = (timestamps: number[], distance = 70): Batch['touch_points'] =>
  timestamps.map((ts_ms, i) => ({
    action: i === 0 ? 'down' : i === timestamps.length - 1 ? 'up' : 'move',
    session_id: 's',
    pointer_id: 5,
    x_px: i === 0 ? 0 : distance,
    y_px: 3,
    ts_ms,
  }))

it('counts cross-batch samples once and rejects cancellations, duplicate times, short, stalled or stationary drags', () => {
  const stats = new SampleCounters(1000, { swipes: -1, replies: 2 })
  const points = drag([0, 1, 2, 3, 4, 80])
  expect(stats.accept({ touch_points: points.slice(0, 3), ui_events: [] })).toBe(false)
  expect(stats.accept({ touch_points: points.slice(3), ui_events: [] })).toBe(true)
  for (const touch_points of [
    drag([0, 1, 2, 3, 4, 80], 21),
    drag([0, 1, 2, 3, 4, 79]),
    drag([0, 1, 2, 3, 4, 5555]),
    drag([0, 1, 2, 2, 3, 90]),
    [...points.slice(0, 3), { ...points[3], action: 'cancel' as const }, ...points.slice(3)],
  ]) {
    expect(stats.accept({ touch_points, ui_events: [] })).toBe(false)
  }
  const types = [
    'swipe.decision',
    'swipe.rebound',
    'chat.msg_sent',
    'interference.dismissed',
    'interference.dismissed',
  ]
  stats.accept({
    touch_points: [],
    ui_events: types.map((event_type, i) => ({
      event_type,
      schema: 'arena.event.v1',
      ts_ms: i,
      session_id: 's',
      payload: { success: i === 4 },
    })),
  })
  expect(stats.counts).toEqual({ swipes: 1, cards: 1, replies: 3, interruptions: 1 })
})
