export type Role = 'human_baseline' | 'loom_candidate'
export type Verdict = 'PASS' | 'WARN' | 'FAIL' | 'HIGH_RISK' | 'insufficient_data'
export interface Run {
  run_id: string
  name: string
  role: Role
  baseline_source: string
  created_at_ms: number
  stroke_count: number
  online: boolean
  report?: { score: number | null; verdict: Verdict; baseline: string } | null
}
export interface Library {
  runs: Run[]
  default: string | null
  valid_swipes?: number
}
export interface Settings {
  hosts: string[]
  local_only: boolean
  slots: string[]
  port: number
  actions: number
}
export interface Environment {
  stage: string[]
  gateway: 'offline' | 'busy' | 'ready' | 'nonvirtual'
  hardware_ready?: boolean
}
export type PhysicalMode = 'offline_replay' | 'human_mirror' | 'virtual_stage' | 'puppet_phone'
export type CaptureMode = 'capture' | 'sim_local' | 'gateway'
export type Remote = 'mobile' | 'puppet' | 'swipe' | 'chat'
export interface Entry {
  run_id: string
  title: string
  created: number
  kind: 'physical' | 'human_mirror' | 'audit'
  mode: PhysicalMode
  exam_id: string
  verdict: Verdict
  provenance: 'virtual_stage' | 'production_live' | 'probe_or_synthetic_ref'
}
export interface Exam {
  id: string
  title: string
  purpose: string
  seconds: number
  kind: 'physical' | 'behavioral'
  difficulty: string
  focus: string[]
  steps: {
    label: string
    start: [number, number]
    end: [number, number] | null
    duration_ms: number
    count: number
    interval_ms: number
  }[]
}
export interface Prompt {
  type: 'step_prompt'
  trace: string
  exam: string
  label: string
  step: number
  total: number
  intent: { phone_id: string; pixel_xy?: number[]; start_px?: number[]; end_px?: number[] }
  screen: [number, number]
}
export interface Feedback {
  type: 'step_feedback'
  trace: string
  step: number
  total: number
  error_px: number | null
  dwell_error_ms: number | null
  frechet_px: number | null
  status: Verdict
  anomalies: string[]
}
export interface Phone {
  mode: 'mobile' | 'cloth' | 'puppet'
  slot_id: string
  run_id: string
  width: number
  height: number
  rtt_ms: number
  rounds: number
  counts: Partial<Record<'cards' | 'swipes' | 'replies' | 'interruptions', number>>
  step: Partial<Prompt>
}
export interface Activity {
  slots: Record<string, number>
  online: number
  ended: boolean
  sessions: number
  valid_swipes: number
}
export type Start =
  | { mode: 'demo' | 'self-audit' }
  | {
      mode: CaptureMode
      baseline: string
      name?: string
      exam_id: string
      duration?: number
      actions?: number
      weaver_port?: number
      strategy?: string
    }
  | {
      mode: 'diff' | 'analyze'
      baseline: string
      candidate: string
      previous?: string
      exam_id?: string
    }
export interface PhysicalStart {
  mode: PhysicalMode
  exam: string
  slot_id: string
}
export interface Job {
  detail?: string
  total_elapsed?: number
  id?: string
  mode?: Start['mode'] | 'physical'
  phase?: 'preparing' | 'running' | 'grading' | 'done' | 'failed'
  duration?: number
  elapsed?: number
  target?: number
  slots?: Record<string, number>
  candidate?: string
  previous?: string
  baseline?: string
  run_id?: string
  error?: string
  execution?: PhysicalMode
  exam?: string
  current?: Prompt
  events?: (Prompt | Feedback)[]
}
export interface Audit {
  run_id: string
  matrix: { tp: number; fn: number; tn: number; fp: number; inconclusive: number }
  verdict: Verdict
}
