import { useState } from 'react'
import { Button, Checkbox, Collapse, Input, InputNumber, Select, Tag } from 'antd'
import { PlayCircleFilled, ReloadOutlined, SettingOutlined } from '@ant-design/icons'
import { busy, useEnvironment, useJob, useStart } from '../api/hooks'
import type { Exam, Run, Settings, Environment } from '../api/types'
import { date, Health, option, ref, title } from '../common'
import { HelpTerm } from '../Guide'
import { go, useDeskRoute } from '../navigation'
import { missing, indicator } from './readiness'

export function Devices({
  env,
  problems,
  check,
  checking,
}: {
  env?: Environment
  problems: string[]
  check: () => void
  checking: boolean
}) {
  return (
    <div className="equipment-status">
      <div className="row">
        <div className="tools">
          <span>3D 虚拟舞台</span>
          <Tag color={env?.stage.length ? 'success' : 'default'}>
            {!env ? '检测中' : env.stage.length ? env.stage.length + ' 台在线' : '未连接'}
          </Tag>
          <span>动作网关</span>
          <Tag color={env?.gateway === 'ready' || env?.hardware_ready ? 'success' : 'default'}>
            {indicator(env, 0).rack}
          </Tag>
        </div>
        <Button
          icon={<ReloadOutlined />}
          type="text"
          size="small"
          loading={checking}
          onClick={check}
        >
          重新检查
        </Button>
      </div>
      {problems.map((p) => (
        <p key={p}>{p}</p>
      ))}
    </div>
  )
}

interface Props {
  exams: Exam[]
  cfg: Settings
  base?: Run
  simulation?: Run[]
}

