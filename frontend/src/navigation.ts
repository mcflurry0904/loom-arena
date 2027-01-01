import { useMemo, useSyncExternalStore } from 'react'
import { params } from './api/client'

const subscribe = (fn: () => void) => {
  window.addEventListener('hashchange', fn)
  return () => window.removeEventListener('hashchange', fn)
}
export const sections = {
  home: '仿人评测',
  hardware: '硬件校准',
  library: '考卷档案',
  lessons: '公式实验室',
} as const
export type Section = keyof typeof sections
const panels = [
  'progress',
  'connect',
  'report',
  'result',
  'diff',
  'analyze',
  'pair',
  'mirror',
  'simulation',
] as const
type Route = Section | (typeof panels)[number] | 'record' | 'exam' | 'physical'
const isPanel = (view: string) => panels.some((p) => p === view)
const isPage = (path: string) => {
  const name = path.split('?')[0]
  return Object.hasOwn(sections, name) || name === 'record'
}

// Overlay changes preserve one underlying page, including the actual assessment and archive tab.
export function go(name: Route, data: Record<string, string | undefined> = {}, replace = false) {
  const { desk, view, args, section } = readRoute(location.hash)
  if (name === 'exam') name = 'simulation'
  if (name === 'physical') name = data.mode === 'human_mirror' ? 'mirror' : 'hardware'
  if (isPanel(name)) {
    const back =
      data.from && data.from !== section && isPage(data.from) ? data.from : desk || section
    data = { ...data, back }
    if (name === 'progress' && view === 'mirror') {
      data.human = args.get('human') || undefined
      data.experiment = 'mirror'
    }
  }
  if (name === 'lessons' && (view === 'report' || view === 'result'))
    data = { ...data, returnTo: location.hash.slice(1) }
  const hash = '#' + name + params(data)
  if (replace) location.replace(hash)
  else location.hash = hash
}

export function readRoute(hash: string) {
  const [name, search] = hash.slice(1).split('?')
  const args = new URLSearchParams(search)
  // Older physical-report bookmarks still resolve to the same saved results.
  const view =
    name === 'physical'
      ? args.has('rid')
        ? 'result'
        : args.has('id')
          ? 'progress'
          : 'hardware'
      : name || 'home'
  const back = args.get('back') || ''
  const desk = isPage(view)
    ? view === name
      ? hash.slice(1)
      : view
    : isPanel(view) && isPage(back)
      ? back
      : ''
  const owner = (desk || (isPanel(view) && args.get('from')) || '').split('?')[0]
  const section: Section = Object.hasOwn(sections, owner)
    ? (owner as Section)
    : !desk && (view === 'diff' || view === 'analyze')
      ? 'library'
      : 'home'
  return { view, section, args, desk }
}

export function useDeskRoute() {
  const route = useRoute()
  return useMemo(() => (route.desk ? readRoute('#' + route.desk) : route), [route])
}
export function useRoute() {
  const hash = useSyncExternalStore(subscribe, () => location.hash)
  return useMemo(() => readRoute(hash), [hash])
}
