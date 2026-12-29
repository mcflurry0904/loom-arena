import { lazy, Suspense, useEffect } from 'react'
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
import { go, useRoute } from './navigation'
import { prefix } from './api/http'
import { params, resultPath } from './api/client'
import { human, Loading, title } from './common'
import Workbench from './workbench/Workbench'
const Archive = lazy(() => import('./archive/Archive'))
const Compare = lazy(() => import('./archive/Compare'))
const FileView = lazy(() => import('./archive/Compare').then((m) => ({ default: m.FileView })))
const Lessons = lazy(() => import('./insights/Lessons'))
const Report = lazy(() => import('./insights/Report'))
const PhoneDesk = lazy(() => import('./session/PhoneDesk'))
const Live = lazy(() => import('./session/Live'))

function Header() {
  const { section } = useRoute()
  const env = useEnvironment().data,
    online = usePhones().data
  const { data } = useLibrary()
  const base = data?.runs.find((r) => r.run_id === data.default)
  const status = env
    ? { ready: '虚拟机柜空闲', busy: '虚拟机柜忙碌', nonvirtual: '非虚拟机柜', offline: '未连接' }[
        env.gateway
      ]
    : '检查中'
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
          <Popover
            trigger="click"
            placement="bottomRight"
            title="考场环境"
            content={
              <div className="env">
                <div className="row">
                  <span>3D 虚拟舞台</span>
                  <b>{!env ? '检查中' : count ? count + ' 台在线' : '未连接'}</b>
                </div>
                {!count && <code>virtual-loom serve --preset matrix_8</code>}
                <div className="row">
                  <span>动作网关</span>
                  <b>{status}</b>
                </div>
                {env?.gateway === 'offline' && <code>loom-gateway serve --preset virtual</code>}
                <div className="row">
                  <span>默认真人标准卷</span>
                  <b>{base ? title(base) : '待设置'}</b>
                </div>
                <small>
                  有效滑动 {data?.valid_swipes ?? 0}/20{' '}
                  {(data?.valid_swipes ?? 0) < 20
                    ? 'ML 还差 ' + (20 - (data?.valid_swipes ?? 0)) + ' 条'
                    : 'ML 数量达标'}
                </small>
                <Button size="small" onClick={() => go('record', { id: base?.run_id })}>
                  {base ? '继续补录' : '选择或录制标准卷'}
                </Button>
              </div>
            }
          >
            <Button type="text" id="environment" icon={<DesktopOutlined />}>
              环境状态 <i className={count && env?.gateway === 'ready' ? 'dot connected' : 'dot'} />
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

function Overlay() {
  const { view, args, section } = useRoute()
  const archive = useArchive()
  const library = useLibrary()
  const id = args.get('rid') ?? args.get('candidate') ?? ''
  const entry = archive.data?.find((e) => e.run_id === id)
  const baseline = args.get('baseline') ?? undefined
  const candidate = args.get('candidate') ?? undefined,
    previous = args.get('previous') ?? undefined
  const kind = view === 'report' ? 'behavior' : entry?.kind === 'audit' ? 'audit' : 'physical'
  const htmlUrl =
    kind === 'behavior'
      ? prefix + 'report' + params({ candidate, baseline, previous })
      : resultPath(id)
  const pages: Record<string, string> = {
    connect: '连接手机',
    record: '真人标准卷',
    progress: '考试进度',
    diff: '考卷对比',
    analyze: '重新阅卷',
    report: previous ? '行为前后对比' : '行为报告',
    result: kind === 'audit' ? '考官自检报告' : '体能报告',
  }
  const drawer = pages[view]
  function close() {
    go(section, {}, true)
  }
  return (
    <Drawer
      open={!!drawer}
      title={drawer}
      width={['report', 'diff', 'result'].includes(view) ? 1100 : 610}
      onClose={close}
      destroyOnHidden
    >
      <Suspense fallback={<Loading />}>
        {view === 'connect' || view === 'record' ? (
          <PhoneDesk key={view} recording={view === 'record'} />
        ) : view === 'progress' ? (
          <Live id={args.get('id') || ''} />
        ) : view === 'diff' || view === 'analyze' ? (
          <Compare key={location.hash} />
        ) : view === 'report' && previous ? (
          <FileView url={htmlUrl} title="行为前后对比" />
        ) : view === 'report' || view === 'result' ? (
          <Report
            key={htmlUrl}
            kind={kind}
            id={id}
            htmlUrl={htmlUrl}
            baseline={baseline}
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
                    ? { candidate, baseline, compare: 'behavior' }
                    : { physical: id, compare: entry?.kind === 'human_mirror' ? 'mirror' : 'diff' },
              )
            }
          />
        ) : null}
      </Suspense>
    </Drawer>
  )
}

export default function Hall() {
  const { section, view, args } = useRoute()
  const job = useJob()
  const cache = useQueryClient()
  // Completion also matters when the progress panel has already been dismissed.
  useEffect(() => {
    if (job.data?.phase === 'done')
      for (const key of ['archive', 'library', 'snapshot'])
        void cache.invalidateQueries({ queryKey: [key] })
  }, [cache, job.data?.id, job.data?.phase])
  const key = ['physical', 'exam'].includes(view)
    ? view + (args.get('exam') || '') + (args.get('baseline') || '')
    : 'default'
  useEffect(() => {
    document.title =
      { home: '考试工作台', library: '考卷档案', lessons: '公式实验室' }[section] + ' · Loom Arena'
    window.scrollTo(0, 0)
  }, [section])
  return (
    <>
      <Header />
      <main className="wrap content">
        {busy(job.data) && view !== 'progress' && (
          <button
            className="resume"
            onClick={() => go('progress', { id: job.data?.id, from: section })}
          >
            有一场考试正在进行 查看进度 <RightOutlined />
          </button>
        )}
        <Suspense fallback={<Loading />}>
          {section === 'library' ? (
            <Archive />
          ) : section === 'lessons' ? (
            <Lessons />
          ) : (
            <Workbench key={key} />
          )}
        </Suspense>
      </main>
      <Overlay />
    </>
  )
}
