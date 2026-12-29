import { useState, type ReactNode } from 'react'
import { Alert, Button, Checkbox, Segmented, Select, Steps } from 'antd'
import {
  ArrowLeftOutlined,
  ArrowRightOutlined,
  CheckCircleFilled,
  LaptopOutlined,
  SafetyCertificateOutlined,
  RightOutlined,
} from '@ant-design/icons'
import { client } from '../api/client'
import {
  busy,
  useAction,
  useActivity,
  useArchive,
  useExams,
  useJob,
  useLibrary,
  useRefresh,
  useSettings,
  useStart,
} from '../api/hooks'
import type { Exam, Settings } from '../api/types'
import { Recent } from '../archive/Recent'
import { human, Loading, option, ref, title } from '../common'
import { HelpTerm } from '../Guide'
import { go, useDeskRoute, useRoute } from '../navigation'
import Diagram from './Diagram'
import Workbench, { Physical, Behavior } from './Workbench'
import { Recording } from './Recording'
import './guided.css'

const tasks = {
  record: [
    '录一份真人标准卷',
    '用手机自然刷卡、聊天，录完就能拿它测机器。',
    '需要一台手机',
    'feed_scroll_audit',
  ],
  test: [
    '测一测 Loom',
    '看机器点得准不准，或和真人操作差在哪里。',
    '选题后检查设备',
    'quick_check',
  ],
  pk: [
    '人手与机器同题 PK',
    '你先跟着手机提示做，机器再答同样的 20 题。',
    '需要一台手机',
    'puppet_human_mirror',
  ],
  try: ['先试一试', '看示例报告，或检查考官准不准。', '只用电脑', 'solenoid_fatigue'],
}
type Task = keyof typeof tasks

function Launchpad() {
  return (
    <>
      <div className="missions">
        {(Object.keys(tasks) as Task[]).map((task) => {
          const [label, why, need, diagram] = tasks[task]
          return (
            <button
              type="button"
              key={task}
              data-task={task}
              className={'mission ' + task}
              onClick={() => go('guide', { task })}
            >
              <span className="mission-copy">
                <strong>{label}</strong>
                <span>{why}</span>
                <small>
                  {need} <ArrowRightOutlined />
                </small>
              </span>
              <Diagram id={diagram} />
            </button>
          )
        })}
      </div>
      <Recent />
    </>
  )
}

function Choice({
  name,
  text,
  next,
  art,
  disabled,
}: {
  name: string
  text: string
  art: ReactNode
  next: () => void
  disabled?: boolean
}) {
  return (
    <button type="button" className="choice" disabled={disabled} onClick={next}>
      {art}
      <span>
        <strong>{name}</strong>
        <small>{text}</small>
      </span>
      <RightOutlined />
    </button>
  )
}

function Offline() {
  const { view } = useRoute()
  const start = useStart()
  const refresh = useRefresh()
  const audit = useAction(client.audit, (r) => {
    void refresh()
    go('result', { rid: r.run_id })
  })
  const locked = busy(useJob().data) || start.isPending || audit.isPending
  return (
    <div className="stack">
      <Steps
        size="small"
        current={['result', 'report', 'diff'].includes(view) ? 2 : locked ? 1 : 0}
        items={['选一个示例', '本机运行', '查看结果'].map((title) => ({ title }))}
      />
      <div className="flow-body stack">
        <h2>只用这台电脑，想先看什么？</h2>
        <p>
          无需联网或连接机架，报告仅供内部参考。
          <HelpTerm term="source" />
        </p>
        {audit.isPending && (
          <Alert
            type="info"
            showIcon
            message="正在检查 8 类异常和 2 组正常对照，完成后自动打开结果。"
          />
        )}
        <Choice
          name="快速看一份体能报告"
          text="用合成触点做装机速检，看看落点偏差来自哪一步。"
          art={<Diagram id="quick_check" />}
          disabled={locked}
          next={() =>
            start.mutate({ mode: 'offline_replay', exam: 'quick_check', slot_id: 'phone_01' })
          }
        />
        <Choice
          name="比较两种刷屏方式"
          text="本机模拟两种换机节奏，用同一份合成参考卷比较分数。"
          art={<LaptopOutlined />}
          disabled={locked}
          next={() => start.mutate({ mode: 'demo' })}
        />
        <Choice
          name="检查考官准不准"
          text="考官自检会检查 8 类已知异常和 2 组正常样本，逐项核对漏报与误报。"
          art={<SafetyCertificateOutlined />}
          disabled={locked}
          next={() => audit.mutate(undefined)}
        />
      </div>
    </div>
  )
}

