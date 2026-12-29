import { useMemo, useSyncExternalStore } from 'react'
import { params } from './api/client'
const subscribe = (fn: () => void) => {
  window.addEventListener('hashchange', fn)
  return () => window.removeEventListener('hashchange', fn)
}
export type Section = 'home' | 'library' | 'lessons'
type Route =
  | Section
  | 'physical'
  | 'exam'
  | 'progress'
  | 'report'
  | 'connect'
  | 'record'
  | 'diff'
  | 'analyze'
  | 'result'
export function go(name: Route, data: Record<string, string | undefined> = {}, replace = false) {
  const hash = '#' + name + params(data)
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
  const section: Section =
    view === 'lessons' || args.get('from') === 'lessons'
      ? 'lessons'
      : view === 'library' ||
          view === 'diff' ||
          view === 'analyze' ||
          args.get('from') === 'library'
        ? 'library'
        : 'home'
  return { view, section, args }
}
export function useRoute() {
  const hash = useSyncExternalStore(subscribe, () => location.hash)
  return useMemo(() => readRoute(hash), [hash])
}
