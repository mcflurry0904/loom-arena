import { useEffect, useRef, useState } from 'react'
import {
  Alert,
  AutoComplete,
  Button,
  Checkbox,
  Drawer,
  Input,
  InputNumber,
  Segmented,
  Select,
} from 'antd'
import {
  AimOutlined,
  ReloadOutlined,
  CheckCircleFilled,
  ClockCircleOutlined,
  ExperimentOutlined,
  FileSearchOutlined,
  MobileOutlined,
  PlayCircleFilled,
  SafetyCertificateOutlined,
  ScanOutlined,
  TeamOutlined,
} from '@ant-design/icons'
import {
  useAction,
  useEnvironment,
  useExams,
  useJob,
  useLibrary,
  usePhones,
  useSettings,
  useStart,
  busy,
  useRefresh,
} from '../api/hooks'
import type { CaptureMode, Exam, PhysicalMode, Settings } from '../api/types'
import { client } from '../api/client'
import { date, Health, human, labels, Loading, option, ref } from '../common'
import { go, useDeskRoute } from '../navigation'
import { Boundary } from '../Boundary'
import { HelpTerm } from '../Guide'
import { Join } from '../session/PhoneDesk'
import { missing } from './readiness'
import Diagram, { summary } from './Diagram'
import { Recent } from '../archive/Recent'

const hints: Record<PhysicalMode, string> = {
  offline_replay: '使用合成触点走一遍流程，无需连接设备。成绩仅供内部联调。',
  human_mirror: '在手机靶纸上跟随提示完成动作。单独保存同卷记录，不驱动机架。',
  puppet_phone: '将驱动实体机架。请核对标定、槽号和屏幕映射，清空行程范围，停止其他控制程序。',
  virtual_stage: '通过虚拟网关发题，读取 3D 舞台触控。请先停止 Weaver，成绩仅作虚拟参考。',
}
const modeNames = { capture: 'Weaver 旁路直采', gateway: '虚拟机柜探针', sim_local: '离线模拟' }
function Gate({ problems, check }: { problems: string[]; check: () => void }) {
  if (!problems.length) return null
  return (
    <div className="explain" role="status">
      {problems.map((text) => (
        <span className="warn" key={text}>
          {text}
        </span>
      ))}
      <Button icon={<ReloadOutlined />} size="small" onClick={check}>
        重新检查
      </Button>
    </div>
  )
}

