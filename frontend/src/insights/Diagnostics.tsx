import { Button, Tag } from 'antd'
import { DownOutlined, UpOutlined } from '@ant-design/icons'
import { useState, type ReactNode } from 'react'
import { HelpTerm } from '../Guide'
import { go } from '../navigation'
import { Formula } from './Formula'
import { format } from './experiments'
import { evidence, gateInfo, risks } from './math'
import {
  contribution,
  equation,
  layers,
  areas,
  type Behavior,
  type Physical,
  type Area,
  type Audit,
  type AuditCase,
} from './snapshot'
import { Trajectory, Timeline } from './Charts'

function Detail({ index }: { index?: number }) {
  const [open, setOpen] = useState(false)
  return (
    index != null && (
      <>
        <Button type="link" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? '收起原理' : '看公式和例子'}
        </Button>
        {open && (
          <>
            <Button onClick={() => go('lessons', { chapter: String(index) })}>
              去公式实验室动手试
            </Button>
            <Formula chapter={index} />
          </>
        )}
      </>
    )
  )
}

interface MetricProps {
  name: string
  caption: string
  reading: string
  tone?: 'warn' | 'fail' | 'muted'
  children: ReactNode
}

function Metric({ name, caption, reading, tone, children }: MetricProps) {
  const [open, setOpen] = useState(false)
  return (
    <div className="ins-row">
      <button
        type="button"
        className="ins-metric"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <span>{name}</span>
        <small>{caption}</small>
        <code className={tone ? 'ins-' + tone : ''}>{reading}</code>
        {open ? <UpOutlined /> : <DownOutlined />}
      </button>
      {open && <div className="ins-explain">{children}</div>}
    </div>
  )
}

const modules: Record<string, string> = {
  touch_health: '触控完整性',
  grid_accuracy: '落点精度',
  swipe_fidelity: '滑动保真度',
  timing_solenoid: '电磁铁时序',
  backlash: '双向背隙',
  relay: '跨槽接力',
}

export function PhysicalReview({ s }: { s: Physical }) {
  const [attention, setAttention] = useState(false)
  const failed = s.checks.filter((c) => c.status === 'FAIL')
  const missing = s.checks.filter((c) => c.status === 'N/A')
  const checks = attention ? [...failed, ...missing] : s.checks
  return (
    <>
      <section className="ins-panel">
        <div className="ins-line">
          <h3>
            {s.actions.length} 次动作，{failed.length} 项未通过，{missing.length} 项缺测
          </h3>
          {failed.length + missing.length > 0 && (
            <Button
              size="small"
              type={attention ? 'primary' : 'default'}
              onClick={() => setAttention(!attention)}
            >
              {attention ? '显示全部' : '只查异常与缺测'}
            </Button>
          )}
        </div>
        <p>
          屏幕实测对照规划。规划与原始意图的偏移只供观察。
          {s.mode === 'human_mirror' && '人手挑战使用引导轨迹和估算毫米值。'}
        </p>
        {!!failed.length && (
          <p className="ins-fail">
            优先复核 {[...new Set(failed.map((c) => modules[c.module] ?? c.module))].join('、')}
          </p>
        )}
        {s.recommendations.map((note, i) => (
          <p key={i}>{note}</p>
        ))}
        {s.mirror && <p>已配对人手同卷，查看「原始报告」中的机手对照图。</p>}
      </section>
      <Trajectory report={s} />
      <h3>逐项看是否达标</h3>
      <p>点击一行查看测量方法。缺测项不能当作通过。</p>
      {checks.map((c) => {
        const [title, tip, expression, lesson] = gateInfo(c.metric)
        const tone = c.status === 'FAIL' ? 'fail' : c.status === 'N/A' ? 'muted' : undefined
        const value = format(c.value, 5)
        const result = c.status === 'FAIL' ? '未通过' : c.status === 'N/A' ? '缺测' : '通过'
        return (
          <Metric
            key={c.module + c.metric}
            name={title}
            caption={(modules[c.module] ?? c.module) + ' ' + c.threshold}
            reading={value + ' ' + c.unit + ' ' + result}
            tone={tone}
          >
            <p>{tip}</p>
            <code>{expression}</code>
            <p>
              当前值{' '}
              <code>
                {value} {c.unit}
              </code>{' '}
              判定条件{' '}
              <code>
                {c.threshold} {c.unit}
              </code>{' '}
              {result}
            </p>
            <small>{c.metric}</small>
            <Detail index={lesson} />
          </Metric>
        )
      })}
    </>
  )
}