function SelectPaper({ exams, physical }: { exams: Exam[]; physical: boolean }) {
  const { args } = useDeskRoute()
  const choices = exams.filter(
    (e) => e.kind === (physical ? 'physical' : 'behavioral') && e.id !== 'adversarial_blind_audit',
  )
  const [paper, choose] = useState(
    args.get('exam') || (physical ? 'quick_check' : 'feed_scroll_audit'),
  )
  const exam = choices.find((e) => e.id === paper) ?? choices[0]
  const library = useLibrary()
  const [selected, select] = useState(args.get('baseline'))
  const refs = library.data?.runs.filter((r) => human(r) && ref(r)) ?? []
  const base = physical
    ? undefined
    : refs.find((r) => r.run_id === (selected || library.data?.default || refs[0]?.run_id))
  const q = useActivity(base?.run_id, !!base?.online)
  const n = q.data?.valid_swipes
  const [accepted, accept] = useState('')
  const key = [base?.run_id, n, exam?.id].join('/')
  const enough = n !== undefined && n >= 20
  const selectable =
    physical ||
    (base && !q.error && n !== undefined && !q.data?.online && (enough || accepted === key))
  const record = (id?: string) => go('guide', { task: 'record', id, exam: exam.id })
  if (!exam || !library.data) return <Loading error={library.error} />
  return (
    <>
      <h2>
        {physical ? '想检查哪部分硬件？' : '要对照哪类真人操作？'}{' '}
        <HelpTerm term={physical ? 'physical' : 'behavior'} />
      </h2>
      <div className="field">
        <span>题组</span>
        <Select
          aria-label="题组"
          options={choices.map((e) => ({ value: e.id, label: e.title }))}
          value={exam.id}
          onChange={choose}
        />
      </div>
      <div className="paper-note">
        <Diagram id={exam.id} />
        <div>
          <p>{exam.purpose}</p>
          <small>
            {exam.steps.length ? exam.steps.length + ' 题' : exam.focus.length + ' 项'} · 约{' '}
            {exam.seconds} 秒
          </small>
        </div>
      </div>
      {!physical && (
        <>
          <div className="row">
            <strong>
              真人标准卷 <HelpTerm term="baseline" />
            </strong>
            <Button onClick={() => record()}>新录一份</Button>
          </div>
          {refs.length ? (
            <Select
              showSearch
              optionFilterProp="label"
              aria-label="真人标准卷"
              options={refs.map(option)}
              placeholder="请选择参考卷"
              value={base?.run_id}
              onChange={select}
            />
          ) : (
            <Alert type="info" message="还没有可用的真人动作。先录一份标准卷，完成后会回到这里。" />
          )}
          {base &&
            (q.error ? (
              <Loading error={q.error} retry={() => void q.refetch()} />
            ) : n === undefined ? (
              <small>正在核对已保存的动作…</small>
            ) : (
              <div className="stack sample-check">
                <div className="tools">
                  <span className={enough ? 'good' : 'warn'}>
                    有效滑动 <b>{n}/20</b>，
                    {enough ? '已达模型数量要求' : '综合模型还差 ' + (20 - n) + ' 条'}{' '}
                    <HelpTerm term="ml" />
                  </span>
                  <Button size="small" onClick={() => record(base.run_id)}>
                    继续补录
                  </Button>
                </div>
                {q.data?.online ? (
                  <p>请先在手机上结束并保存录制。</p>
                ) : (
                  !enough && (
                    <Checkbox
                      checked={accepted === key}
                      onChange={(e) => accept(e.target.checked ? key : '')}
                    >
                      先测已有项目，这次不包含综合模型
                    </Checkbox>
                  )
                )}
              </div>
            ))}
        </>
      )}
      <div className="flow-nav">
        <Button onClick={() => go('guide', { task: 'test' })}>换个考法</Button>
        <Button
          type="primary"
          size="large"
          disabled={!selectable}
          icon={<ArrowRightOutlined />}
          iconPosition="end"
          onClick={() =>
            go('guide', {
              task: 'test',
              kind: physical ? 'physical' : 'behavior',
              exam: exam.id,
              baseline: base?.run_id,
              step: 'check',
              partial: !physical && !enough ? key : undefined,
            })
          }
        >
          下一步，检查环境
        </Button>
      </div>
    </>
  )
}

