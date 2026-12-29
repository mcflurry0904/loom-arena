import { afterEach, expect, it, vi } from 'vitest'
import { createClient, interferenceChannel, syncClock, uploadQueue } from './client'

const request = createClient('http://localhost')
const json = (body: object) => new Response(JSON.stringify(body), { status: 200 })
afterEach(() => {
  vi.useRealTimers()
})

it('takes the minimum RTT of five clock pings and keeps the host-minus-phone sign', async () => {
  let step = 0
  const stamps = [0, 30, 100, 120, 200, 202, 301, 320, 420, 440]
  vi.spyOn(performance, 'now').mockImplementation(() => stamps[step++])
  const fetch = vi.fn(() => Promise.resolve(json({ server_ts_ms: performance.timeOrigin + 251 })))
  vi.stubGlobal('fetch', fetch)
  expect(await syncClock(request)).toEqual({ offset_ms: 50, rtt_ms: 2 })
  expect(fetch).toHaveBeenCalledTimes(5)
  expect(fetch).toHaveBeenCalledWith('http://localhost/api/v1/clock/ping', { cache: 'no-store' })
})

it('retains pending data on error and drains once in chunks of 40 including data arriving during upload', async () => {
  const fetch = vi.fn(async () => json({ strokes: 1, ui_events: 0 }))
  fetch.mockResolvedValueOnce(new Response('offline', { status: 503 }))
  vi.stubGlobal('fetch', fetch)
  const saved = vi.fn()
  const failed = vi.fn()
  const queue = uploadQueue(request, saved, failed)
  for (let i = 0; i < 55; i++) {
    queue.add({ pointer_id: 1, action: 'move', x_px: i, y_px: 5, ts_ms: i })
  }
  expect(fetch).not.toHaveBeenCalled()
  queue.register('session', 225)
  await queue.flush()
  expect(saved).not.toHaveBeenCalled()
  expect(failed).toHaveBeenCalledOnce()
  expect(queue.pending()).toBe(55)
  const promise = queue.flush()
  queue.add({
    schema: 'arena.event.v1',
    event_type: 'chat.scroll',
    payload: { delta_y_px: 4 },
    ts_ms: 65,
  })
  expect(queue.flush()).toBe(promise)
  await promise
  expect(queue.pending()).toBe(0)
  expect(saved).toHaveBeenCalledTimes(2)
  expect(saved.mock.calls[0][1].touch_points).toHaveLength(40)
  expect(saved.mock.calls[1][1].touch_points).toHaveLength(15)
  expect(saved.mock.calls[0][1].touch_points[0]).toMatchObject({
    session_id: 'session',
    ts_ms: 225,
  })
  expect(saved.mock.calls[1][1].ui_events[0]).toMatchObject({
    event_type: 'chat.scroll',
    ts_ms: 290,
  })
  expect(fetch).toHaveBeenCalledTimes(3)
})

it('reconnects the interference channel, ignores invalid frames and stops on demand', () => {
  vi.useFakeTimers()
  const sockets: WebSocket[] = []
  vi.stubGlobal(
    'WebSocket',
    class {
      close = vi.fn()
      constructor(public url: string) {
        sockets.push(this as unknown as WebSocket)
      }
    },
  )
  const update = vi.fn()
  const inject = vi.fn()
  window.addEventListener('cloth:inject', inject)
  const disconnect = interferenceChannel('https://localhost', 'session A', update)
  const ws = sockets[0]
  expect(ws.url).toBe('wss://localhost/ws/cloth/session%20A')
  ws.onopen!(new Event('open'))
  expect(update).toHaveBeenCalledWith(true)
  const frame = { type: 'interference.inject', kind: 'promo_popup', interference_id: '1' }
  for (const data of ['{', '{}', 'null', JSON.stringify(frame)])
    ws.onmessage!(new MessageEvent('message', { data }))
  expect(inject).toHaveBeenCalledOnce()
  expect(inject.mock.calls[0][0].detail).toEqual(frame)
  window.removeEventListener('cloth:inject', inject)
  ws.onclose!(new CloseEvent('close'))
  vi.advanceTimersByTime(2000)
  expect(sockets).toHaveLength(2)
  disconnect()
  expect(sockets[1].close).toHaveBeenCalledOnce()
  sockets[1].onclose!(new CloseEvent('close'))
  vi.advanceTimersByTime(5000)
  expect(sockets).toHaveLength(2)
})
