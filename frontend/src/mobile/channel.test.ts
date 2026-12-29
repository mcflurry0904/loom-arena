import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { connect, navigate, nextURL, send } from './channel'
import type { Handshake, Upload } from './protocol'

class LocalSocket {
  static OPEN = 1
  static instances: LocalSocket[] = []
  readyState = 1
  onopen?: () => void
  onclose?: (e: Pick<CloseEvent, 'code' | 'reason'>) => void
  onmessage?: (e: { data: string }) => void
  sent: (Handshake | Upload)[] = []
  url: string

  constructor(url: string) {
    this.url = url
    LocalSocket.instances.push(this)
  }

  send(message: string) {
    this.sent.push(JSON.parse(message))
  }
  push(message: object) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }
  close(code = 1000, reason = '') {
    this.readyState = 3
    this.onclose?.({ code, reason })
  }
}

const ready = { type: 'sync_ready', slot_id: 'phone_03', rounds: 5, rtt_ms: 1.24 }
const report = {
  type: 'checklist',
  counts: { cards: 2, swipes: 1, replies: 0, interruptions: 0 },
} as const

describe('mobile control channel', () => {
  let dispose: () => void
  beforeEach(() => {
    history.replaceState(null, '', '/mobile?slot_id=phone_03&run_id=old&scene=chat&account_id=id')
    LocalSocket.instances = []
    vi.stubGlobal('WebSocket', LocalSocket)
    vi.useFakeTimers()
  })

  afterEach(() => {
    dispose?.()
    vi.useRealTimers()
    delete window.loomFinish
  })

  it('waits for five-round calibration and accepts commands only after sync', () => {
    const receive = vi.fn()
    const round = vi.fn()
    dispose = connect('cloth', receive, round)
    const [ws] = LocalSocket.instances
    ws.onopen?.()
    expect(ws.url).toBe('ws://' + location.host + '/ws/mobile')
    expect(ws.sent[0]).toEqual({
      type: 'hello',
      mode: 'cloth',
      slot_id: 'phone_03',
      run_id: 'old',
      dpr: devicePixelRatio,
      width: innerWidth,
      height: innerHeight,
    })
    send(report)
    ws.push({ ...ready, rounds: 3 })
    ws.push({ ...ready, slot_id: 'elsewhere' })
    ws.push({ type: 'sync_ping', seq: 9 })
    ws.onmessage?.({ data: '<html>' })
    ws.push({ type: 'exam_end', detail: 'stale' })
    expect(receive).not.toHaveBeenCalled()
    expect(ws.sent).toHaveLength(1)
    for (let seq = 0; seq < 5; seq++) {
      ws.push({ type: 'sync_ping', seq })
      expect(ws.sent[seq + 1]).toEqual({
        type: 'sync_pong',
        seq,
        b: expect.any(Number),
        c: expect.any(Number),
      })
    }
    expect(round).toHaveBeenLastCalledWith(5)
    ws.push(ready)
    expect(receive).toHaveBeenCalledWith(ready)
    send(report)
    expect(ws.sent.at(-1)).toEqual(report)
  })

  it('reconnects after outages but never loops on occupied slots or stale sockets', () => {
    const receive = vi.fn()
    dispose = connect('mobile', receive)
    const [first] = LocalSocket.instances
    first.push(ready)
    first.close(1006)
    expect(receive).toHaveBeenLastCalledWith({ type: 'offline', detail: expect.any(String) })
    vi.advanceTimersByTime(1400)
    const second = LocalSocket.instances[1]
    first.push(ready)
    send(report)
    expect(second.sent).toHaveLength(0)
    second.close(1008, '槽位已占用')
    expect(receive).toHaveBeenLastCalledWith({ type: 'offline', detail: '槽位已占用' })
    vi.advanceTimersByTime(5000)
    expect(LocalSocket.instances).toHaveLength(2)
  })

  it('stops uploading while the page is cached and resynchronizes on restore', () => {
    dispose = connect('mobile', vi.fn())
    LocalSocket.instances[0].push(ready)
    window.dispatchEvent(new Event('pagehide'))
    window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true }))
    vi.advanceTimersByTime(1400)
    expect(LocalSocket.instances).toHaveLength(2)
    send(report)
    expect(LocalSocket.instances[1].sent).toHaveLength(0)
  })

  it('waits for unsaved data and refuses arbitrary destinations', async () => {
    dispose = connect('cloth', vi.fn())
    const [ws] = LocalSocket.instances
    window.loomFinish = vi.fn(async () => false)
    ws.push(ready)
    ws.push({ type: 'switch_mode', mode: '//remote' })
    expect(window.loomFinish).not.toHaveBeenCalled()
    ws.push({ type: 'switch_mode', mode: 'chat' })
    await navigate('mobile')
    expect(window.loomFinish).toHaveBeenCalledTimes(1)
    expect(ws.readyState).toBe(1)
    const url = new URL(nextURL('swipe', 'r&1'), location.origin)
    expect(url.pathname).toBe('/cloth/swipe')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      role: 'human_baseline',
      slot_id: 'phone_03',
      account_id: 'id',
      run_id: 'r&1',
    })
  })
})