interface Setup {
  exam: Exam
  cfg: Settings
  guided?: boolean
}
export function Physical({
  exam,
  cfg,
  guided,
  hand,
  onReady,
}: Setup & { hand?: boolean; onReady?: (ready: boolean) => void }) {
  const { args } = useDeskRoute()
  const start = useStart(),
    running = busy(useJob().data)
  const preset = args.get('mode')
  const [mode, setMode] = useState<PhysicalMode>(
    hand
      ? 'human_mirror'
      : preset && Object.hasOwn(labels, preset) && (!guided || preset !== 'human_mirror')
        ? (preset as PhysicalMode)
        : guided && !args.has('human')
          ? 'virtual_stage'
          : 'offline_replay',
  )
  const needPhone = mode === 'puppet_phone' || mode === 'human_mirror'
  const phoneQuery = usePhones(needPhone)
  const phones = phoneQuery.isError ? [] : (phoneQuery.data ?? [])
  const environment = useEnvironment(mode === 'puppet_phone' || mode === 'virtual_stage')
  const env = environment.isError ? undefined : environment.data
  const [selected, setSlot] = useState<string | undefined>(args.get('slot_id') ?? undefined)
  const [approved, approve] = useState<string>()
  const slot =
    selected ??
    (needPhone
      ? (phones.find((p) => p.mode === 'puppet')?.slot_id ?? phones[0]?.slot_id)
      : undefined) ??
    (mode === 'virtual_stage' ? env?.stage[0] : undefined) ??
    cfg.slots[0] ??
    'phone_01'
  const device = phones.find((p) => p.slot_id === slot)
  const target = exam.id + '/' + slot
  const connect = useAction(() => client.switchPhone(slot, 'puppet'))
  const problems = missing(mode, env, [slot])
  const paperReady = device?.mode === 'puppet'
  useEffect(() => {
    onReady?.(paperReady)
  }, [paperReady, onReady])
  const hardwareReady = mode === 'puppet_phone' && paperReady && !problems.length
  useEffect(() => {
    if (!hardwareReady) approve(undefined)
  }, [hardwareReady])
  const valid =
    /^[\w-]{1,64}$/.test(slot) &&
    !problems.length &&
    (!needPhone || device?.mode === 'puppet') &&
    (mode !== 'puppet_phone' || approved === target)
  return (
    <>
      {!hand && (
        <div className="field">
          <span>
            运行方式 <HelpTerm term={mode} />
          </span>
          <Select<PhysicalMode>
            aria-label="运行方式"
            id="physical-mode"
            value={mode}
            onChange={(m) => {
              setMode(m)
              setSlot(undefined)
              approve(undefined)
            }}
            options={Object.entries(labels)
              .filter(([v]) => !guided || v !== 'human_mirror')
              .map(([value, label]) => ({ value, label }))}
          />
        </div>
      )}
      {(!guided || mode !== 'offline_replay') && (
        <div className="field">
          <span>
            起始槽位 <HelpTerm term="slot" />
          </span>
          <AutoComplete
            id="physical-slot"
            aria-label="起始槽位"
            value={slot}
            onChange={(v) => {
              setSlot(v)
              approve(undefined)
            }}
            options={[
              ...new Set([...phones.map((p) => p.slot_id), ...cfg.slots, ...(env?.stage ?? [])]),
            ].map((value) => ({
              value,
            }))}
          />
        </div>
      )}
      {needPhone && !device && guided && <Join />}
      <Gate problems={problems} check={() => void environment.refetch()} />
      {guided && !!problems.length && !hand && (
        <Button
          onClick={() => {
            setMode('offline_replay')
            setSlot(undefined)
          }}
        >
          没有设备？切换到离线快速体验
        </Button>
      )}
      <div className={'explain ' + (mode === 'puppet_phone' ? 'danger' : '')}>
        <strong>
          {mode === 'offline_replay'
            ? '本机回放'
            : mode === 'virtual_stage'
              ? env?.stage.length
                ? '舞台已连接'
                : '请先连接虚拟舞台'
              : device?.mode === 'puppet'
                ? '靶纸已就绪 · ' + device.rtt_ms.toFixed(1) + ' ms'
                : '等待靶纸就绪'}
        </strong>
        <div>{hints[mode]}</div>
        {needPhone &&
          device?.mode !== 'puppet' &&
          (device ? (
            <Button
              type={guided ? 'primary' : 'default'}
              disabled={running}
              loading={connect.isPending}
              onClick={() => connect.mutate(undefined)}
            >
              切换到靶纸
            </Button>
          ) : guided ? (
            <small>扫码后选择与上方一致的槽号，等待手机完成校时。</small>
          ) : (
            <Button onClick={() => go('connect')} icon={<ScanOutlined />}>
              扫码连接手机
            </Button>
          ))}
        {mode === 'puppet_phone' && (
          <Checkbox
            disabled={device?.mode !== 'puppet' || !!problems.length}
            checked={approved === target}
            onChange={(e) => approve(e.target.checked ? target : undefined)}
          >
            已核对安全条件，允许驱动实体机架
          </Checkbox>
        )}
      </div>
      <Button
        id="physical-start"
        type="primary"
        size="large"
        block
        loading={start.isPending}
        icon={<PlayCircleFilled />}
        disabled={!valid || running}
        onClick={() => {
          approve(undefined)
          start.mutate({ exam: exam.id, mode, slot_id: slot })
        }}
      >
        {running
          ? '考试进行中'
          : hand
            ? '开始人手挑战'
            : guided && args.has('human')
              ? mode === 'offline_replay'
                ? '模拟机器做同一套题'
                : '让机器做同一套题'
              : '开始体能考'}
      </Button>
    </>
  )
}
export function Behavior({ exam, cfg, guided }: Setup) {
  const params = useDeskRoute().args
  const library = useLibrary().data
  const start = useStart()
  const [mode, setMode] = useState<CaptureMode>(
    params.has('baseline') && !guided ? 'sim_local' : 'capture',
  )
  const environment = useEnvironment(mode !== 'sim_local')
  const env = environment.isError ? undefined : environment.data
  const problems = missing(mode, env, cfg.slots)
  const [baseline, select] = useState(params.get('baseline') ?? undefined)
  const [name, setName] = useState('')
  const [actions, setActions] = useState<number | null>(Math.min(cfg.actions, 500))
  const [duration, setDuration] = useState<number | null>(null)
  const [port, setPort] = useState<number | null>(null)
  const [strategy, setStrategy] = useState('naive_round_robin')
  const [confirmed, confirm] = useState(false)
  const refs = library?.runs.filter((r) => ref(r) && (human(r) || mode === 'sim_local')) ?? []
  const chosen = refs.find((r) => r.run_id === baseline)
  const base = guided
    ? chosen
    : (chosen ?? refs.find((r) => r.run_id === library?.default) ?? refs[0])
  const job = useJob()
  const valid =
    base &&
    !problems.length &&
    (mode !== 'gateway' || confirmed) &&
    !busy(job.data) &&
    (mode === 'capture' ? (duration ?? exam.seconds) > 0 : !!actions)
  function launch() {
    if (base)
      start.mutate({
        mode,
        exam_id: exam.id,
        baseline: base.run_id,
        name: name.trim() || modeNames[mode] + ' ' + date(),
        ...(mode === 'capture'
          ? { duration: duration ?? exam.seconds, weaver_port: port ?? undefined }
          : { actions: actions!, strategy }),
      })
  }
  return (
    <>
      <div className="field">
        <span>
          采集方式 <HelpTerm term={mode} />
        </span>
        <Select<CaptureMode>
          id="capture-mode"
          aria-label="采集方式"
          value={mode}
          onChange={(v) => {
            setMode(v)
            confirm(false)
          }}
          options={Object.entries(modeNames).map(([value, label]) => ({ value, label }))}
        />
      </div>
      <Gate problems={problems} check={() => void environment.refetch()} />
      {guided && !!problems.length && (
        <Button
          onClick={() => {
            setMode('sim_local')
            confirm(false)
          }}
        >
          没有舞台？切换到离线模拟
        </Button>
      )}
      {!guided && (
        <div className="field">
          <span>
            参考卷 <HelpTerm term="baseline" />
          </span>
          <Select
            showSearch
            optionFilterProp="label"
            value={base?.run_id}
            placeholder="选择真人标准卷"
            onChange={select}
            options={refs.map(option)}
          />
        </div>
      )}
      {!guided && <Health run={base} />}
      {guided && !base && <Alert type="warning" message="参考卷不可用，请返回上一步重新选择。" />}
      {mode === 'capture' ? (
        <>
          <div className="pair">
            <label className="field">
              时长（秒）
              <InputNumber
                min={1}
                max={3600}
                precision={0}
                value={duration ?? exam.seconds}
                onChange={setDuration}
              />
            </label>
            <label className="field">
              Weaver 端口
              <InputNumber
                placeholder="可选"
                min={1}
                max={65535}
                precision={0}
                value={port}
                onChange={setPort}
              />
            </label>
          </div>
          <small>
            请让 Weaver 自行运行。考场只旁听，不发动作。
            {env?.stage.length ? '已发现 ' + env.stage.length + ' 台虚拟手机。' : '舞台尚未连接。'}
            填写本机端口后可逐笔核验来源。场景语义由布局推断。
          </small>
        </>
      ) : (
        <>
          <div className="pair">
            <label className="field">
              动作策略
              <Select
                value={strategy}
                onChange={setStrategy}
                options={[
                  { value: 'naive_round_robin', label: '顺序轮换' },
                  { value: 'burst_randomized', label: '分段轮换' },
                ]}
              />
            </label>
            <label className="field">
              每台动作数
              <InputNumber
                id="actions"
                value={actions}
                min={1}
                max={500}
                precision={0}
                onChange={setActions}
              />
            </label>
          </div>
          <small>
            {strategy === 'naive_round_robin' ? '每台做一次就换机。' : '每台连做几次再换机。'}
            {cfg.slots.length} 台手机，共 {(actions ?? 0) * cfg.slots.length} 次动作。
            {mode === 'sim_local' ? '本机生成，不控制设备。' : '只发给虚拟机柜。'}仅供内部联调。
          </small>
          {mode === 'gateway' && (
            <Checkbox checked={confirmed} onChange={(e) => confirm(e.target.checked)}>
              已确认虚拟机柜空闲，允许发送动作
            </Checkbox>
          )}
        </>
      )}
      <label className="field">
        备注名
        <Input
          id="run-name"
          maxLength={128}
          placeholder={modeNames[mode] + ' ' + date()}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      <Button
        type="primary"
        id="behavior-start"
        icon={<PlayCircleFilled />}
        size="large"
        block
        disabled={!valid}
        onClick={launch}
        loading={start.isPending}
      >
        开始仿人考
      </Button>
    </>
  )
}

