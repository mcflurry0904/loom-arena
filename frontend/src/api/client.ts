import { prefix, request } from './http'
import type {
  Run,
  Library,
  Settings,
  Environment,
  Entry,
  Exam,
  Phone,
  Job,
  Activity,
  Start,
  PhysicalStart,
  Remote,
  Audit,
} from './types'
export const enc = encodeURIComponent
export function params(data: Record<string, string | undefined>) {
  const result = new URLSearchParams()
  for (const [k, v] of Object.entries(data)) if (v) result.set(k, v)
  const s = result.toString()
  return s ? '?' + s : ''
}
const query = <T>(route: string, signal?: AbortSignal) => request<T>(prefix + route, { signal })
const change = <T>(route: string, body?: unknown, method = 'POST') =>
  request<T>(route.startsWith('/') ? route : prefix + route, {
    method,
    body: JSON.stringify(body),
    headers: { 'Content-Type': 'application/json' },
  })
export const client = {
  settings: (s?: AbortSignal) => query<Settings>('settings', s),
  environment: (s?: AbortSignal) => query<Environment>('environment', s),
  library: (s?: AbortSignal) => query<Library>('library', s),
  archive: (s?: AbortSignal) => query<Entry[]>('exam-results', s),
  exams: (s?: AbortSignal) => query<Exam[]>('exams', s),
  phones: (s?: AbortSignal) => query<Phone[]>('phones', s),
  job: (s?: AbortSignal) => query<Job>('jobs', s),
  activity: (id: string, s?: AbortSignal) =>
    query<Activity>('activity' + params({ run_id: id }), s),
  create: (name: string) =>
    change<Pick<Run, 'run_id'>>('/api/v1/runs', {
      name,
      role: 'human_baseline',
      baseline_source: 'recorded_human',
    }),
  switchPhone: (slot: string, mode: Remote, run_id?: string) =>
    change<void>('phones/' + enc(slot) + '/switch', { mode, run_id }),
  edit: (id: string, body: { name?: string; make_default?: boolean }) =>
    change<void>('runs/' + enc(id), body, 'PATCH'),
  remove: (id: string) => change<void>('runs/' + enc(id), undefined, 'DELETE'),
  removeExam: (id: string) => change<void>('exam-results/' + enc(id), undefined, 'DELETE'),
  renameExam: (id: string, name: string) =>
    change<void>('exam-results/' + enc(id), { name }, 'PATCH'),
  start: (data: Start) => change<Job>('jobs', data),
  physical: (data: PhysicalStart) => change<Job>('physical', data),
  audit: () => change<Audit>('self-audit'),
  stop: (id: string) => change<void>('jobs/' + enc(id) + '/stop'),
}
export const resultPath = (id: string, ext = 'html') =>
  prefix + 'exam-results/' + enc(id) + '.' + ext
