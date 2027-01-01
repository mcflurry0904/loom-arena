import { lazy, Suspense, useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Button, Drawer, Popover, Dropdown, Spin } from 'antd'
import {
  AuditOutlined,
  ToolOutlined,
  AimOutlined,
  DownOutlined,
  FolderOpenOutlined,
  FunctionOutlined,
  ScanOutlined,
  DesktopOutlined,
  RightOutlined,
} from '@ant-design/icons'
import {
  useArchive,
  useEnvironment,
  useJob,
  useLibrary,
  usePhones,
  busy,
  useStart,
} from './api/hooks'
import { go, useRoute, sections } from './navigation'
import { prefix } from './api/http'
import { params, resultPath } from './api/client'
import { human, Loading, title } from './common'
import { Boundary } from './Boundary'
import { Guide, HelpTerm } from './Guide'
import { indicator } from './workbench/readiness'
import Guided, { assessment, previousMachine } from './workbench/Guided'
import PhoneDesk from './session/PhoneDesk'
import Live, { Elapsed, phaseLabel } from './session/Live'
const Archive = lazy(() => import('./archive/Archive'))
const Compare = lazy(() => import('./archive/Compare'))
const FileView = lazy(() => import('./archive/Compare').then((m) => ({ default: m.FileView })))
const Lessons = lazy(() => import('./insights/Lessons'))
const Report = lazy(() => import('./insights/Report'))
const Pair = lazy(() => import('./workbench/Pair'))
const Hardware = lazy(() => import('./workbench/Hardware'))
const Developer = lazy(() => import('./workbench/Hardware').then((m) => ({ default: m.Developer })))

function DevMenu() {
  const start = useStart()
  const disabled = busy(useJob().data) || start.isPending
  return (
    <Dropdown
      placement="bottomRight"
      trigger={['click']}
      menu={{
        items: [
          { key: 'demo', label: '离线模拟试跑（Demo）', disabled },
          { key: 'self-audit', label: '考官自检', disabled },
          { key: 'mirror', label: '人手同卷实验', disabled },
          { key: 'simulation', label: '自选模拟卷', disabled },
          { type: 'divider' },
          { key: 'joint', label: '综合联考总单' },
          { key: 'archives', label: '开发记录' },
        ],
        onClick: ({ key }) => {
          if (key === 'demo' || key === 'self-audit') start.mutate({ mode: key })
          else if (key === 'mirror' || key === 'simulation') go(key)
          else if (key === 'joint') go('diff', { compare: 'joint' })
          else go('library', { tab: 'dev' })
        },
      }}
    >
      <Button aria-label="开发与自检" type="text" icon={<ToolOutlined />} loading={start.isPending}>
        <span className="dev-label">开发与自检</span>
        <DownOutlined />
      </Button>
    </Dropdown>
  )
}

function Header() {
  const { section, desk } = useRoute()
  const [home, setHome] = useState('home')
  const [hardware, setHardware] = useState('hardware')
  const [lesson, setLesson] = useState('lessons')
  useEffect(() => {
    if (desk && section === 'home') setHome(desk)
    if (desk && section === 'hardware') setHardware(desk)
    if (desk && section === 'lessons') {
      const chapter = new URLSearchParams(desk.split('?')[1]).get('chapter')
      setLesson('lessons' + params({ chapter: chapter ?? undefined }))
    }
  }, [section, desk])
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
          <a
            href={'#' + home}
            data-page="home"
            aria-current={section === 'home' ? 'page' : undefined}
          >
            <AuditOutlined />
            仿人评测
          </a>
          <a
            href={'#' + hardware}
            data-page="hardware"
            aria-current={section === 'hardware' ? 'page' : undefined}
          >
            <AimOutlined />
            硬件校准
          </a>
          <a
            href="#library"
            data-page="library"
            aria-current={section === 'library' ? 'page' : undefined}
          >
            <FolderOpenOutlined />
            考卷档案
          </a>
          <a
            href={'#' + lesson}
            data-page="lessons"
            aria-current={section === 'lessons' ? 'page' : undefined}
          >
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
              </div>
            }
          >
            <Button type="text" id="environment" aria-label="环境状态" icon={<DesktopOutlined />}>
              <span className="env-label">环境状态</span>{' '}
              <i className={connected ? 'dot connected' : 'dot'} />
            </Button>
          </Popover>
          <Button
            type="text"
            aria-label="连接手机"
            icon={<ScanOutlined />}
            onClick={() => go('connect', { from: section })}
            id="phones"
          >
            <span className="env-label">
              {online?.length ? online.length + ' 台在线' : '连接手机'}
            </span>
          </Button>
          <DevMenu />
        </div>
      </div>
    </header>
  )
}