export function BehaviorReview({ s, onRecord }: { s: Behavior; onRecord: () => void }) {
  const [active, setActive] = useState<Area>(
    () => [...layers].sort((a, b) => contribution(s, b) - contribution(s, a))[0],
  )
  const health = s.health
  const layer = s.layers[active]
  const rows = Object.entries(layer.risks).sort(([, a], [, b]) => b - a)
  const initial = s.hints[0]
  const gaps = health?.gaps
  return (
    <>
      <section className="ins-panel">
        <div className="ins-line">
          <h3>
            暴露风险分 <code>{format(s.total_score, 2)} / 100</code>
          </h3>
          <span>参考卷 {s.baseline.name}</span>
        </div>
        <p>
          {s.counts.strokes} 次触控，{s.counts.slots}{' '}
          个槽位。分数越高，偏离参考行为越明显。不能据此预测平台处罚概率。
        </p>
        {initial && (
          <div className="ins-tip">
            <strong>
              先查 {initial.target_repo} {initial.parameter}
            </strong>
            <p>
              {initial.finding.split('\u3000')[0]}。{initial.recommendation}
            </p>
          </div>
        )}
        <div className="ins-line">
          <span>
            标准卷有效滑动 <code>{health?.valid_swipes ?? '—'} / 20</code>
            {health?.ml_missing ? '，还差 ' + health.ml_missing + ' 条' : ''}
            <HelpTerm term="ml" />
          </span>
          {(!gaps || gaps.length > 0) && (
            <Button onClick={onRecord} size="small">
              补录真人标准卷
            </Button>
          )}
        </div>
        {!gaps && (
          <p className="ins-warn">旧报告未记录样本覆盖情况。请用原来的两份考卷重新分析。</p>
        )}
        {gaps && gaps.length > 0 && (
          <details className="ins-warning">
            <summary>查看 {gaps.length} 项样本缺口</summary>
            <ul>
              {gaps.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          </details>
        )}
        <details>
          <summary>总分怎么算</summary>
          <p>只用有分数的层，按本次实际权重合成。</p>
          <code>{equation(s)}</code>
          <Detail index={8} />
        </details>
      </section>
      <h3>四项诊断</h3>
      <p>
        切换检查项，展开下方任一指标查看本卷读数。分项颜色按 35 与 65 分提示，整卷判定以报告为准。
      </p>
      <div className="ins-areas">
        {layers.map((k) => {
          const score = s.layers[k].score
          return (
            <button key={k} type="button" onClick={() => setActive(k)} aria-pressed={k === active}>
              <strong>{areas[k]}</strong>
              <code>{format(score, 2)}</code>
              <span className="ins-gauge">
                <i
                  style={{
                    width: (score ?? 0) + '%',
                    background:
                      score != null && score > 65
                        ? '#bb3535'
                        : score != null && score > 35
                          ? '#b45309'
                          : '#047857',
                  }}
                />
              </span>
              <small>
                {s.weights[k] ? '计入总分 ' + format(contribution(s, k), 2) + ' 分' : '未计入总分'}
              </small>
            </button>
          )
        })}
      </div>
      {!rows.length && <p>本层没有可供比较的样本，请检查上方的样本缺口。</p>}
      {rows.map(([key, value]) => {
        const [name, tip, expression, chapter] = risks[key] ?? [key, '详见原始报告的专业明细。', '']
        const points = s.attribution[active + '.' + key]
        const share = (layer.metrics.contributions as Record<string, number> | undefined)?.[key]
        const readings = evidence(s, active, key)
        return (
          <Metric
            key={key}
            name={name}
            caption={points == null ? '未计入总分' : '计入总分 ' + format(points, 2) + ' 分'}
            tone={value > 65 ? 'fail' : value > 35 ? 'warn' : undefined}
            reading={format(value, 2) + ' / 100'}
          >
            <p>{tip}</p>
            <code>{expression}</code>
            {expression.includes('R(') && <p>R 将括号中的值限制在 0 到 1 之间，再乘以 100。</p>}
            {readings.map((note) => (
              <p key={note}>
                <code>{note}</code>
              </p>
            ))}
            <p>
              单项风险 <code>{format(value, 4)}</code>
              {share != null && points != null && (
                <>
                  ，层内贡献 × 实际层权重
                  <code>
                    {' '}
                    {format(share, 4)} × {format(s.weights[active], 4)} ≈ {format(points, 4)}
                  </code>{' '}
                  分
                </>
              )}
            </p>
            <small>{key}</small>
            <Detail index={chapter} />
          </Metric>
        )
      })}
      {s.charts.candidate?.lanes && <Timeline lanes={s.charts.candidate.lanes} />}
      {s.hints.length > 1 && (
        <details>
          <summary>全部排查建议（{s.hints.length}）</summary>
          {s.hints.map((hint, i) => (
            <div className="ins-tip" key={i}>
              <strong>
                {hint.target_repo} {hint.parameter}
              </strong>
              <p>{hint.recommendation}</p>
              <small>{hint.finding}</small>
            </div>
          ))}
        </details>
      )}
    </>
  )
}

export function auditBucket(c: AuditCase) {
  const alarm = c.verdict === 'FAIL' || c.verdict === 'HIGH_RISK'
  if (c.fault) return alarm ? 'tp' : 'fn'
  return alarm ? 'fp' : c.verdict === 'PASS' ? 'tn' : 'inconclusive'
}

const buckets = { tp: '捕获', fn: '漏报', tn: '正常通过', fp: '误报', inconclusive: '待复核' }

export function AuditReview({ s }: { s: Audit }) {
  const [active, setActive] = useState<keyof typeof buckets>()
  const m = s.matrix
  const cases = active ? s.cases.filter((c) => auditBucket(c) === active) : s.cases
  return (
    <>
      <h3>考官混淆矩阵</h3>
      <p>
        给考官一组答案已知的样本，看看它漏掉了哪些故障、错判了哪些正常操作。点下方数字查看样本。
      </p>
      <p>
        捕获 {m.tp}/{m.tp + m.fn} 误报 {m.fp} 正常通过 {m.tn}/{m.tn + m.fp + m.inconclusive}{' '}
        {s.holdout_source === 'recorded_human' ? '真人留出' : '合成留出'}
      </p>
      <div className="ins-areas">
        {(['tp', 'fn', 'tn', 'fp'] as const).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setActive(active === key ? undefined : key)}
            aria-pressed={active === key}
          >
            {buckets[key]}{' '}
            <code className={m[key] && (key === 'fn' || key === 'fp') ? 'ins-fail' : ''}>
              {m[key]}
            </code>
          </button>
        ))}
      </div>
      {s.notes.map((note) => (
        <p key={note}>{note}</p>
      ))}
      <Detail index={13} />
      <div className="ins-line">
        <h3>
          {active ? buckets[active] : '全部样本'}（{cases.length}）
        </h3>
        <div className="ins-actions">
          {m.inconclusive > 0 && (
            <Button danger onClick={() => setActive('inconclusive')}>
              待复核 {m.inconclusive}
            </Button>
          )}
          {active && (
            <Button size="small" onClick={() => setActive(undefined)}>
              查看全部
            </Button>
          )}
        </div>
      </div>
      {cases.map((c) => {
        const k = auditBucket(c)
        return (
          <details key={c.name}>
            <summary>
              <Tag color={k === 'tp' || k === 'tn' ? 'green' : 'red'}>{buckets[k]}</Tag>
              {c.name} <code>{c.verdict}</code>
            </summary>
            <pre>{JSON.stringify(c.evidence, null, 2)}</pre>
          </details>
        )
      })}
    </>
  )
}
