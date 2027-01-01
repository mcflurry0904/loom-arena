import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { App } from 'antd'
import { client } from './client'
import { problem } from './http'
import { go, readRoute } from '../navigation'
import type { Job, PhysicalStart, Start } from './types'
export const busy = (j?: Job) => !!j?.id && j.phase !== 'done' && j.phase !== 'failed'
// Hall owns the timer. Panels observe the same query without adding extra timers.
export const useJob = (watch = false) =>
  useQuery({
    queryKey: ['job'],
    queryFn: ({ signal }) => client.job(signal),
    refetchInterval: watch ? (q) => (busy(q.state.data) ? 520 : 30000) : false,
  })
export const useSettings = () =>
  useQuery({
    queryKey: ['settings'],
    queryFn: ({ signal }) => client.settings(signal),
    staleTime: 60000,
  })
export const useEnvironment = (checking = false) =>
  useQuery({
    queryKey: ['environment'],
    queryFn: ({ signal }) => client.environment(signal),
    refetchInterval: checking ? 5000 : 60000,
  })
export const useLibrary = () =>
  useQuery({
    queryKey: ['library'],
    queryFn: ({ signal }) => client.library(signal),
    refetchInterval: 60000,
  })
export const useExams = () =>
  useQuery({ queryKey: ['exams'], queryFn: ({ signal }) => client.exams(signal), staleTime: 60000 })
export const useArchive = () =>
  useQuery({
    queryKey: ['archive'],
    queryFn: ({ signal }) => client.archive(signal),
    refetchInterval: 60000,
  })
export const usePhones = (watching = false) =>
  useQuery({
    queryKey: ['phones'],
    queryFn: ({ signal }) => client.phones(signal),
    refetchInterval: watching ? 1250 : 30000,
  })
export const useActivity = (id?: string, live = false) =>
  useQuery({
    queryKey: ['activity', id],
    queryFn: ({ signal }) => client.activity(id!, signal),
    enabled: !!id,
    refetchInterval: (q) => (live || q.state.data?.online ? 1200 : false),
  })
export function useRefresh() {
  const cache = useQueryClient()
  return () =>
    Promise.all(
      ['library', 'archive', 'activity'].map((k) => cache.invalidateQueries({ queryKey: [k] })),
    )
}
export function useAction<T, V>(action: (data: T) => Promise<V>, success?: (v: V) => void) {
  const { message } = App.useApp()
  return useMutation({
    mutationFn: action,
    retry: false,
    onSuccess: success,
    onError: (error) => {
      void message.error(problem(error))
    },
  })
}
export function useStart() {
  const cache = useQueryClient()
  return useAction(
    (data: Start | PhysicalStart) => ('exam' in data ? client.physical(data) : client.start(data)),
    async (job) => {
      await cache.cancelQueries({ queryKey: ['job'] })
      cache.setQueryData(['job'], job)
      const route = readRoute(location.hash)
      if ((job.mode === 'capture' || job.mode === 'gateway') && route.view === 'home') {
        go('home', { baseline: job.baseline, job: job.id }, true)
      } else {
        go('progress', { id: job.id, from: route.section }, route.view !== route.section)
      }
    },
  )
}
