import type { NativeInput } from '../mobile/protocol'
import type { Hit, Point, UiEvent } from './events'

export const epoch = (stamp: number) => (stamp > 1e12 ? stamp : performance.timeOrigin + stamp)
export const now = () => epoch(performance.now())

function target(element: EventTarget | null): Hit {
  const node = element instanceof Element && element.closest<HTMLElement>('[data-target-id]')
  if (!node) return {}
  const box = node.getBoundingClientRect()
  return {
    target_id: node.dataset.targetId,
    target_bbox_px: [box.left, box.top, box.right, box.bottom],
  }
}

interface Anchor {
  hit: Hit
  at: number
  stamp: number
}

type Detail = WindowEventMap['cloth:event']['detail']
interface Interaction {
  event: MouseEvent
  hit: Hit
}

// Keep the dispatch context until the scene's synchronous pointerup or click handler runs.
// Do not associate subsequent timers or server-injected events with the last target.
function interactionTarget(
  detail: Detail,
  pointers: Map<number, Anchor>,
  interaction?: Interaction,
): Hit {
  const id =
    detail.pointer_id ?? detail.pointerId ?? detail.payload?.pointer_id ?? detail.payload?.pointerId
  const pointer = id == null ? undefined : pointers.get(id)
  if (pointer) return pointer.hit
  if (
    interaction?.event.eventPhase &&
    (id == null || ('pointerId' in interaction.event && id === interaction.event.pointerId))
  ) {
    return interaction.hit
  }
  if (id == null && pointers.size === 1) return pointers.values().next().value?.hit ?? {}
  return {}
}

export function nativeSource(push: (row: Point) => void) {
  const excluded = new Set<number>()
  return (input: NativeInput) => {
    const envelope = 'events' in input ? input : null
    for (const p of Array.isArray(input) ? input : 'events' in input ? input.events : [input]) {
      const id = p.pointer_id ?? p.pointerId ?? -1
      const [w, h] = p.screen_px ?? envelope?.screen_px ?? [innerWidth, innerHeight]
      const sx = innerWidth / w
      const sy = innerHeight / h
      const x = (p.x_px ?? p.x ?? NaN) * sx
      const y = (p.y_px ?? p.y ?? NaN) * sy
      if (!Number.isFinite(x + y)) continue
      const hit = document.elementFromPoint(x, y)
      if (p.action === 'down') {
        excluded.delete(id)
        if (hit?.closest('[data-recorder]')) excluded.add(id)
      }
      if (excluded.has(id)) {
        if (p.action === 'up' || p.action === 'cancel') excluded.delete(id)
        continue
      }
      const major = p.touchMajor ?? p.touch_major
      const minor = p.touchMinor ?? p.touch_minor
      push({
        pointer_id: id,
        action: p.action,
        x_px: x,
        y_px: y,
        ts_ms: epoch(p.ts_ms ?? p.t_client_ms ?? performance.now()),
        touch_major: major != null ? major * sx : undefined,
        touch_minor: minor != null ? minor * sy : undefined,
        pressure: p.pressure,
        ...target(hit),
      })
    }
  }
}

export function capture(push: (row: Point | UiEvent) => void, nativeOnly: boolean) {
  const pointers = new Map<number, Anchor>()
  let interaction: Interaction | undefined
  const controller = new AbortController()
  const opts = { capture: true, passive: true, signal: controller.signal }
  window.addEventListener(
    'click',
    (event) => {
      interaction = { event, hit: target(event.target) }
    },
    opts,
  )
  for (const action of ['down', 'move', 'up', 'cancel'] as const) {
    window.addEventListener(
      `pointer${action}` as const,
      (event) => {
        if (action === 'down') {
          if (event.target instanceof Element && event.target.closest('[data-recorder]')) return
          pointers.set(event.pointerId, {
            hit: target(event.target),
            at: now(),
            stamp: event.timeStamp,
          })
        }
        const pointer = pointers.get(event.pointerId)
        if (!pointer) return
        interaction = { event, hit: pointer.hit }
        if (!nativeOnly) {
          const samples = action === 'move' && event.getCoalescedEvents?.()
          // A browser may use a different time origin. Keep raw sample deltas per pointer.
          for (const p of samples && samples.length ? samples : [event]) {
            push({
              action,
              pointer_id: event.pointerId,
              x_px: p.clientX,
              y_px: p.clientY,
              ts_ms: pointer.at + (p.timeStamp - pointer.stamp),
              pressure: p.pressure,
              ...pointer.hit,
            })
          }
        }
        if (action === 'up' || action === 'cancel') pointers.delete(event.pointerId)
      },
      opts,
    )
  }
  window.__LOOM_NATIVE_TOUCH__ = nativeSource(push)
  window.addEventListener(
    'cloth:event',
    ({ detail }) => {
      const interactive =
        /^(chat\.key_press|chat\.input_focus|chat\.msg_sent|swipe\.|card\.photo|card\.detail|interference\.dismissed)/.test(
          detail.event_type,
        )
      push({
        schema: 'arena.event.v1',
        event_type: detail.event_type,
        ts_ms: now(),
        payload: {
          ...(interactive ? interactionTarget(detail, pointers, interaction) : {}),
          ...detail.payload,
        },
      })
    },
    { signal: controller.signal },
  )
  return () => {
    controller.abort()
    pointers.clear()
    delete window.__LOOM_NATIVE_TOUCH__
  }
}
