import { lazy, Suspense, useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Button, Drawer, Popover } from 'antd'
import {
  AppstoreOutlined,
  FolderOpenOutlined,
  FunctionOutlined,
  ScanOutlined,
  DesktopOutlined,
  RightOutlined,
} from '@ant-design/icons'
import { useArchive, useEnvironment, useJob, useLibrary, usePhones, busy } from './api/hooks'
import { go, useRoute, useDeskRoute } from './navigation'
import { prefix } from './api/http'
import { params, resultPath } from './api/client'
import { human, Loading, title } from './common'
import { Boundary } from './Boundary'
import { Guide, HelpTerm } from './Guide'
import { indicator } from './workbench/readiness'
import Guided from './workbench/Guided'
import PhoneDesk from './session/PhoneDesk'
const Archive = lazy(() => import('./archive/Archive'))
const Compare = lazy(() => import('./archive/Compare'))
const FileView = lazy(() => import('./archive/Compare').then((m) => ({ default: m.FileView })))
const Lessons = lazy(() => import('./insights/Lessons'))
const Report = lazy(() => import('./insights/Report'))
const Pair = lazy(() => import('./workbench/Pair'))
const Live = lazy(() => import('./session/Live'))

function Header() {
  const { section } = useRoute()
  const [inspecting, setInspecting] = useState(false)
  const environment = useEnvironment(inspecting)
  const phones = usePhones(inspecting)
  const env = environment.isError ? undefined : environment.data
  const online = phones.isError ? undefined : phones.data
  const { data } = useLibrary()
  const base = data?.runs.find((r) => r.run_id === data.default)
  const { rack, connected } = indicator(env, online?.length || 0)
  const count = env?.stage.length
  return (
    <header className="bar">
      <div className="wrap header-row">
        <a href="#home" className="brand">
          <img src="/mark.svg" alt="" />
          Loom Arena
        </a>
        <nav aria-label="主导航">
          <a href="#home" aria-current={section === 'home' ? 'page' : undefined}>
            <AppstoreOutlined />
            考试工作台
          </a>
          <a href="#library" aria-current={section === 'library' ? 'page' : undefined}>
            <FolderOpenOutlined />
            考卷档案
          </a>
          <a href="#lessons" aria-current={section === 'lessons' ? 'page' : undefined}>
            <FunctionOutlined />
            公式实验室
          </a>
        </nav>
        <div className="tools">
          <Guide />
          <Popover
            open={inspecting}
            onOpenChange={(open) => {
              setInspecting(open)
              if (open) {
                void environment.refetch()
                void phones.refetch()
              }
            }}
            trigger="click"
            placement="bottomRight"
            title="考场环境"
            content={
              <div className="env">
                <div className="row">
                  <span>手机终端</span>
                  <b>
                    {phones.error
                      ? '无法读取'
                      : online?.length
                        ? online.length + ' 台在线'
                        : '未连接'}
                  </b>
                </div>
                <div className="row">
                  <span>3D 虚拟舞台</span>
                  <b>{!env ? '检查中' : count ? count + ' 台在线' : '未连接'}</b>
                </div>
                {!count && <code>virtual-loom serve --preset matrix_8</code>}
                <div className="row">
                  <span>动作网关</span>
                  <b>{environment.error ? '无法读取' : rack}</b>
                </div>
                {env?.gateway === 'offline' && <code>loom-gateway serve --preset virtual</code>}
                <div className="row">
                  <span>
                    默认真人标准卷
                    <HelpTerm term="baseline" />
                  </span>
                  <b>{base ? title(base) : '待设置'}</b>
                </div>
                <small>
                  有效滑动 {data?.valid_swipes ?? 0}/20{' '}
                  {(data?.valid_swipes ?? 0) < 20
                    ? 'ML 还差 ' + (20 - (data?.valid_swipes ?? 0)) + ' 条'
                    : 'ML 数量达标'}
                </small>
                <Button
                  size="small"
                  onClick={() => {
                    setInspecting(false)
                    go('record', { id: base?.run_id, from: section })
                  }}
                >
                  {base ? '继续补录' : '选择或录制标准卷'}
                </Button>
              </div>
            }
          >
            <Button type="text" id="environment" aria-label="环境状态" icon={<DesktopOutlined />}>
              <span className="env-label">环境状态</span>{' '}
              <i className={connected ? 'dot connected' : 'dot'} />
            </Button>
          </Popover>
          <Button
            type="primary"
            icon={<ScanOutlined />}
            onClick={() => go('connect', { from: section })}
            id="phones"
          >
            {online?.length ? online.length + ' 台在线' : '连接手机'}
          </Button>
        </div>
      </div>
    </header>
  )
}

type SuspendedJob = { id: string; hash: string }

