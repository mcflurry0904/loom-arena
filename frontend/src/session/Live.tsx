import { useEffect, useState } from 'react'
import { Alert, Button, Progress, Spin } from 'antd'
import { useAction, useJob, useSettings } from '../api/hooks'
import { client } from '../api/client'
import type { Job, Feedback } from '../api/types'
import { go, useRoute } from '../navigation'
import { total, Loading } from '../common'
import { Slots } from './Slots'
export function metrics(job: Job, slotCount: number) {
  const events = job.events ?? []
  const results = events.filter((e): e is Feedback => e.type === 'step_feedback')
  const physical = job.mode === 'physical',
    demo = job.mode === 'demo'
  const slots = { ...job.slots }
  if (physical)
    for (const event of events) {
      if (event.type === 'step_prompt') {
        const key = event.intent.phone_id
        slots[key] = (slots[key] ?? 0) + Number(results.some((r) => r.trace === event.trace))
      }
    }
  const max = physical
    ? job.current?.total
    : demo
      ? 2
      : job.duration || slotCount * (job.target ?? 0)
  const value = physical
    ? results.length
    : demo
      ? Number(!!job.previous)
      : job.duration
        ? (job.elapsed ?? 0)
        : total(slots)
  return {
    slots,
    value,
    max,
    results,
    percent: max ? Math.min(100, Math.floor((value / max) * 100)) : 0,
  }
}
// Keep time moving locally between snapshots. Server elapsed time also restores a refreshed page.
export function Elapsed({ job }: { job: Job }) {
  const [elapsed, setElapsed] = useState(job.total_elapsed ?? 0)
  useEffect(() => {
    const start = performance.now()
    const seconds = job.total_elapsed ?? 0
    const timer = window.setInterval(
      () => setElapsed((last) => Math.max(last, seconds + (performance.now() - start) / 1000)),
      100,
    )
    return () => clearInterval(timer)
  }, [job.total_elapsed])
  return <time className="elapsed">已用 {elapsed.toFixed(1)} 秒</time>
}
export function phaseLabel(job: Job) {
  if (job.phase === 'preparing') return '正在准备'
  if (job.phase === 'done') return '正在打开结果'
  if (job.mode === 'self-audit') return '考官自检中'
  if (job.phase === 'grading' || job.mode === 'analyze' || job.mode === 'diff') return '考官阅卷中'
  if (job.mode === 'demo' || job.mode === 'sim_local') return '正在模拟作答'
  return job.mode === 'physical' ? '正在采集触点' : '正在记录机器动作'
}

export function TaskStatus({ job, slotCount }: { job: Job; slotCount: number }) {
  const stop = useAction(() => client.stop(job.id!))
  const m = metrics(job, slotCount)
  const capturing =
    job.phase === 'running' && ['capture', 'physical', 'gateway'].includes(job.mode ?? '')
  const remaining = Math.max(0, Math.ceil((job.duration ?? 0) - (job.elapsed ?? 0)))
  const detail = capturing && job.current ? job.current.label : job.detail
  return (
    <div className="stack progress" aria-busy="true" data-phase={job.phase}>
      <div className="task-status">
        <Spin size="large" aria-label="任务进行中" />
        <div aria-live="polite">
          <h2>{phaseLabel(job)}</h2>
          <p>{detail || (capturing ? '正在接收设备数据' : '正在处理本次任务，请稍候…')}</p>
        </div>
        <Elapsed key={job.id} job={job} />
      </div>
      {capturing ? (
        <>
          <div className="row">
            <small>
              {total(m.slots)} {job.mode === 'physical' ? '题完成' : '次动作'}
            </small>
            <b>
              {job.duration ? '剩余 ' + remaining + ' 秒' : m.max ? m.value + ' / ' + m.max : ''}
            </b>
          </div>
          {!!m.max && <Progress status="active" percent={m.percent} showInfo={false} />}
          <Slots slots={m.slots} />
          {job.mode === 'capture' && (
            <Button
              onClick={() => stop.mutate(undefined)}
              loading={stop.isPending || stop.isSuccess}
              disabled={stop.isSuccess}
            >
              {stop.isSuccess ? '正在保存已录动作' : '提前结束并评分'}
            </Button>
          )}
          {m.results
            .slice()
            .reverse()
            .map((e) => (
              <div key={e.trace} className="step live-event">
                <b>{e.step}</b>
                <span>落点偏差 {e.error_px?.toFixed(1) ?? '—'} px</span>
                <small>
                  {e.frechet_px != null
                    ? '轨迹 ' + e.frechet_px.toFixed(1) + ' px'
                    : '时差 ' + (e.dwell_error_ms?.toFixed(1) ?? '—') + ' ms'}
                </small>
                <span className={'grade ' + e.status}>{e.status}</span>
              </div>
            ))}
        </>
      ) : (
        <div className="busy-track" aria-hidden="true" />
      )}
    </div>
  )
}

// Secondary jobs reuse the same feedback as the main assessment, with no extra stepper.
export default function Live({ id }: { id: string }) {
  const { data: job, error, isFetching, refetch } = useJob()
  const cfg = useSettings().data
  const { args } = useRoute()
  const mirror = args.get('experiment') === 'mirror'
  const human = args.get('human') || undefined
  useEffect(() => {
    if (job?.id !== id || job.phase !== 'done') return
    if (mirror && job.run_id && job.mode === 'physical') {
      if (job.execution === 'human_mirror')
        go('mirror', { exam: job.exam, human: job.run_id }, true)
      else if (human) go('pair', { rid: job.run_id, human }, true)
      else go('result', { rid: job.run_id }, true)
    } else if (job.run_id)
      go('result', { rid: job.run_id, kind: job.mode === 'self-audit' ? 'audit' : undefined }, true)
    else
      go(
        'report',
        { candidate: job.candidate, previous: job.previous, baseline: job.baseline },
        true,
      )
  }, [id, job, mirror, human])
  if (!job) return <Loading error={error} retry={() => void refetch()} />
  if (job.id !== id)
    return isFetching ? (
      <Loading />
    ) : (
      <Alert type="warning" message="当前任务已变更，请在档案里查看结果。" />
    )
  if (job.phase === 'failed') return <Alert message={job.error} type="error" showIcon />
  return (
    <div className="stack">
      <TaskStatus job={job} slotCount={cfg?.slots.length ?? 0} />
      {error ? (
        <Alert type="warning" message="进度更新中断，正在重新连接。" />
      ) : (
        <small>关闭面板后任务会继续。点击页面上方的任务提示可返回。</small>
      )}
    </div>
  )
}
