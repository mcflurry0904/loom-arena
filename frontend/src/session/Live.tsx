import { useEffect } from 'react'
import { Alert, Button, Progress, Steps } from 'antd'
import { useAction, useJob, useSettings } from '../api/hooks'
import { client } from '../api/client'
import type { Job, Feedback } from '../api/types'
import { go, useRoute, useDeskRoute } from '../navigation'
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
export default function Live({ id }: { id: string }) {
  const { data: job, error, isFetching } = useJob()
  const cfg = useSettings().data
  const stop = useAction(() => client.stop(id))
  const { section: from } = useRoute()
  const setup = useDeskRoute()
  const pk = setup.view === 'guide' && setup.args.get('task') === 'pk'
  const human = setup.args.get('human') || undefined
  useEffect(() => {
    if (job?.id !== id || job.phase !== 'done') return
    if (pk && job.run_id && job.mode === 'physical' && job.exam === 'puppet_human_mirror') {
      if (job.execution === 'human_mirror') go('guide', { task: 'pk', human: job.run_id }, true)
      else if (human) go('pair', { rid: job.run_id, human }, true)
      else go('result', { rid: job.run_id, from }, true)
      return
    }
    if (job.run_id) go('result', { rid: job.run_id, from }, true)
    else
      go(
        'report',
        { candidate: job.candidate, previous: job.previous, baseline: job.baseline, from },
        true,
      )
  }, [from, id, job, pk, human])
  if (error || !job || !cfg) return <Loading error={error} />
  if (job.id !== id)
    return isFetching ? (
      <Loading />
    ) : (
      <Alert type="warning" message="当前任务已变更，请在档案里查看结果。" />
    )
  if (job.phase === 'failed') return <Alert message={job.error} type="error" showIcon />
  const m = metrics(job, cfg.slots.length)
  const running = job.phase === 'running'
  const remaining = job.duration ? Math.ceil(job.duration - (job.elapsed ?? 0)) : 0
  return (
    <div className="stack progress">
      <Steps
        size="small"
        current={job.phase === 'preparing' ? 0 : running ? 1 : job.phase === 'grading' ? 2 : 3}
        items={['准备', '采集', '评分', '归档'].map((title) => ({ title }))}
      />
      <div className="row">
        <h2 aria-live="polite">
          {job.phase === 'grading'
            ? '正在评分'
            : !running
              ? '正在准备'
              : (job.current?.label ??
                (job.mode === 'demo' ? '正在模拟第 ' + (m.value + 1) + ' 种策略' : '正在记录动作'))}
        </h2>
        <b>
          {running &&
            (job.duration
              ? '剩余 ' + Math.max(remaining, 0) + ' 秒'
              : m.max
                ? m.value + ' / ' + m.max
                : '')}
        </b>
      </div>
      {running && !!m.max && <Progress percent={m.percent} showInfo={false} />}
      <Slots slots={m.slots} />
      <small>
        {total(m.slots)} {job.mode === 'physical' ? '题完成' : '次动作'}{' '}
        可关闭面板，在工作台重新查看进度。
      </small>
      {running && job.mode === 'capture' && (
        <Button onClick={() => stop.mutate(undefined)} loading={stop.isPending}>
          提前结束并评分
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
    </div>
  )
}
