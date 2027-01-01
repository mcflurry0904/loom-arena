import { useEffect, useState } from 'react'
import { Alert, Button, Checkbox, Collapse, Segmented, Select, Tag } from 'antd'
import { PlayCircleFilled } from '@ant-design/icons'
import {
  busy,
  useAction,
  useArchive,
  useEnvironment,
  useExams,
  useJob,
  useLibrary,
  usePhones,
  useSettings,
  useStart,
} from '../api/hooks'
import { client } from '../api/client'
import type { Exam, PhysicalMode, Settings } from '../api/types'
import { Loading, labels } from '../common'
import { HelpTerm } from '../Guide'
import { go, useDeskRoute, useRoute } from '../navigation'
import { Join } from '../session/PhoneDesk'
import { missing } from './readiness'
import Workbench, { Devices } from './Workbench'
import Diagram, { summary } from './Diagram'

const common = ['standard_physical', 'quick_check']
const mirrorId = 'puppet_human_mirror'

function Physical({
  exam,
  cfg,
  experiment,
  replay,
  hand,
}: {
  exam: Exam
  cfg: Settings
  experiment?: boolean
  replay?: boolean
  hand?: boolean
}) {
  const start = useStart()
  const running = busy(useJob().data)
  const query = useEnvironment(!hand && !replay)
  const env = query.isError ? undefined : query.data
  const phones = usePhones(!replay)
  const all = phones.isError ? [] : (phones.data ?? [])
  const [override, change] = useState<PhysicalMode>()
  const [selected, setSlot] = useState<string>()
  const [approved, approve] = useState(false)
  const auto = env?.hardware_ready !== undefined ? 'puppet_phone' : 'virtual_stage'
  const mode = hand
    ? 'human_mirror'
    : replay
      ? 'offline_replay'
      : (override ?? (experiment ? 'offline_replay' : auto))
  const phoneMode = mode === 'puppet_phone' || mode === 'human_mirror'
  const slots = phoneMode ? all.map((p) => p.slot_id) : (env?.stage ?? [])
  const slot =
    selected ??
    (phoneMode ? all.find((p) => p.mode === 'puppet')?.slot_id : undefined) ??
    slots[0] ??
    cfg.slots[0] ??
    'phone_01'
  const device = all.find((p) => p.slot_id === slot)
  const ready = device?.mode === 'puppet'
  const connect = useAction(() => client.switchPhone(slot, 'puppet'))
  const problems = missing(mode, env, [slot])
  const hardware = mode === 'puppet_phone'
  const valid = !running && !problems.length && (!phoneMode || ready) && (!hardware || approved)
  useEffect(() => approve(false), [exam.id, slot, mode, ready, env?.hardware_ready])
  const choices: PhysicalMode[] = experiment
    ? ['offline_replay', 'virtual_stage', 'puppet_phone']
    : ['virtual_stage', 'puppet_phone']
  return (
    <div className="stack">
      {mode !== 'offline_replay' && !hand && (
        <Devices
          env={env}
          checking={query.isFetching}
          check={() => void query.refetch()}
          problems={query.error ? ['暂时无法读取设备状态。'] : problems}
        />
      )}
      {!hand && !replay && (
        <div className="pair">
          <label className="field">
            测量环境
            <Select<PhysicalMode>
              aria-label="测量环境"
              id="physical-mode"
              value={mode}
              onChange={(m) => {
                change(m)
                setSlot(undefined)
                approve(false)
              }}
              options={choices.map((value) => ({
                value,
                label: value === 'puppet_phone' ? '真机靶纸' : labels[value],
              }))}
            />
          </label>
          {mode !== 'offline_replay' && (
            <label className="field">
              起始槽位
              <Select
                aria-label="起始槽位"
                id="physical-slot"
                value={slot}
                options={[...new Set([...slots, ...cfg.slots])].map((value) => ({ value }))}
                onChange={(v) => {
                  setSlot(v)
                  approve(false)
                }}
              />
            </label>
          )}
        </div>
      )}
      {hand && all.length > 1 && (
        <Select
          aria-label="靶纸手机"
          value={slot}
          options={slots.map((value) => ({ value }))}
          onChange={setSlot}
        />
      )}
      {phoneMode && !device && <Join />}
      {phoneMode &&
        device &&
        (ready ? (
          <strong className="good">
            靶纸已就绪 · {slot} · {device.rtt_ms.toFixed(1)} ms
          </strong>
        ) : (
          <Button
            disabled={running}
            loading={connect.isPending}
            onClick={() => connect.mutate(undefined)}
          >
            切换到靶纸
          </Button>
        ))}
      {hardware ? (
        <div className="explain danger">
          实体机架将移动。核对槽号和标定，固定手机，清空行程范围并停止其他控制程序。
          <Checkbox
            checked={approved}
            disabled={!ready || !!problems.length}
            onChange={(e) => approve(e.target.checked)}
          >
            已核对安全条件，允许驱动实体机架
          </Checkbox>
        </div>
      ) : (
        <small>
          {hand
            ? '跟着手机靶心完成操作。此实验单独归档，不能用作真人标准卷。'
            : mode === 'offline_replay'
              ? '使用合成触点，仅供内部联调。'
              : '先停止 Weaver。只向虚拟机柜发动作，结果仅反映虚拟链路。'}
          <HelpTerm term={mode} />
        </small>
      )}
      <div>
        <Button
          id="physical-start"
          type="primary"
          size="large"
          loading={start.isPending}
          disabled={!valid}
          icon={<PlayCircleFilled />}
          onClick={() => {
            approve(false)
            start.mutate({ mode, exam: exam.id, slot_id: slot })
          }}
        >
          {hand
            ? '开始人手实验'
            : replay
              ? '开始硬件回放'
              : experiment
                ? mode === 'offline_replay'
                  ? '模拟机器做同一套题'
                  : '让机器做同一套题'
                : '开始校准'}
        </Button>
      </div>
    </div>
  )
}