function Overlay({ onMinimize }: { onMinimize: (job: SuspendedJob) => void }) {
  const { view, args, section, desk } = useRoute()
  const setup = useDeskRoute()
  const job = useJob()
  const archive = useArchive()
  const library = useLibrary()
  const id = args.get('rid') ?? args.get('candidate') ?? ''
  const entry = archive.data?.find((e) => e.run_id === id)
  const baseline = args.get('baseline') ?? undefined
  const candidate = args.get('candidate') ?? undefined,
    previous = args.get('previous') ?? undefined
  const kind = view === 'report' ? 'behavior' : entry?.kind === 'audit' ? 'audit' : 'physical'
  const run = library.data?.runs.find((r) => r.run_id === candidate)
  const last =
    kind === 'behavior' && run
      ? library.data?.runs
          .filter(
            (r) =>
              r.role === 'loom_candidate' &&
              r.created_at_ms < run.created_at_ms &&
              r.report?.baseline === baseline,
          )
          .sort((a, b) => b.created_at_ms - a.created_at_ms)[0]?.run_id
      : entry?.kind === 'physical'
        ? archive.data?.find(
            (e) =>
              e.kind === 'physical' &&
              e.exam_id === entry.exam_id &&
              e.mode === entry.mode &&
              e.created < entry.created,
          )?.run_id
        : undefined
  const htmlUrl =
    kind === 'behavior'
      ? prefix + 'report' + params({ candidate, baseline, previous })
      : resultPath(id)
  const pages: Record<string, string> = {
    connect: '连接手机',
    record: '真人标准卷',
    progress: '考试进度',
    diff: '考卷对比',
    pair: '人手与机器逐题对照',
    analyze: '重新阅卷',
    report: previous ? '行为前后对比' : '行为报告',
    result:
      kind === 'audit'
        ? '考官自检报告'
        : entry?.kind === 'human_mirror'
          ? '人手同卷报告'
          : '体能报告',
  }
  const drawer = pages[view]
  function close() {
    if (view === 'progress' && args.has('id') && busy(job.data))
      onMinimize({ id: args.get('id')!, hash: location.hash })
    if (desk) location.replace('#' + desk)
    else go(section, {}, true)
  }
  return (
    <Drawer
      open={!!drawer}
      title={drawer}
      extra={<Guide />}
      width={['report', 'diff', 'result', 'pair'].includes(view) ? 1100 : 610}
      onClose={close}
      destroyOnHidden
    >
      <Boundary key={location.hash} onBack={close}>
        <Suspense fallback={<Loading />}>
          {view === 'connect' || view === 'record' ? (
            <PhoneDesk key={view} recording={view === 'record'} />
          ) : view === 'progress' ? (
            <Live id={args.get('id') || ''} />
          ) : view === 'diff' || view === 'analyze' ? (
            <Compare key={location.hash} />
          ) : view === 'pair' ? (
            <Pair machine={id} human={args.get('human') || ''} />
          ) : view === 'report' && previous ? (
            <FileView url={htmlUrl} title="行为前后对比" />
          ) : view === 'report' || view === 'result' ? (
            <>
              {setup.view === 'guide' && (
                <div className="tools report-tools">
                  <Button onClick={close}>
                    {kind === 'audit' || setup.args.get('task') === 'try'
                      ? '再试一个示例'
                      : '调整后重考'}
                  </Button>
                  <Button type="link" onClick={() => go('home')}>
                    选择新任务
                  </Button>
                </div>
              )}
              <Report
                key={htmlUrl}
                kind={kind}
                id={id}
                htmlUrl={htmlUrl}
                baseline={baseline}
                compareLabel={last ? '和上一次对比' : undefined}
                onRecord={() =>
                  go('record', {
                    id: library.data?.runs.find((r) => r.run_id === baseline && human(r))?.run_id,
                    from: section,
                  })
                }
                onCompare={() =>
                  go(
                    'diff',
                    kind === 'audit'
                      ? { compare: 'joint' }
                      : kind === 'behavior'
                        ? { candidate, baseline, previous: last, compare: 'behavior' }
                        : {
                            physical: id,
                            previous: last,
                            compare: entry?.kind === 'human_mirror' ? 'mirror' : 'diff',
                          },
                  )
                }
              />
            </>
          ) : null}
        </Suspense>
      </Boundary>
    </Drawer>
  )
}

export default function Hall() {
  const { section, view, desk } = useRoute()
  const job = useJob(true)
  const [minimized, minimize] = useState<SuspendedJob>()
  const paused = minimized && minimized.id === job.data?.id ? minimized : undefined
  const cache = useQueryClient()
  // Completion also matters when the progress panel has already been dismissed.
  useEffect(() => {
    if (job.data?.phase === 'done')
      for (const key of ['archive', 'library', 'snapshot'])
        void cache.invalidateQueries({ queryKey: [key] })
  }, [cache, job.data?.id, job.data?.phase])
  useEffect(() => {
    document.title =
      { home: '考试工作台', library: '考卷档案', lessons: '公式实验室' }[section] + ' · Loom Arena'
    window.scrollTo(0, 0)
  }, [section, desk])
  return (
    <>
      <Header />
      <main className="wrap content">
        {(busy(job.data) || paused) && view !== 'progress' && (
          <button
            className="resume"
            onClick={() => {
              if (paused) {
                location.hash = paused.hash
                minimize(undefined)
              } else go('progress', { id: job.data?.id, from: section })
            }}
          >
            {busy(job.data)
              ? '有一场考试正在进行，查看进度'
              : job.data?.phase === 'failed'
                ? '考试未完成，查看原因'
                : '考试已完成，查看下一步'}{' '}
            <RightOutlined />
          </button>
        )}
        <Suspense fallback={<Loading />}>
          {section === 'library' ? <Archive /> : section === 'lessons' ? <Lessons /> : <Guided />}
        </Suspense>
      </main>
      <Overlay onMinimize={minimize} />
    </>
  )
}
