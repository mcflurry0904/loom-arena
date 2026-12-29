import { useState } from 'react'
import { Button, Select, Slider } from 'antd'
import type { Action, Physical, Point } from './snapshot'
import { format } from './experiments'

/** 仅在归档中的前 100 段上缩放，绝不把选区当作全卷重新评分。 */
export function Timeline({ lanes }: { lanes: Record<string, Point[]> }) {
  const [range, setRange] = useState([0, 100])
  const [focus, setFocus] = useState('')
  const [detail, setDetail] = useState('')
  const entries = Object.entries(lanes).sort(([a], [b]) => a.localeCompare(b))
  const end = entries.reduce(
    (max, [, intervals]) => intervals.reduce((v, [, t]) => Math.max(v, t), max),
    0,
  )
  if (!end) return null
  const from = (range[0] * end) / 100
  const until = (range[1] * end) / 100
  const scale = (ms: number) => (100 * (ms - from)) / (until - from)
  return (
    <section className="ins-panel">
      <div className="ins-line">
        <h3>各槽触控时间轴</h3>
        <Button
          size="small"
          onClick={() => {
            setFocus('')
            setRange([0, 100])
            setDetail('')
          }}
        >
          查看全部
        </Button>
      </div>
      <p>点槽号聚焦，拖动两端放大时间段。每槽展示归档中的前 100 段，筛选不改变全卷分数。</p>
      <div className="ins-line">
        <code>{format(from / 1000, 2)} s</code>
        <code>{format(until / 1000, 2)} s</code>
      </div>
      <Slider
        range={{ draggableTrack: true }}
        ariaLabelForHandle={['开始位置', '结束位置']}
        tooltip={{ open: false }}
        value={range}
        onChange={(v: number[]) => {
          if (v[1] > v[0]) {
            setRange(v)
            setDetail('')
          }
        }}
      />
      {entries.map(([id, intervals]) => (
        <div key={id} className="ins-lane">
          <button
            type="button"
            aria-pressed={id === focus}
            onClick={() => {
              setFocus(focus === id ? '' : id)
              setDetail('')
            }}
          >
            {id}
          </button>
          <div className="ins-track" style={{ opacity: focus && focus !== id ? 0.3 : 1 }}>
            {intervals.map(([a, b], i) => {
              if (a >= until || b <= from) return null
              const label = `${id} ${format(a / 1000)}–${format(b / 1000)} s 接触 ${format(b - a, 2)} ms`
              return (
                <button
                  key={i}
                  type="button"
                  aria-label={label}
                  title={label}
                  onFocus={() => setDetail(label)}
                  onMouseEnter={() => setDetail(label)}
                  onClick={() => setDetail(label)}
                  style={{
                    left: Math.max(0, scale(a)) + '%',
                    width: Math.min(100, scale(b)) - Math.max(0, scale(a)) + '%',
                  }}
                />
              )
            })}
          </div>
        </div>
      ))}
      <p className="ins-number" aria-live="polite">
        {detail || '悬停或选中时间条查看接触时长'}
      </p>
    </section>
  )
}

const faultNames: Record<string, string> = { missed: '漏点', split: '断触', stuck: '粘手' }
function actionLabel(a: Action, i: number) {
  const issues = a.anomalies.map((k) => faultNames[k] || k)
  if (a.status !== 'completed') issues.push('未完成')
  return [String(i + 1).padStart(2, '0'), a.label, ...issues].join(' ')
}

