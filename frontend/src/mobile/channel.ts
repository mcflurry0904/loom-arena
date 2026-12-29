import type { Destination, Handshake, Message, Mode, ServerMessage, Upload } from './protocol'

const paths: Record<Destination, string> = {
  mobile: '/mobile',
  puppet: '/puppet/',
  cloth: '/cloth/',
  swipe: '/cloth/swipe',
  chat: '/cloth/chat',
}

export const now = () => performance.timeOrigin + performance.now()
export const currentSlot = () => new URLSearchParams(location.search).get('slot_id') || 'phone_01'

export function nextURL(mode: Destination, runId?: string | null) {
  // The recorder can add a newly allocated run_id to the URL after hello.
  const query = new URLSearchParams(location.search)
  query.set('slot_id', currentSlot())
  query.delete('scene')
  if (runId) {
    query.set('run_id', runId)
    query.set('role', 'human_baseline')
  }
  return paths[mode] + '?' + query
}

let socket: WebSocket | undefined
let synced = false
let leaving = false
let saving = false

export async function navigate(mode: Destination, runId?: string | null) {
  if (!Object.hasOwn(paths, mode) || leaving || saving) return
  saving = true
  try {
    if (window.loomFinish && (await window.loomFinish()) === false) return
    leaving = true
    socket?.close()
    location.assign(nextURL(mode, runId))
  } finally {
    saving = false
  }
}

export function send(msg: Upload) {
  if (synced && socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(msg))
}

function parse(input: unknown): ServerMessage | undefined {
  if (typeof input !== 'string') return
  try {
    const data: ServerMessage = JSON.parse(input)
    if (!data || typeof data.type !== 'string') return
    switch (data.type) {
      case 'sync_ping':
        if (Number.isInteger(data.seq) && data.seq >= 0 && data.seq < 5) return data
        break
      case 'sync_ready':
        if (data.rounds === 5 && Number.isFinite(data.rtt_ms) && data.slot_id === currentSlot())
          return data
        break
      case 'switch_mode':
        if (Object.hasOwn(paths, data.mode)) return data
        break
      case 'step_prompt':
        if (data.trace && data.screen?.every((n) => n > 0) && data.intent?.type) return data
        break
      case 'step_feedback':
        if (data.trace && Array.isArray(data.anomalies)) return data
        break
      case 'exam_end':
        return data
    }
  } catch {
    // Bad frames must never become navigation commands or interrupt touch capture.
  }
}

/** One socket per document. Device pages never accept control messages before sync. */
export function connect(
  mode: Mode,
  receive: (message: Message) => void,
  onRound?: (completed: number) => void,
) {
  const lifecycle = new AbortController()
  const { signal } = lifecycle
  let retry: number | undefined
  leaving = false

  function open() {
    if (leaving || socket || signal.aborted) return
    const prefix = location.protocol === 'https:' ? 'wss://' : 'ws://'
    const ws = new WebSocket(prefix + location.host + '/ws/mobile')
    socket = ws
    const reply = (message: Handshake) => ws.send(JSON.stringify(message))

    ws.onopen = () => {
      if (socket !== ws) return
      reply({
        type: 'hello',
        mode,
        slot_id: currentSlot(),
        width: innerWidth,
        height: innerHeight,
        dpr: devicePixelRatio,
        run_id: new URLSearchParams(location.search).get('run_id') || '',
      })
    }
    ws.onmessage = (event: MessageEvent<unknown>) => {
      const b = now()
      if (socket !== ws || leaving) return
      const msg = parse(event.data)
      if (!msg) return
      if (msg.type === 'sync_ping') {
        reply({ type: 'sync_pong', seq: msg.seq, b, c: now() })
        onRound?.(msg.seq + 1)
        return
      }
      if (msg.type === 'sync_ready') synced = true
      if (!synced) return
      if (msg.type === 'switch_mode') {
        void navigate(msg.mode, msg.run_id)
        return
      }
      receive(msg)
    }
    ws.onclose = (event) => {
      if (socket !== ws) return
      socket = undefined
      synced = false
      if (leaving) return
      receive({ type: 'offline', detail: event.reason || '连接中断，正在重连' })
      // A policy refusal (e.g. occupied slot) needs operator action.
      if (event.code !== 1008) retry = window.setTimeout(open, 1400)
    }
  }

  function leave() {
    leaving = true
    synced = false
    window.clearTimeout(retry)
    const last = socket
    socket = undefined
    last?.close()
  }

  window.addEventListener('pagehide', leave, { signal })
  window.addEventListener(
    'pageshow',
    (event) => {
      if (event.persisted) {
        leaving = false
        open()
      }
    },
    { signal },
  )
  if (mode === 'puppet') {
    const [width, height] = [innerWidth, innerHeight]
    window.addEventListener(
      'resize',
      () => {
        if (innerWidth === width && innerHeight === height) return
        // Never continue on the old target transform after a viewport change.
        leave()
        location.reload()
      },
      { signal },
    )
  }
  open()
  return () => {
    lifecycle.abort()
    leave()
  }
}