// Both the developer sandbox and virtual probe expose the same motion parameters.
// A main assessment can never use a synthetic answer or dispatch to physical hardware.
export default function Workbench({ exams, cfg, base, simulation }: Props) {
  const testing = !!simulation
  const { args } = useDeskRoute()
  const [sample, choose] = useState(base?.run_id)
  const refs = simulation?.filter(ref)
  const human = testing ? (refs?.find((r) => r.run_id === sample) ?? refs?.[0]) : base
  const [method, setMethod] = useState<'capture' | 'gateway'>('capture')
  const mode = testing ? 'sim_local' : method
  const [selected, setExam] = useState('')
  const scopes = exams.filter((e) => e.kind === 'behavioral' && e.id !== 'adversarial_blind_audit')
  const exam = scopes.find((e) => e.id === selected)
  const [name, setName] = useState('')
  const [seconds, duration] = useState<number | null>(null)
  const [port, setPort] = useState<number | null>(null)
  const [actions, setActions] = useState<number | null>(Math.min(cfg.actions, 500))
  const [strategy, setStrategy] = useState('naive_round_robin')
  const [confirmed, confirm] = useState(false)
  const environment = useEnvironment(!testing)
  const env = environment.isError ? undefined : environment.data
  const problems = missing(mode, env, cfg.slots)
  const job = useJob()
  const start = useStart()
  const active = mode === 'gateway'
  const time = seconds ?? exam?.seconds ?? 180
  const valid =
    human &&
    !problems.length &&
    (!active || confirmed) &&
    !busy(job.data) &&
    (mode === 'capture'
      ? time >= 1 && time <= 3600 && (port === null || (port >= 1 && port <= 65535))
      : actions && actions >= 1 && actions <= 500)
  const label = testing ? '离线模拟' : active ? '虚拟机柜探针' : 'Weaver 旁路'
  function launch() {
    if (!valid || !human) return
    confirm(false)
    start.mutate({
      mode,
      exam_id: exam?.id ?? '',
      baseline: human.run_id,
      name: name.trim() || label + ' ' + date(),
      ...(mode === 'capture'
        ? { duration: time, weaver_port: port ?? undefined }
        : { actions: actions!, strategy }),
    })
  }
  const fields = (
    <div className="stack">
      {!testing && (
        <label className="field">
          作答方式
          <Select
            aria-label="作答方式"
            id="capture-mode"
            value={method}
            onChange={(v) => {
              setMethod(v)
              confirm(false)
            }}
            options={[
              { value: 'capture', label: '旁路记录正在运行的 Weaver（只读）' },
              { value: 'gateway', label: '虚拟机柜主动探针（仅限空闲虚拟驱动）' },
            ]}
          />
        </label>
      )}
      <label className="field">
        审查范围
        <Select
          aria-label="审查范围"
          value={selected}
          onChange={setExam}
          options={[
            { value: '', label: '综合行为评测' },
            ...scopes.map((e) => ({ value: e.id, label: e.title })),
          ]}
        />
      </label>
      {exam && (
        <div className="explain">
          <strong>{exam.purpose}</strong>
          {exam.focus.map((f) => (
            <span key={f}>{f}</span>
          ))}
        </div>
      )}
      <div className="pair">
        {mode === 'capture' ? (
          <>
            <label className="field">
              记录时长（秒）
              <InputNumber precision={0} min={1} max={3600} value={time} onChange={duration} />
            </label>
            <label className="field">
              Weaver 端口
              <InputNumber
                precision={0}
                min={1}
                max={65535}
                placeholder="可选，用于逐笔核验"
                value={port}
                onChange={setPort}
              />
            </label>
          </>
        ) : (
          <>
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
                min={1}
                max={500}
                precision={0}
                value={actions}
                onChange={setActions}
              />
            </label>
          </>
        )}
      </div>
      <label className="field">
        机器答卷备注名
        <Input
          id="run-name"
          value={name}
          maxLength={128}
          onChange={(e) => setName(e.target.value)}
          placeholder={label + ' ' + date()}
        />
      </label>
    </div>
  )
  return (
    <div className="stack">
      {testing ? (
        <>
          <label className="field">
            模拟参考卷
            <Select
              options={refs?.map(option)}
              value={human?.run_id}
              onChange={choose}
              placeholder="请先试跑一次离线示例"
            />
          </label>
          <Health run={human} />
          {fields}
        </>
      ) : (
        <>
          <div className="row">
            <h2>
              机器作答{' '}
              <Tag color="blue" bordered={false}>
                唯一考生
              </Tag>
            </h2>
            <Button
              type="text"
              onClick={() => go('home', { baseline: args.get('baseline') ?? undefined })}
            >
              上一步，换答卷
            </Button>
          </div>
          <p>
            标准答案取自「{human && title(human)}」
            {args.has('partial') ? '，本次不含综合模型。' : '。'}
          </p>
          <Devices
            env={env}
            problems={environment.error ? ['暂时无法读取设备状态。'] : problems}
            checking={environment.isFetching}
            check={() => void environment.refetch()}
          />
          <div>
            <h3>
              {active ? '虚拟机柜主动探针' : '记录正在运行的 Weaver'} <HelpTerm term={method} />
            </h3>
            <p>
              {active
                ? '用内置策略向虚拟网关发动作，仅供联调。'
                : '请先让 Weaver 在舞台上运行。考场只读触控，可随时提前交卷。'}
            </p>
            <small>
              {exam?.title ?? '综合行为评测'} ·{' '}
              {active
                ? cfg.slots.length + ' 台，每台 ' + (actions ?? 0) + ' 次动作'
                : '记录 ' +
                  time +
                  ' 秒' +
                  (port ? ' · 逐笔核验来源' : ' · 未填端口时按虚拟舞台记录')}
            </small>
          </div>
          <Collapse
            size="small"
            items={[
              {
                key: 'advanced',
                label: (
                  <span>
                    <SettingOutlined /> 高级设置 / 切换方式
                  </span>
                ),
                children: fields,
              },
            ]}
          />
          {active && (
            <Checkbox checked={confirmed} onChange={(e) => confirm(e.target.checked)}>
              已确认虚拟机柜空闲，允许发送动作
            </Checkbox>
          )}
        </>
      )}
      <div className="flow-nav">
        <Button
          type="primary"
          size="large"
          id="behavior-start"
          loading={start.isPending}
          disabled={!valid}
          onClick={launch}
          icon={<PlayCircleFilled />}
        >
          {testing ? '开始离线模拟' : active ? '启动虚拟机柜探针' : '旁路记录正在运行的 Weaver'}
        </Button>
      </div>
    </div>
  )
}
