import { useMemo, useSyncExternalStore } from 'react'
import { params } from './api/client'
const subscribe = (fn: () => void) => {
  window.addEventListener('hashchange', fn)
  return () => window.removeEventListener('hashchange', fn)
}
export type Section = 'home' | 'library' | 'lessons'
type Route =
  | Section
  | 'expert'
  | 'guide'
  | 'pair'
  | 'physical'
  | 'exam'
  | 'progress'
  | 'report'
  | 'connect'
  | 'record'
  | 'diff'
  | 'analyze'
  | 'result'
const desks = ['guide', 'expert', 'physical', 'exam']
const panels = ['progress', 'record', 'connect', 'report', 'result', 'diff', 'analyze', 'pair']

export function go(name: Route, data: Record<string, string | undefined> = {}, replace = false) {
  const { desk } = readRoute(location.hash)
  const overlay = panels.includes(name) && desk && !data.from?.match(/^(lessons|library)$/)
  const hash = '#' + name + params(overlay ? { ...data, from: 'home', back: desk } : data)
  if (replace) location.replace(hash)
  else location.hash = hash
}
export function readRoute(hash: string) {
  const [name, search] = hash.slice(1).split('?')
  const args = new URLSearchParams(search)
  const view =
    name === 'physical' && args.has('rid')
      ? 'result'
      : name === 'physical' && args.has('id')
        ? 'progress'
        : name
  const back = args.get('back') || ''
  const desk = desks.includes(view)
    ? hash.slice(1)
    : panels.includes(view) && desks.includes(back.split('?')[0])
      ? back
      : ''
  const section: Section =
    view === 'lessons' || args.get('from') === 'lessons'
      ? 'lessons'
      : view === 'library' ||
          ((view === 'diff' || view === 'analyze') && !desk) ||
          args.get('from') === 'library'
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