function Preview({ exam, close }: { exam: Exam; close: () => void }) {
  return (
    <Drawer width={480} open onClose={close} title={exam.title}>
      <p>{exam.purpose}</p>
      {exam.steps.map((s, i) => (
        <div className="step" key={s.label}>
          <b>{i + 1}</b>
          <span>{s.label}</span>
          <small>
            {s.count > 1 ? s.count + ' 次 · ' + s.interval_ms + ' ms' : s.duration_ms + ' ms'}
          </small>
        </div>
      ))}
      {exam.focus.map((f, i) => (
        <div className="step" key={f}>
          <b>{i + 1}</b>
          {f}
        </div>
      ))}
    </Drawer>
  )
}
export default function Workbench() {
  const options = useRef<HTMLElement>(null)
  const { view, args } = useDeskRoute()
  const [kind, select] = useState<'physical' | 'behavioral'>(
    view === 'exam' ? 'behavioral' : 'physical',
  )
  const [selected, choose] = useState(args.get('exam') || '')
  const [preview, show] = useState(false)
  const settings = useSettings(),
    exams = useExams(),
    job = useJob()
  const demo = useStart(),
    refresh = useRefresh()
  const audit = useAction(client.audit, (r) => {
    void refresh()
    go('result', { rid: r.run_id })
  })
  const choices =
    exams.data?.filter((e) => e.kind === kind && e.id !== 'adversarial_blind_audit') ?? []
  const active =
    choices.find((e) => e.id === selected) ??
    choices.find((e) => e.id === 'matrix_anti_mutex') ??
    choices[0]
  if (!settings.data || !active)
    return (
      <Loading
        error={settings.error || exams.error}
        retry={() => {
          void settings.refetch()
          void exams.refetch()
        }}
      />
    )
  const locked = busy(job.data) || demo.isPending || audit.isPending
  return (
    <>
      <div className="heading">
        <div>
          <h2>直接选择考卷</h2>
          <p>选择一份考卷，检查机器执行和真人操作之间的差异。</p>
        </div>
        <div className="tools">
          <Button
            type="text"
            icon={<ExperimentOutlined />}
            id="demo"
            disabled={locked}
            loading={demo.isPending}
            onClick={() => demo.mutate({ mode: 'demo' })}
          >
            试跑离线示例
          </Button>
          <Button
            icon={<SafetyCertificateOutlined />}
            id="self-audit"
            disabled={locked}
            loading={audit.isPending}
            onClick={() => audit.mutate(undefined)}
          >
            考官自检
          </Button>
          <HelpTerm term="audit" />
          <Button icon={<MobileOutlined />} onClick={() => go('record')}>
            录真人标准卷
          </Button>
        </div>
      </div>
      {audit.isPending && (
        <Alert
          className="notice"
          type="info"
          showIcon
          message="正在用 8 类异常和 2 组正常对照复核考官，完成后会打开成绩单。"
        />
      )}
      <section className="desk">
        <div className="papers">
          <div className="row">
            <Segmented<'physical' | 'behavioral'>
              size="large"
              value={kind}
              onChange={(v) => {
                select(v)
                choose('')
              }}
              options={[
                { value: 'physical', label: '体能考', icon: <AimOutlined /> },
                { value: 'behavioral', label: '仿人考', icon: <TeamOutlined /> },
              ]}
            />
            <span>
              <small>
                {kind === 'physical' ? '检查落点、轨迹和时序' : '对照真人动作与会话节奏'}
              </small>
              <HelpTerm term={kind === 'physical' ? 'physical' : 'behavior'} />
            </span>
          </div>
          <div className="paper-grid">
            {choices.map((p) => {
              const [name, hint, color] = summary(p.id)
              return (
                <button
                  key={p.id}
                  data-exam={p.id}
                  className="paper"
                  aria-pressed={p === active}
                  onClick={() => {
                    choose(p.id)
                    if (matchMedia('(max-width: 740px)').matches) {
                      options.current?.scrollIntoView({
                        behavior: matchMedia('(prefers-reduced-motion: reduce)').matches
                          ? 'auto'
                          : 'smooth',
                      })
                    }
                  }}
                >
                  <div className="illustration" style={{ color }}>
                    <Diagram id={p.id} />
                    {p === active && <CheckCircleFilled className="chosen" />}
                  </div>
                  <div className="paper-details">
                    <strong>{name}</strong>
                    <span>{hint}</span>
                    <small>
                      <ClockCircleOutlined />
                      {p.seconds >= 120 ? p.seconds / 60 + ' 分钟' : p.seconds + ' 秒'}
                      <i /> {p.steps.length ? p.steps.length + ' 题' : p.focus.length + ' 项'}
                    </small>
                  </div>
                </button>
              )
            })}
          </div>
          {kind === 'behavioral' && (
            <div className="focus">
              <h3>本卷审查重点</h3>
              {active.focus.map((text, i) => (
                <div key={text}>
                  <b>0{i + 1}</b>
                  {text}
                </div>
              ))}
            </div>
          )}
        </div>
        <aside className="settings" ref={options}>
          <div className="row">
            <h2>开考设置</h2>
            <Button
              type="link"
              size="small"
              icon={<FileSearchOutlined />}
              onClick={() => show(true)}
            >
              预览考卷
            </Button>
          </div>
          <div className="selection">
            <h3>{active.title}</h3>
            <p>{active.purpose}</p>
          </div>
          {kind === 'physical' ? (
            <Physical exam={active} cfg={settings.data} />
          ) : (
            <Behavior exam={active} cfg={settings.data} />
          )}
        </aside>
      </section>
      {preview && (
        <Boundary onBack={() => show(false)}>
          <Preview exam={active} close={() => show(false)} />
        </Boundary>
      )}
      <Recent />
    </>
  )
}