function Machine({ exams, cfg }: { exams: Exam[]; cfg: Settings }) {
  const { args } = useDeskRoute()
  const { view } = useRoute()
  const kind = args.get('kind')
  const physical = kind === 'physical'
  const chosen = physical || kind === 'behavior'
  const exam = exams.find(
    (e) =>
      e.id === args.get('exam') &&
      e.kind === (physical ? 'physical' : 'behavioral') &&
      e.id !== 'adversarial_blind_audit',
  )
  const checking = chosen && args.get('step') === 'check' && !!exam
  const lib = useLibrary()
  const base = lib.data?.runs.find((r) => human(r) && ref(r) && r.run_id === args.get('baseline'))
  const q = useActivity(!physical && checking ? base?.run_id : undefined)
  const n = q.data?.valid_swipes
  const valid =
    base &&
    !q.error &&
    !q.data?.online &&
    n !== undefined &&
    (n >= 20 || args.get('partial') === [base.run_id, n, exam?.id].join('/'))
  return (
    <div className="stack">
      <Steps
        size="small"
        current={
          checking
            ? ['progress', 'result', 'report', 'diff'].includes(view)
              ? 3
              : 2
            : chosen
              ? 1
              : 0
        }
        items={['选考法', '选题组', '检查环境', '开考与报告'].map((title) => ({ title }))}
      />
      <div className="flow-body stack">
        {!chosen ? (
          <>
            <h2>你更关心哪种差距？</h2>
            <Choice
              art={<Diagram id="quick_check" />}
              name="硬件准不准"
              text="体能考对照机器规划与实际触点，不需要真人标准卷。只有实体模式会动机械臂。"
              next={() => go('guide', { task: 'test', kind: 'physical' })}
            />
            <Choice
              art={<Diagram id="feed_scroll_audit" />}
              name="操作像不像人"
              text="仿人考要选一份真人标准卷，比较刷屏、聊天和换机节奏。考场不会驱动实体机架。"
              next={() => go('guide', { task: 'test', kind: 'behavior' })}
            />
          </>
        ) : !checking ? (
          <SelectPaper exams={exams} physical={physical} />
        ) : (
          <>
            <div className="row">
              <h2>{exam.title}</h2>
              <Button
                onClick={() =>
                  go('guide', { task: 'test', kind, exam: exam.id, baseline: base?.run_id })
                }
              >
                返回选卷
              </Button>
            </div>
            {physical ? (
              <Physical guided cfg={cfg} exam={exam} />
            ) : !lib.data || q.isLoading ? (
              <Loading error={lib.error} />
            ) : !valid ? (
              <Alert
                type="warning"
                message="标准卷缺失、录制未结束或样本数量已变动，请返回选卷核对。"
              />
            ) : (
              <>
                <p>
                  对照「{title(base)}」 · 有效滑动 <b>{n}</b> 条{n < 20 ? '，本次不含综合模型' : ''}
                </p>
                <Behavior guided cfg={cfg} exam={exam} />
              </>
            )}
          </>
        )}
      </div>
    </div>
  )
}

