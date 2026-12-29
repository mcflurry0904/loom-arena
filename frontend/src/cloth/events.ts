export type Box = [number, number, number, number]
export type Decision = 'like' | 'nope' | 'superlike'

interface Interference {
  kind: string
  interference_id: string
}

// Scenes own only this browser vocabulary. Transport metadata is added by the SDK.
interface Events {
  'card.shown': {
    card_id: string
    bio_length: number
    photo_count: number
    tag_count: number
    complexity_score: number
  }
  'card.photo_switch': { card_id: string; photo_index: number; direction: 'prev' | 'next' }
  'card.detail_toggle': { card_id: string; expanded: boolean }
  'swipe.decision': {
    card_id: string
    decision: Decision
    trigger: 'drag' | 'button'
    dwell_before_decision_ms: number
    card_complexity: number
  }
  'swipe.rebound': { card_id: string; drag_distance_px: number }
  'chat.input_focus': { read_latency_ms: number | null }
  'chat.msg_received': { msg_id: string; char_count: number; is_question: boolean }
  'chat.msg_sent': {
    msg_id: string
    char_count: number
    compose_duration_ms: number
    backspace_count: number
    reply_to_char_count: number | null
  }
  'chat.key_press': {
    key: string
    is_backspace: boolean
    key_center_px: [number, number] | null
    target_bbox_px: Box | null
    hold_ms: number | null
    flight_ms: number | null
    prev_key_dist_px: number | null
  }
  'chat.scroll': { delta_y_px: number }
  'interference.shown': Interference & { dismiss_bbox_px: Box }
  'interference.dismissed': Interference & { reaction_ms: number; success: boolean }
}

export function emit<K extends keyof Events>(event_type: K, payload: Events[K]) {
  window.dispatchEvent(new CustomEvent('cloth:event', { detail: { event_type, payload } }))
}

export type Preferences = NonNullable<Window['__LOOM_CLOTH_SETTINGS__']>
export type Hit = { target_id?: string; target_bbox_px?: Box }
export type Point = Hit & {
  action: 'down' | 'move' | 'up' | 'cancel'
  pointer_id: number
  x_px: number
  y_px: number
  ts_ms: number
  touch_major?: number
  touch_minor?: number
  pressure?: number
}

// External scenes may also send custom events and specify the originating pointer.
interface PointerAssociation {
  pointer_id?: number
  pointerId?: number
}
interface Detail extends PointerAssociation {
  event_type: string
  payload: Record<string, unknown> & PointerAssociation
}
export interface UiEvent {
  schema: 'arena.event.v1'
  event_type: string
  ts_ms: number
  payload: Detail['payload']
}
export interface Batch {
  touch_points: (Point & { session_id: string })[]
  ui_events: (UiEvent & { session_id: string })[]
}

declare global {
  interface WindowEventMap {
    'cloth:event': CustomEvent<Detail>
    'cloth:settings': CustomEvent<Preferences>
    'cloth:inject': CustomEvent<Interference>
    'loom:recording': CustomEvent<{ run_id: string }>
    'loom:recorded': CustomEvent<Batch>
  }
}
