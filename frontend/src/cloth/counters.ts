import type { Counts } from '../mobile/protocol'
import type { Batch, Point } from './events'

export const goals = [
  ['cards', '自然刷卡', 20],
  ['swipes', '有效拖拽', 20],
  ['replies', '聊天回复', 3],
  ['interruptions', '处理干扰', 1],
] as const

// A stroke can cross an HTTP batch and overlap other fingers. Only confirmed
// batches advance this local guide. The server evaluates the full recording.
export class SampleCounters {
  private active = new Map<number, { first: Point; last: number; distinct: number }>()
  readonly counts: Counts = { cards: 0, swipes: 0, replies: 0, interruptions: 0 }

  constructor(
    private readonly width: number,
    saved?: Partial<Counts>,
  ) {
    for (const [key] of goals) {
      const n = saved?.[key]
      if (n != null && Number.isSafeInteger(n) && n >= 0) this.counts[key] = n
    }
  }

  private validDrag(p: Point) {
    const id = p.pointer_id
    if (p.action === 'down') {
      this.active.set(id, { first: p, last: p.ts_ms, distinct: 1 })
      return false
    }
    const stroke = this.active.get(id)
    if (!stroke) return false
    if (p.action === 'cancel' || p.ts_ms - stroke.last > 5000) {
      this.active.delete(id)
      return false
    }
    if (p.ts_ms < stroke.last) return false
    if (p.ts_ms > stroke.last) stroke.distinct++
    stroke.last = p.ts_ms
    if (p.action !== 'up') return false
    this.active.delete(id)
    const duration = p.ts_ms - stroke.first.ts_ms
    const distance = Math.hypot(p.x_px - stroke.first.x_px, p.y_px - stroke.first.y_px)
    return (
      stroke.distinct >= 6 &&
      duration >= 80 &&
      duration <= 60_000 &&
      distance >= Math.max(12, this.width * 0.022)
    )
  }

  accept(batch: Batch) {
    const before = { ...this.counts }
    for (const point of batch.touch_points) if (this.validDrag(point)) this.counts.swipes++
    for (const { event_type, payload } of batch.ui_events) {
      if (event_type === 'swipe.decision') this.counts.cards++
      if (event_type === 'chat.msg_sent') this.counts.replies++
      if (event_type === 'interference.dismissed' && payload.success) this.counts.interruptions++
    }
    return goals.some(([k]) => this.counts[k] !== before[k])
  }
}
