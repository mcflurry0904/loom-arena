import type { NativeTouch, Pair } from './protocol'

/** The shell supplies screen pixels. Hit-testing and PointerEvent use viewport CSS pixels. */
export function nativeContact(p: NativeTouch, resolution?: Pair) {
  const [w, h] = p.screen_px ?? resolution ?? [innerWidth, innerHeight]
  if (!(w > 0 && h > 0 && Number.isFinite(w + h))) return
  const sx = innerWidth / w
  const sy = innerHeight / h
  const x_px = (p.x_px ?? p.x ?? NaN) * sx
  const y_px = (p.y_px ?? p.y ?? NaN) * sy
  if (!Number.isFinite(x_px + y_px)) return

  // Principal axes have no known orientation. Preserve their ratio and scale area by sx * sy.
  const scale = Math.sqrt(sx * sy)
  const a = (p.touchMajor ?? p.touch_major ?? 0) * scale
  const b = (p.touchMinor ?? p.touch_minor ?? 0) * scale
  if (!(a > 0 && b > 0 && Number.isFinite(a + b))) return { x_px, y_px }
  return { x_px, y_px, touch_major: Math.max(a, b), touch_minor: Math.min(a, b) }
}
