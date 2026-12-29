import { now } from './capture'
import type { Batch, Point, Preferences, UiEvent } from './events'

type Responses = {
  'clock/ping': { server_ts_ms: number }
  'ingest/scene': { interference: Preferences }
  'ingest/batch': { strokes: number; ui_events: number }
  runs: { run_id: string }
  sessions: { session_id: string }
} & Record<`sessions/${string}/end`, { discarded: number }>

type Registration = {
  runs: { name: string; role: string; baseline_source: 'recorded_human' | 'gateway_probe' }
  sessions: {
    run_id: string
    account_id: string
    slot_id: string
    scene: string
    device_kind: string
    screen_w: number
    screen_h: number
    started_at_ms: number
    metadata: { role: string; offset_ms: number; rtt_ms: number; dpr: number }
  }
  'ingest/batch': Batch
}
export function createClient(base: string) {
  return async function request<K extends keyof Responses>(
    route: K,
    ...args: K extends keyof Registration ? [Registration[K]] : []
  ): Promise<Responses[K]> {
    const post = args.length || route.endsWith('/end')
    const resp = await fetch(
      base + '/api/v1/' + route,
      post
        ? {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(args[0] ?? {}),
            keepalive: true,
          }
        : { cache: 'no-store' },
    )
    if (!resp.ok) throw Error(route + ' (' + resp.status + ')')
    return resp.json()
  }
}

export async function syncClock(request: ReturnType<typeof createClient>) {
  let best = Infinity
  let offset = 0
  // HTTP clock offset is server minus handset. This differs from /ws/mobile.
  for (let i = 0; i < 5; i++) {
    const a = now()
    const pong = await request('clock/ping')
    const b = now()
    if (b - a < best) {
      offset = pong.server_ts_ms - (a + b) / 2
      best = b - a
    }
  }
  return { offset_ms: offset, rtt_ms: best }
}

export function uploadQueue(
  request: ReturnType<typeof createClient>,
  onSaved: (n: number, b: Batch) => void,
  onError: () => void,
) {
  const queue: (Point | UiEvent)[] = []
  let writing: Promise<void> | undefined
  let sid = ''
  let offset = 0

  // Do not remove samples before ack. A failed POST leaves the whole prefix available for retry.
  async function drain() {
    while (queue.length) {
      const next = queue.slice(0, 40)
      const batch: Batch = { touch_points: [], ui_events: [] }
      for (const row of next) {
        const stamp = { session_id: sid, ts_ms: row.ts_ms + offset }
        if ('action' in row) batch.touch_points.push({ ...row, ...stamp })
        else batch.ui_events.push({ ...row, ...stamp })
      }
      const ack = await request('ingest/batch', batch)
      queue.splice(0, next.length)
      onSaved(ack.strokes, batch)
    }
  }

  function flush() {
    if (sid && !writing && queue.length) {
      writing = drain()
        .catch(onError)
        .finally(() => {
          writing = undefined
        })
    }
    return writing
  }
  return {
    flush,
    register(id: string, offsetMs: number) {
      sid = id
      offset = offsetMs
      flush()
    },
    add(row: Point | UiEvent) {
      queue.push(row)
      if (queue.length >= 20) flush()
    },
    pending: () => queue.length,
  }
}

export function interferenceChannel(base: string, sid: string, update: (online: boolean) => void) {
  let stopped = false
  let socket: WebSocket
  let retry: number | undefined
  function connect() {
    socket = new WebSocket(base.replace(/^http/, 'ws') + '/ws/cloth/' + encodeURIComponent(sid))
    socket.onopen = () => update(true)
    socket.onclose = (event) => {
      if (stopped) return
      update(false)
      if (event.code !== 1008) retry = window.setTimeout(connect, 2000)
    }
    socket.onmessage = ({ data }) => {
      if (typeof data !== 'string') return
      let frame
      try {
        frame = JSON.parse(data)
      } catch {
        return
      }
      if (
        frame?.type === 'interference.inject' &&
        typeof frame.kind === 'string' &&
        typeof frame.interference_id === 'string'
      ) {
        window.dispatchEvent(new CustomEvent('cloth:inject', { detail: frame }))
      }
    }
  }
  connect()
  return () => {
    stopped = true
    window.clearTimeout(retry)
    socket.close()
  }
}