type SuspendedJob = { id: string; hash: string }

function Overlay({ onMinimize }: { onMinimize: (job: SuspendedJob) => void }) {
  const { view, args, section, desk } = useRoute()
  const job = useJob()
  const archive = useArchive()
  const library = useLibrary()
  const id = args.get('rid') ?? args.get('candidate') ?? ''
  const entry = archive.data?.find((e) => e.run_id === id)
  const baseline = args.get('baseline') ?? undefined
  const candidate = args.get('candidate') ?? undefined,
    previous = args.get('previous') ?? undefined
  const kind =
    view === 'report'
      ? 'behavior'
      : entry?.kind === 'audit' || args.get('kind') === 'audit'
        ? 'audit'
        : 'physical'
  const run = library.data?.runs.find((r) => r.run_id === candidate)
  const last =
    kind === 'behavior' && run
      ? previousMachine(library.data?.runs ?? [], run.run_id)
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
    mirror: '人手同卷实验',
    simulation: '自选模拟卷',
    progress: '任务进度',
    diff:
      args.get('compare') === 'joint'
        ? '综合联考总单'
        : args.get('compare') === 'samples' && !previous
          ? '样本报告'
          : '考卷对比',
    pair: '人手与机器逐题对照',
    analyze: '重新阅卷',
    report: previous ? '行为前后对比' : '机器体检单',
    result:
      kind === 'audit'
        ? '考官自检报告'
        : entry?.kind === 'human_mirror'
          ? '人手同卷报告'
          : '硬件校准单',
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
          {view === 'connect' ? (
            <PhoneDesk />
          ) : view === 'mirror' || view === 'simulation' ? (
            <Developer key={location.hash} />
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
  const homeRoute = section === 'home' ? desk : ''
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
    document.title = sections[section] + ' · Loom Arena'
    window.scrollTo(0, 0)
  }, [section, homeRoute])
  return (
    <>
      <Header />
      <main className="wrap content">
        {(busy(job.data) || paused) &&
          job.data &&
          view !== 'progress' &&
          !(assessment(job.data) && section === 'home') && (
            <button
              className="resume"
              onClick={() => {
                if (paused) {
                  location.hash = paused.hash
                  minimize(undefined)
                } else if (assessment(job.data))
                  go('home', { baseline: job.data?.baseline, job: job.data?.id })
                else go('progress', { id: job.data?.id, from: section })
              }}
            >
              {busy(job.data) ? (
                <>
                  <Spin size="small" /> {job.data.detail || phaseLabel(job.data)} ·{' '}
                  <Elapsed job={job.data} key={job.data.id} /> · 查看进度
                </>
              ) : job.data?.phase === 'failed' ? (
                '考试未完成，查看原因'
              ) : (
                '考试已完成，查看下一步'
              )}{' '}
              <RightOutlined />
            </button>
          )}
        <Suspense fallback={<Loading />}>
          {section === 'library' ? (
            <Archive />
          ) : section === 'lessons' ? (
            <Lessons />
          ) : section === 'hardware' ? (
            <Hardware />
          ) : (
            <Guided />
          )}
        </Suspense>
      </main>
      <Overlay onMinimize={minimize} />
    </>
  )
}
