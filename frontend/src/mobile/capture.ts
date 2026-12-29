import { now } from './channel'
import type { Action, NativeInput, NativeTouch, Pair, Sample } from './protocol'

const actions: Action[] = ['down', 'move', 'up', 'cancel']

function ellipse(point: Sample, width: number, height: number) {
  // PointerEvent defaults to a fictitious 1 × 1 when the device omits contact data.
  const floor = point.native ? 0 : 1
  if (width > floor && height > floor && Number.isFinite(width + height)) {
    point.touch_major = Math.max(width, height)
    point.touch_minor = Math.min(width, height)
  }
}

/** Batch by animation frame. Preserve every timestamp and flush contact boundaries immediately. */
export function collect(
  paper: HTMLCanvasElement,
  draw: (point: Sample) => void,
  upload: (events: Sample[]) => void,
) {
  const active = new Map<number, { anchor: number; stamp: number }>()
  const radii = new Map<number, Touch>()
  const lifecycle = new AbortController()
  const { signal } = lifecycle
  let native = Boolean(window.LOOM_USE_NATIVE || window.LOOM_ARENA_CONFIG?.native_only)
  let nativeEpoch: number | undefined
  let frame = 0
  let synced = false
  let queue: Sample[] = []

  function flush() {
    cancelAnimationFrame(frame)
    if (queue.length) {
      const events = queue
      queue = []
      upload(events)
    }
  }

  function record(point: Sample) {
    draw(point)
    queue.push(point)
    // Wait for touchstart to fill missing contact radii before sending a down.
    if (point.action === 'up' || point.action === 'cancel' || queue.length >= 256) flush()
    else if (queue.length === 1) frame = requestAnimationFrame(flush)
  }

  // Touch identifiers need not match pointer IDs. Never copy another finger's radius.
  function fillRadius(point: Sample) {
    if (point.touch_major != null || active.size !== 1 || radii.size !== 1) return
    const contact = radii.values().next().value
    if (contact) ellipse(point, 2 * contact.radiusX, 2 * contact.radiusY)
  }

  for (const type of ['touchstart', 'touchmove', 'touchend', 'touchcancel'] as const) {
    paper.addEventListener(
      type,
      (event) => {
        if (!synced || native) return
        for (const t of event.changedTouches) {
          if (type === 'touchstart' || type === 'touchmove') radii.set(t.identifier, t)
          else radii.delete(t.identifier)
        }
        if (active.size === 1) {
          for (const point of queue) if (active.has(point.pointer_id)) fillRadius(point)
        }
      },
      { passive: true, signal },
    )
  }

  for (const action of actions) {
    const name = `pointer${action}` as const
    paper.addEventListener(
      name,
      (event) => {
        if (!synced || native) return
        const id = event.pointerId
        if (action === 'down') {
          active.set(id, { anchor: now(), stamp: event.timeStamp })
          if (event.isTrusted) paper.setPointerCapture(id)
        }
        const stroke = active.get(id)
        if (!stroke) return
        const samples = action === 'move' ? event.getCoalescedEvents?.() : undefined
        const rect = paper.getBoundingClientRect()
        for (const p of samples?.length ? samples : [event]) {
          const point: Sample = {
            action,
            pointer_id: id,
            x_px: p.clientX - rect.left,
            y_px: p.clientY - rect.top,
            ts_ms: stroke.anchor + (p.timeStamp - stroke.stamp),
            pressure: p.pressure,
          }
          ellipse(point, p.width, p.height)
          fillRadius(point)
          record(point)
        }
        if (action === 'up' || action === 'cancel') {
          active.delete(id)
          if (!active.size) radii.clear()
        }
      },
      { passive: true, signal },
    )
  }

  function fromNative(p: NativeTouch, resolution?: Pair) {
    if (!p || !actions.includes(p.action)) return
    const [width, height] = p.screen_px || resolution || [innerWidth, innerHeight]
    if (!(width > 0 && height > 0)) return
    const sx = innerWidth / width
    const sy = innerHeight / height
    const x = (p.x_px ?? p.x ?? NaN) * sx
    const y = (p.y_px ?? p.y ?? NaN) * sy
    const stamp = Number(p.ts_ms ?? p.t_client_ms ?? now())
    if (!Number.isFinite(x + y) || !Number.isFinite(stamp)) return
    // Some native shells measure elapsed time since boot, others send epoch milliseconds.
    if (stamp <= 1e12) nativeEpoch ??= now() - stamp
    const point: Sample = {
      native: true,
      pointer_id: p.pointer_id ?? p.pointerId ?? 0,
      action: p.action,
      x_px: x,
      y_px: y,
      pressure: p.pressure,
      ts_ms: stamp > 1e12 ? stamp : (nativeEpoch ?? 0) + stamp,
    }
    ellipse(
      point,
      (p.touchMajor ?? p.touch_major ?? 0) * sx,
      (p.touchMinor ?? p.touch_minor ?? 0) * sy,
    )
    if (!native) {
      // A pointerdown and its native duplicate can arrive in the same browser frame.
      reset()
      native = true
    }
    record(point)
  }

  function bridge(input: NativeInput) {
    if (!synced || !input || typeof input !== 'object') return
    if (Array.isArray(input)) input.forEach((p) => fromNative(p))
    else if ('events' in input) {
      if (Array.isArray(input.events)) input.events.forEach((p) => fromNative(p, input.screen_px))
    } else fromNative(input)
  }

  window.__LOOM_NATIVE_TOUCH__ = bridge

  function reset() {
    cancelAnimationFrame(frame)
    queue = []
    active.clear()
    radii.clear()
  }

  return {
    reset,
    setReady(ready: boolean) {
      synced = ready
      if (!ready) reset()
    },
    dispose() {
      reset()
      lifecycle.abort()
      if (window.__LOOM_NATIVE_TOUCH__ === bridge) delete window.__LOOM_NATIVE_TOUCH__
    },
  }
}
