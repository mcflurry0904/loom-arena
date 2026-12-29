/** Phone-side fields on /ws/mobile. Coordinates and dimensions use CSS pixels. */
export type Mode = 'mobile' | 'puppet' | 'cloth'
export type Destination = Mode | 'swipe' | 'chat'
export type Counts = Record<'cards' | 'swipes' | 'replies' | 'interruptions', number>
export type Pair = [number, number]
export type Action = 'down' | 'move' | 'up' | 'cancel'
export type Status = 'PASS' | 'WARN' | 'FAIL'

export interface NativeTouch {
  action: Action
  pointer_id?: number
  pointerId?: number
  x_px?: number
  y_px?: number
  x?: number
  y?: number
  ts_ms?: number
  t_client_ms?: number
  touch_major?: number
  touch_minor?: number
  touchMajor?: number
  touchMinor?: number
  pressure?: number
  screen_px?: Pair
}

export type NativeInput = NativeTouch | NativeTouch[] | { events: NativeTouch[]; screen_px?: Pair }

declare global {
  interface Window {
    LOOM_USE_NATIVE?: boolean
    LOOM_ARENA_CONFIG?: {
      native_only?: boolean
      api_base?: string
      role?: string
      session_type?: string
      scene?: string
      run_id?: string
      slot_id?: string
      account_id?: string
      device_kind?: string
    }
    __LOOM_NATIVE_TOUCH__?: (input: NativeInput) => void
    __LOOM_CLOTH_SETTINGS__?: {
      enabled: boolean
      default_probability: number
      types: string[]
    }
    loomFinish?: () => Promise<boolean>
  }
}

export interface Sample {
  action: Action
  pointer_id: number
  x_px: number
  y_px: number
  ts_ms: number
  pressure?: number
  touch_major?: number
  touch_minor?: number
  native?: boolean
}

export type Upload =
  { type: 'touch_batch'; trace: string; events: Sample[] } | { type: 'checklist'; counts: Counts }

export type Handshake =
  | {
      type: 'hello'
      mode: Mode
      slot_id: string
      width: number
      height: number
      dpr: number
      run_id: string
    }
  | { type: 'sync_pong'; seq: number; b: number; c: number }

export interface Prompt {
  type: 'step_prompt'
  trace: string
  exam: string
  mode: 'human_mirror' | 'puppet_phone'
  step: number
  total: number
  module: 'timing_solenoid' | 'grid_accuracy' | 'swipe_fidelity' | 'backlash' | 'relay'
  label: string
  direction: '' | 'x+' | 'x-' | 'y+' | 'y-'
  screen: Pair
  count: number
  intent: { phone_id: string } & (
    | { type: 'tap'; pixel_xy: Pair; dwell_ms: number }
    | { type: 'swipe'; start_px: Pair; end_px: Pair; duration_ms: number }
  )
}

export interface Feedback {
  type: 'step_feedback'
  trace: string
  step: number
  total: number
  status: Status
  anomalies: string[]
  error_px: number | null
  frechet_px: number | null
  dwell_error_ms: number | null
}

export type Message =
  | { type: 'sync_ready'; slot_id: string; rounds: number; rtt_ms: number }
  | { type: 'offline'; detail: string }
  | { type: 'exam_end'; detail: string }
  | Prompt
  | Feedback

export type ServerMessage =
  | Exclude<Message, { type: 'offline' }>
  | { type: 'switch_mode'; mode: Destination; run_id?: string | null }
  | { type: 'sync_ping'; seq: number; a: number }