function Plot({ action, resolution }: { action: Action; resolution: Point }) {
  const [index, setIndex] = useState(0)
  const [width, height] = resolution
  const intent = action.l1_intent.pixel_xy ?? action.l1_intent.start_px
  const plan = action.l2_projected_px
  const strokes = action.l4_strokes.map((s) => s.events)
  const points = strokes.flat()
  const point = points[index]
  const r = Math.max(width, height) / 54
  const lineWidth = r / 3
  return (
    <div className="ins-plot">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="意图、规划和触控轨迹">
        <rect width={width} height={height} rx={r} fill="#F7F8FA" />
        {[0.25, 0.5, 0.75].map((k) => (
          <path
            key={k}
            d={`M${width * k} 0v${height} M0 ${height * k}h${width}`}
            fill="none"
            stroke="#e1e6ec"
            strokeWidth={lineWidth / 6}
          />
        ))}
        {intent && (
          <path
            d={`M${intent[0] - r * 2} ${intent[1]}h${r * 4} M${intent[0]} ${intent[1] - r * 2}v${r * 4}`}
            stroke="#697785"
            strokeWidth={lineWidth / 2}
          />
        )}
        <polyline
          points={plan.join(' ')}
          fill="none"
          stroke="#2563eb"
          strokeWidth={lineWidth * 1.7}
        />
        {plan[0] && (
          <circle
            cx={plan[0][0]}
            cy={plan[0][1]}
            r={r}
            fill="none"
            stroke="#2563eb"
            strokeWidth={lineWidth}
          />
        )}
        {strokes.map((s, i) => {
          const first = s[0]
          const last = s.at(-1)
          if (!first || !last) return null
          return (
            <g key={i} stroke="#047857" strokeWidth={lineWidth} fill="none">
              <polyline
                points={s.map((p) => [p.x_px, p.y_px]).join(' ')}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <circle cx={first.x_px} cy={first.y_px} r={r * 0.5} fill="#047857">
                <title>第 {i + 1} 笔起点</title>
              </circle>
              <circle cx={last.x_px} cy={last.y_px} r={r * 0.85}>
                <title>第 {i + 1} 笔终点</title>
              </circle>
            </g>
          )
        })}
        {point && (
          <circle
            cx={point.x_px}
            cy={point.y_px}
            r={r * 0.68}
            fill="#047857"
            stroke="white"
            strokeWidth={r / 5}
          />
        )}
      </svg>
      <div>
        <div className="ins-legends">
          <span>＋ 意图</span>
          <span>○ 规划</span>
          <span>● 实测起点 ○ 终点</span>
        </div>
        <p>
          落点误差 <code>{format(action.metrics.error_px)} px</code> 规划偏移{' '}
          <code>{format(action.metrics.plan_error_px)} px</code>
        </p>
        {point ? (
          <>
            <p>
              第{' '}
              <code>
                {index + 1}/{points.length}
              </code>{' '}
              个触点 距首点 <code>{format(point.t_host_ms - points[0].t_host_ms, 2)} ms</code>
            </p>
            <code>
              X {format(point.x_px)} Y {format(point.y_px)} px
            </code>
            {points.length > 1 && (
              <Slider
                ariaLabelForHandle="查看触点"
                min={0}
                max={points.length - 1}
                value={index}
                tooltip={{ open: false }}
                onChange={setIndex}
              />
            )}
          </>
        ) : (
          <p>本次动作未采到完整触点，请核对设备与回执。</p>
        )}
      </div>
    </div>
  )
}

export function Trajectory({ report }: { report: Physical }) {
  const [slot, setSlot] = useState('')
  const [trace, setTrace] = useState('')
  const all = report.actions
  const ids = [...new Set(all.map((a) => a.l1_intent.phone_id))]
  const visible = all.filter((a) => !slot || a.l1_intent.phone_id === slot)
  const chosen =
    visible.find((a) => a.trace_id === trace) ??
    visible.find((a) => a.anomalies.length || a.status !== 'completed') ??
    visible.find((a) => a.l1_intent.start_px) ??
    visible[0]
  if (!chosen) return null
  const resolution = report.slots?.[chosen.l1_intent.phone_id]?.screen_resolution
  return (
    <section className="ins-panel">
      <div className="ins-line">
        <h3>逐笔回看</h3>
        <div className="ins-actions">
          <Select
            aria-label="查看槽位"
            value={slot}
            onChange={setSlot}
            style={{ width: 142 }}
            options={[
              { label: '全部槽位', value: '' },
              ...ids.map((id) => ({ value: id, label: id })),
            ]}
          />
          <Select
            aria-label="查看动作"
            value={chosen.trace_id}
            onChange={setTrace}
            style={{ width: 226, maxWidth: '100%' }}
            options={visible.map((a) => ({
              value: a.trace_id,
              label: actionLabel(a, all.indexOf(a)),
            }))}
          />
        </div>
      </div>
      {Array.isArray(resolution) &&
      resolution.length === 2 &&
      resolution.every((n) => Number.isFinite(n) && n > 0) ? (
        <Plot key={chosen.trace_id} action={chosen} resolution={resolution} />
      ) : (
        <p className="ins-warn">
          旧报告缺少槽位 <code>{chosen.l1_intent.phone_id}</code> 的屏幕尺寸，无法还原轨迹。
          落点误差 <code>{format(chosen.metrics.error_px)} px</code>。
        </p>
      )}
    </section>
  )
}
