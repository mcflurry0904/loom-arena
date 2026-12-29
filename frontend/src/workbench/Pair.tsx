import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Select, Steps } from 'antd'
import { params, resultPath } from '../api/client'
import { request } from '../api/http'
import { FileView } from '../archive/Compare'
import { Loading, labels } from '../common'
import { HelpTerm } from '../Guide'
import type { Action, Physical } from '../insights/snapshot'
import { go } from '../navigation'

function usePaper(id: string) {
  const url = resultPath(id, 'json')
  return useQuery({
    queryKey: ['snapshot', url],
    queryFn: ({ signal }) => request<Physical>(url, { signal }),
  })
}

function Strokes({ report, group, color }: { report: Physical; group: number; color: string }) {
  return (
    <g stroke={color} strokeWidth={2} strokeLinecap="round" fill="none">
      {report.actions
        .filter((a) => a.group === group)
        .map((a) => {
          const size = report.slots?.[a.l1_intent.phone_id]?.screen_resolution
          if (!size) return null
          const [w, h] = size
          return a.l4_strokes.map((s, i) => {
            const points = s.events.map((e) => [(e.x_px / w) * 180, (e.y_px / h) * 320])
            return points.length ? (
              <g key={a.trace_id + i}>
                <polyline points={points.join(' ')} />
                <circle cx={points[0][0]} cy={points[0][1]} r="5" fill={color} fillOpacity=".25" />
                <circle cx={points.at(-1)![0]} cy={points.at(-1)![1]} r="2" fill={color} />
              </g>
            ) : null
          })
        })}
    </g>
  )
}

function readings(actions: Action[]) {
  return actions.map((a, i) => {
    const events = a.l4_strokes[0]?.events
    const duration = events?.length
      ? Math.round(events.at(-1)!.t_host_ms - events[0].t_host_ms)
      : null
    const peak = a.metrics.velocity_peak_ratio
    return (
      <div key={a.trace_id}>
        <small>第 {i + 1} 笔</small> <b>{duration === null ? '缺测' : duration + ' ms'}</b>
        {peak != null && (
          <span>
            {' '}
            · 峰速在 <b>{(peak * 100).toFixed(1)}%</b>
          </span>
        )}
        {a.anomalies.length > 0 && <span className="warn"> · 笔画异常，排除配对</span>}
      </div>
    )
  })
}

export default function Pair({ machine, human }: { machine: string; human: string }) {
  const a = usePaper(human),
    b = usePaper(machine)
  const [step, setStep] = useState<number>()
  const [show, setShow] = useState(false)
  if (!a.data || !b.data) return <Loading error={a.error || b.error} />
  const hand = a.data,
    robot = b.data
  const url = resultPath(machine) + params({ human })
  if (robot.mirror?.human_id !== human) {
    // Only plot already verified targets. For a different partner the server rechecks geometry.
    return <FileView title="指定人手同卷对照" url={url} />
  }
  const groups = [...new Map(hand.actions.map((x) => [x.group, x.label]))]
  const group = step ?? groups[0][0]
  const humanColor = '#0a8269',
    robotColor = '#2563eb'
  return (
    <div className="stack">
      <Steps
        size="small"
        current={3}
        items={['连接靶纸', '人手答题', '机器答题', '逐题对照'].map((title) => ({ title }))}
      />
      <Alert
        showIcon
        type="info"
        message={
          <>
            {labels[robot.mode]} · {robot.banner} <HelpTerm term="source" />
          </>
        }
      />
      <div className="tools">
        <Button type="primary" onClick={() => setShow(!show)}>
          {show ? '逐题回看' : '查看完整对照与下载'}
        </Button>
        <Button onClick={() => go('result', { rid: machine })}>机器报告</Button>
        <Button onClick={() => go('result', { rid: human })}>人手报告</Button>
      </div>
      {show ? (
        <FileView title="机手同卷对照" url={url} />
      ) : (
        <div className="duel">
          <svg viewBox="-6 -6 192 332" aria-label="同题两条触控轨迹" role="img">
            <rect width="180" height="320" rx="10" fill="#F7F8FA" stroke="#E5E7EB" />
            <path d="M90 0V320 M0 160H180" stroke="#CBD5E1" strokeDasharray="3 4" />
            <Strokes report={hand} group={group} color={humanColor} />
            <Strokes report={robot} group={group} color={robotColor} />
          </svg>
          <div className="stack">
            <h2>同一道题，两条触控轨迹</h2>
            <p>按两块屏幕宽高对齐，大圆是起点，小点是终点。点击和长按可能只看到一个点。</p>
            <Select
              aria-label="查看题号"
              value={group}
              options={groups.map(([value, label]) => ({
                value,
                label: '第 ' + value + ' 题 · ' + label,
              }))}
              onChange={setStep}
            />
            <div>
              <h3 style={{ color: humanColor }}>人手</h3>
              {readings(hand.actions.filter((x) => x.group === group))}
            </div>
            <div>
              <h3 style={{ color: robotColor }}>机器</h3>
              {readings(robot.actions.filter((x) => x.group === group))}
            </div>
            <div className="tools">
              {groups.map(([n]) => (
                <button type="button" key={n} aria-pressed={n === group} onClick={() => setStep(n)}>
                  {n}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
