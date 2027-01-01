import { lazy, Suspense, useEffect } from 'react'
import { Alert, Button, Grid, Steps } from 'antd'
import { ArrowLeftOutlined, ReloadOutlined } from '@ant-design/icons'
import {
  busy,
  useActivity,
  useExams,
  useJob,
  useLibrary,
  useSettings,
  useStart,
} from '../api/hooks'
import type { Run, Job } from '../api/types'
import { isHuman, isMachine } from '../archive/records'
import { Loading, total } from '../common'
import { go, useDeskRoute, useRoute } from '../navigation'
import { TaskStatus } from '../session/Live'
import { Recording } from './Recording'
import Workbench from './Workbench'
import './guided.css'

const Checkup = lazy(() => import('../insights/Checkup'))

export function previousMachine(runs: Run[], id: string) {
  const paper = runs.find((r) => r.run_id === id)
  if (!paper) return
  return runs
    .filter(
      (r) =>
        r.created_at_ms < paper.created_at_ms &&
        r.stroke_count > 0 &&
        !r.online &&
        r.role === 'loom_candidate' &&
        r.baseline_source === paper.baseline_source,
    )
    .sort((a, b) => b.created_at_ms - a.created_at_ms)[0]?.run_id
}

export function assessment(job?: Job) {
  return (job?.mode === 'capture' || job?.mode === 'gateway') && !!job.baseline
}

function Result({
  baseline,
  candidate,
  runs,
}: {
  baseline: string
  candidate: string
  runs: Run[]
}) {
  const start = useStart()
  const job = useJob()
  const last = previousMachine(runs, candidate)
  return (
    <div className="stack">
      <Checkup
        id={candidate}
        baseline={baseline}
        onOpen={() => go('report', { candidate, baseline })}
        onCompare={
          last && !busy(job.data)
            ? () => start.mutate({ mode: 'diff', candidate, baseline, previous: last })
            : undefined
        }
        comparing={start.isPending}
      />
      <div className="flow-nav again">
        <Button icon={<ArrowLeftOutlined />} onClick={() => go('home', { baseline })}>
          回到我的答卷
        </Button>
        <Button icon={<ReloadOutlined />} onClick={() => go('home', { baseline, step: 'machine' })}>
          用同一份标准卷再考
        </Button>
      </div>
    </div>
  )
}

function Setup({ base }: { base: Run }) {
  const exams = useExams(),
    cfg = useSettings()
  if (!exams.data || !cfg.data)
    return (
      <Loading
        error={exams.error || cfg.error}
        retry={() => {
          void exams.refetch()
          void cfg.refetch()
        }}
      />
    )
  return <Workbench base={base} exams={exams.data} cfg={cfg.data} />
}

// The underlying page owns the only steps. Report/phone drawers never change this state.
export default function Guided() {
  const { args, view } = useDeskRoute()
  const route = useRoute()
  const { xs } = Grid.useBreakpoint()
  const library = useLibrary()
  const job = useJob()
  const settings = useSettings()
  const recording = view === 'record'
  const requested = args.get('job')
  const task =
    assessment(job.data) && (requested === job.data?.id || busy(job.data)) ? job.data : undefined
  const runs = library.data?.runs ?? []
  const choices = runs.filter(isHuman)
  const id = task?.baseline ?? args.get('baseline') ?? args.get('id')
  const base = id
    ? choices.find((r) => r.run_id === id)
    : args.has('new') || recording
      ? undefined
      : (choices.find((r) => r.run_id === library.data?.default) ??
        choices.find((r) => r.stroke_count) ??
        choices[0])
  const candidate = args.get('candidate')
  const activity = useActivity(
    !task && !candidate ? base?.run_id : undefined,
    recording || !!base?.online,
  )
  const saved = activity.data
  const count = saved?.valid_swipes ?? 0
  const allowed =
    !!base &&
    !!saved &&
    !saved.online &&
    total(saved.slots) > 0 &&
    !activity.error &&
    (count >= 20 || args.get('partial') === String(count))
  const complete = !!candidate && !!base && runs.some((r) => r.run_id === candidate && isMachine(r))
  const active = task && task.phase !== 'failed'
  const step = active
    ? task.phase === 'grading' || task.phase === 'done'
      ? 2
      : 1
    : complete || (candidate && library.isFetching)
      ? 2
      : args.get('step') === 'machine' && allowed
        ? 1
        : 0
  useEffect(() => {
    if (route.view !== 'home' || !task?.baseline) return
    // Rejoin an active assessment even when the user enters through the bare home URL.
    if (busy(task) && requested !== task.id)
      go('home', { baseline: task.baseline, job: task.id }, true)
    // Resolve the pair through the library, including the case where it was later deleted.
    if (task.phase === 'done' && task.candidate)
      go('home', { baseline: task.baseline, candidate: task.candidate }, true)
  }, [route.view, requested, task])
  const reset = <Button onClick={() => go('home', {}, true)}>重新选择答卷</Button>
  function body() {
    if (active && task)
      return (
        <>
          <TaskStatus job={task} slotCount={settings.data?.slots.length ?? 0} />
          {job.error && <Alert type="warning" message="进度更新中断，正在重新连接。" />}
        </>
      )
    if (task?.phase === 'failed')
      return (
        <Alert
          type="error"
          showIcon
          message={task.error}
          action={
            <Button onClick={() => go('home', { baseline: task.baseline }, true)}>返回答卷</Button>
          }
        />
      )
    if (requested)
      return !job.data || job.isFetching ? (
        <Loading error={job.error} retry={() => void job.refetch()} />
      ) : (
        <Alert message="本次任务已结束或服务已重启，请到考卷档案查看记录。" action={reset} />
      )
    if (
      !library.data ||
      (((id && !base) || (candidate && !complete)) && (library.isFetching || library.error))
    )
      return <Loading error={library.error} retry={() => void library.refetch()} />
    if ((id && !base) || (candidate && !complete))
      return <Alert message="这份答卷不可用，请检查是否已删除。" action={reset} />
    if (complete && candidate && base)
      return <Result baseline={base.run_id} candidate={candidate} runs={runs} />
    if (base && !saved && !activity.error) return <Loading />
    if (step === 1 && base) return <Setup base={base} />
    return (
      <>
        {activity.error && (
          <Alert
            type="warning"
            message="无法核对样本数量，请重新检查。"
            action={<Button onClick={() => void activity.refetch()}>重试</Button>}
          />
        )}
        <Recording
          choices={choices}
          base={base}
          defaultId={library.data.default}
          activity={activity.error ? undefined : saved}
          recording={recording}
        />
      </>
    )
  }
  return (
    <section className="workflow" data-step={step + 1}>
      <div className="heading">
        <div>
          <h1>仿人评测</h1>
          <p>你和机器做同一份卷子。你的操作是标准答案，考官只给机器评分。</p>
        </div>
      </div>
      <div className="flow-shell">
        <div className="progress-header">
          <Steps
            current={step}
            status={complete && !active ? 'finish' : 'process'}
            size={xs ? 'small' : 'default'}
            items={[{ title: '我的答卷' }, { title: '机器作答' }, { title: '考官阅卷与体检单' }]}
          />
        </div>
        <div className="flow-body reveal" key={step}>
          <Suspense fallback={<Loading />}>{body()}</Suspense>
        </div>
      </div>
    </section>
  )
}