function Challenge({ exams, cfg }: { exams: Exam[]; cfg: Settings }) {
  const { args } = useDeskRoute()
  const [aiming, setAiming] = useState(false)
  const humanId = args.get('human')
  const archive = useArchive()
  const exam = exams.find((e) => e.id === 'puppet_human_mirror')
  if (!exam) return <Alert message="未找到镜像挑战卷，请检查配置。" />
  const partner = archive.data?.find(
    (e) => e.kind === 'human_mirror' && e.run_id === humanId && e.exam_id === exam.id,
  )
  return (
    <div className="stack">
      <Steps
        size="small"
        current={humanId ? 2 : aiming ? 1 : 0}
        items={['连接靶纸', '人手答题', '机器答题', '逐题对照'].map((title) => ({ title }))}
      />
      <div className="flow-body stack">
        <h2>
          {humanId
            ? '人手卷已保存，轮到机器了'
            : aiming
              ? '靶纸已就绪，可以开始答题'
              : '先把手机切成靶纸'}{' '}
          <HelpTerm term="human_mirror" />
        </h2>
        <p>
          {humanId
            ? '只用电脑可选离线体验。想验证设备，请选择对应的运行方式。'
            : '切换后，跟着手机上的目标完成 20 题。你做完之前不会向机器发送动作。'}
        </p>
        {humanId && !partner ? (
          archive.isFetching ? (
            <Loading />
          ) : (
            <Alert
              type="warning"
              message="找不到这份人手卷，请重新挑战。"
              action={<Button onClick={() => go('guide', { task: 'pk' })}>重新挑战</Button>}
            />
          )
        ) : (
          <>
            {partner && (
              <div className="good">
                <CheckCircleFilled /> {partner.title} · <code>{partner.run_id.slice(-8)}</code>{' '}
                已配对待考
              </div>
            )}
            <Physical
              key={humanId}
              hand={!humanId}
              exam={exam}
              cfg={cfg}
              guided
              onReady={setAiming}
            />
          </>
        )}
      </div>
    </div>
  )
}

function GuidedExam({ pk }: { pk: boolean }) {
  const settings = useSettings()
  const exams = useExams()
  if (!settings.data || !exams.data)
    return (
      <Loading
        error={settings.error || exams.error}
        retry={() => {
          void settings.refetch()
          void exams.refetch()
        }}
      />
    )
  const Form = pk ? Challenge : Machine
  return <Form cfg={settings.data} exams={exams.data} />
}

export default function Guided() {
  const { view, args, desk } = useDeskRoute()
  const expert = ['expert', 'physical', 'exam'].includes(view)
  const raw = args.get('task') || ''
  const task = view === 'guide' && Object.hasOwn(tasks, raw) ? (raw as Task) : undefined
  const resume = args.get('resume')
  return (
    <>
      <div className="heading flow-heading">
        <div className="tools">
          {task && (
            <Button
              onClick={() => go('home')}
              aria-label="返回任务选择"
              icon={<ArrowLeftOutlined />}
            />
          )}
          <h1>{expert ? '考试工作台' : task ? tasks[task][0] : '你这次想做什么？'}</h1>
        </div>
        <Segmented
          value={expert ? '自由选卷' : '任务引导'}
          options={['任务引导', '自由选卷']}
          onChange={(v) => {
            if (v === '自由选卷') go('expert', { resume: task ? desk : undefined })
            else if (resume?.startsWith('guide?')) location.hash = resume
            else go('home')
          }}
        />
      </div>
      {expert ? (
        <Workbench key={desk} />
      ) : !task ? (
        <Launchpad />
      ) : (
        <section className="workflow" key={task}>
          {task === 'try' ? (
            <Offline />
          ) : task === 'record' ? (
            <Recording />
          ) : (
            <GuidedExam pk={task === 'pk'} />
          )}
        </section>
      )}
    </>
  )
}