function Paper({ exam }: { exam: Exam }) {
  return (
    <div className="paper-note">
      <Diagram id={exam.id} />
      <div>
        <h3>{exam.id === 'standard_physical' ? '标准校准' : exam.title}</h3>
        <p>{exam.purpose}</p>
        <small>
          {exam.steps.length} 题 · 约 {exam.seconds} 秒
        </small>
      </div>
    </div>
  )
}

export default function Hardware() {
  const exams = useExams(),
    cfg = useSettings()
  const { args } = useDeskRoute()
  const papers = (exams.data ?? []).filter((e) => e.kind === 'physical' && e.id !== mirrorId)
  const exam =
    papers.find((e) => e.id === args.get('exam')) ??
    papers.find((e) => e.id === common[0]) ??
    papers[0]
  if (!cfg.data || !exams.data)
    return (
      <Loading
        error={cfg.error || exams.error}
        retry={() => {
          void cfg.refetch()
          void exams.refetch()
        }}
      />
    )
  if (!exam) return <Alert type="error" message="未找到硬件校准卷，请检查配置。" />
  const change = (exam: string) => go('hardware', { exam }, true)
  return (
    <section className="workflow calibration">
      <div className="heading">
        <div>
          <h1>硬件校准</h1>
          <p>对照机械臂的规划与屏幕实测，检查落点、滑动轨迹和电磁铁延迟。</p>
        </div>
      </div>
      <div className="flow-shell flow-body stack">
        <div className="row">
          <Segmented
            value={common.includes(exam.id) ? exam.id : 'special'}
            onChange={change}
            options={[
              { value: common[0], label: '标准校准' },
              { value: common[1], label: '装机 30 秒速检' },
            ]}
          />
          <Select
            aria-label="专项校准"
            placeholder="专项校准"
            className="special"
            value={common.includes(exam.id) ? undefined : exam.id}
            onChange={change}
            options={papers
              .filter((e) => !common.includes(e.id))
              .map((e) => ({ value: e.id, label: summary(e.id)[0] }))}
          />
        </div>
        <Paper exam={exam} />
        <Physical exam={exam} cfg={cfg.data} />
        <Collapse
          ghost
          size="small"
          items={[
            {
              key: 'preview',
              label: '预览校准动作',
              children: exam.steps.map((s, i) => (
                <div className="step" key={i}>
                  <b>{i + 1}</b>
                  <span>{s.label}</span>
                  <small>
                    {s.count > 1
                      ? s.count + ' 次 · ' + s.interval_ms + ' ms'
                      : s.duration_ms + ' ms'}
                  </small>
                </div>
              )),
            },
          ]}
        />
      </div>
    </section>
  )
}

export function Developer() {
  const { view, args } = useRoute()
  const exams = useExams(),
    cfg = useSettings(),
    library = useLibrary(),
    archive = useArchive()
  const mirror = view === 'mirror'
  const [tab, setTab] = useState('仿人模拟')
  const [chosen, setExam] = useState(args.get('exam') || (mirror ? mirrorId : 'quick_check'))
  if (!cfg.data || !exams.data || !library.data)
    return <Loading error={cfg.error || exams.error || library.error} />
  const papers = exams.data.filter((e) => e.kind === 'physical')
  const exam = papers.find((e) => e.id === chosen) ?? papers[0]
  const human = args.get('human')
  const partner = archive.data?.find(
    (e) => e.kind === 'human_mirror' && e.run_id === human && e.exam_id === exam?.id,
  )
  const base = library.data.runs.find(
    (r) => r.run_id === (args.get('baseline') || library.data?.default),
  )
  if (mirror && human && !partner)
    return !archive.data || archive.isFetching ? (
      <Loading error={archive.error} />
    ) : (
      <Alert
        message="找不到同题人手记录。"
        action={<Button onClick={() => go('mirror')}>重新实验</Button>}
      />
    )
  return (
    <div className="stack">
      {!mirror && <Segmented options={['仿人模拟', '硬件回放']} value={tab} onChange={setTab} />}
      {mirror || tab === '硬件回放' ? (
        <>
          {mirror && <h2>{human ? '人手卷已保存，轮到机器了' : '连接手机，跟着靶纸答题'}</h2>}
          {partner ? (
            <Tag color="success">
              {partner.title} · {partner.run_id.slice(-8)}
            </Tag>
          ) : (
            <Select
              aria-label="实验题组"
              value={exam.id}
              options={papers.map((e) => ({ value: e.id, label: e.title }))}
              onChange={setExam}
            />
          )}
          <Paper exam={exam} />
          <Physical
            key={human}
            experiment={mirror}
            hand={mirror && !human}
            replay={!mirror}
            cfg={cfg.data}
            exam={exam}
          />
        </>
      ) : (
        <Workbench exams={exams.data} cfg={cfg.data} simulation={library.data.runs} base={base} />
      )}
    </div>
  )
}
