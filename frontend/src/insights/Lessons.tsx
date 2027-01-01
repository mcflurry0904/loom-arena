import { Button, Slider } from 'antd'
import { ExportOutlined, ReloadOutlined } from '@ant-design/icons'
import { useState, type PointerEvent } from 'react'
import { experiments, clampStep, format, type Experiment } from './experiments'
import { Textbook, textbook } from './Formula'
import { go, useDeskRoute } from '../navigation'
import './insights.css'

const blocks = [
  '手指动作',
  '',
  '',
  '会话与多机',
  '',
  '统计与模型',
  '',
  '',
  '',
  '机械执行',
  '',
  '',
  '',
  '考官自检',
]

export function Lab({ exp }: { exp: Experiment }) {
  const [value, setValue] = useState(exp.start)
  const steps = Math.min(Math.round((exp.max - exp.min) / exp.step), 60)
  const data = Array.from({ length: steps + 1 }, (_, i) => clampStep(exp, i / steps))
  const yValues = data.map(exp.predict)
  const low = Math.min(...yValues)
  const high = Math.max(...yValues)
  const x = (v: number) => 56 + (318 * (v - exp.min)) / (exp.max - exp.min)
  const y = (v: number) => 145 - (126 * (exp.predict(v) - low)) / (high - low || 1)
  const change = (e: PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    setValue(clampStep(exp, (((e.clientX - rect.left) / rect.width) * 395 - 56) / 318))
  }
  return (
    <div className="ins-lab">
      <div>
        <div className="ins-line">
          <strong>动手试一试</strong>
          <Button
            size="small"
            type="text"
            icon={<ReloadOutlined />}
            onClick={() => setValue(exp.start)}
          >
            重置
          </Button>
        </div>
        <p>{exp.context}</p>
        <div className="ins-line">
          <span>{exp.control}</span>
          <code>
            {format(value)} {exp.unit}
          </code>
        </div>
        <Slider
          min={exp.min}
          max={exp.max}
          step={exp.step}
          value={value}
          ariaLabelForHandle={exp.control}
          onChange={setValue}
          tooltip={{ open: false }}
        />
        <div className="ins-line">
          {exp.result}
          <output aria-live="polite">{format(exp.predict(value), 4)}</output>
        </div>
        <p>{exp.explain(value)}</p>
      </div>
      <svg
        role="img"
        aria-label={exp.result + '随' + exp.control + '的变化'}
        viewBox="0 0 395 178"
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId)
          change(e)
        }}
        onPointerMove={(e) => {
          if (e.currentTarget.hasPointerCapture(e.pointerId)) change(e)
        }}
      >
        <g fill="#64748b" fontSize={12} textAnchor="end">
          {[0, 1, 2, 3].map((i) => (
            <g key={i}>
              <path d={`M56 ${19 + 42 * i}h318`} stroke="#d9e1ed" strokeDasharray="4 5" />
              <text x={47} y={23 + 42 * i}>
                {format(high - (i * (high - low)) / 3, 2)}
              </text>
            </g>
          ))}
          <text x={56} y={167} textAnchor="start">
            {exp.min}
          </text>
          <text x={374} y={167}>
            {exp.max}
          </text>
          <text x={215} y={167} textAnchor="middle">
            {exp.control} {exp.unit}
          </text>
        </g>
        <path d={`M56 145H374M56 19V145`} stroke="#b8c6d8" fill="none" />
        <polyline
          points={data.map((v) => `${x(v)},${y(v)}`).join(' ')}
          stroke="#2563EB"
          fill="none"
          strokeWidth={2.5}
        />
        <path
          d={`M56 ${y(value)}H${x(value)}V145`}
          fill="none"
          stroke="#047857"
          strokeDasharray="3 4"
        />
        <circle cx={x(value)} cy={y(value)} r={6} fill="#047857" stroke="white" strokeWidth={2} />
      </svg>
    </div>
  )
}

export default function Lessons() {
  const { args } = useDeskRoute()
  const index = Number(args.get('chapter'))
  const chapter = Number.isInteger(index) && experiments[index] ? index : 0
  const back = args.get('returnTo') || ''
  const returnTo = /^(report|result)\?/.test(back) ? back : undefined
  function setChapter(i: number) {
    go('lessons', { chapter: String(i), returnTo }, true)
  }
  return (
    <section className="ins ins-school">
      <div className="ins-line">
        <div>
          <h1>公式实验室</h1>
          <p>拖动滑杆或图上的点，看看指标如何变化。教学样例不会修改考卷。</p>
        </div>
        <div className="tools">
          {returnTo && (
            <Button type="primary" href={'#' + returnTo}>
              返回报告
            </Button>
          )}
          <Button href={textbook} target="_blank" rel="noopener" icon={<ExportOutlined />}>
            完整教材
          </Button>
        </div>
      </div>
      <div className="ins-syllabus">
        <div className="ins-outline" aria-label="课程目录">
          {experiments.map((exp, i) => (
            <div key={i}>
              {blocks[i] && <small>{blocks[i]}</small>}
              <button
                type="button"
                className="ins-chapter"
                onClick={() => setChapter(i)}
                aria-current={chapter === i ? 'step' : undefined}
              >
                <code>{String(i + 1).padStart(2, '0')}</code> {exp.title}
              </button>
            </div>
          ))}
        </div>
        <div className="ins-lecture">
          <div className="ins-line">
            <h2>{experiments[chapter].title}</h2>
            <div className="ins-actions">
              <Button disabled={!chapter} onClick={() => setChapter(chapter - 1)}>
                上一课
              </Button>
              <code>
                {chapter + 1}/{experiments.length}
              </code>
              <Button
                disabled={chapter === experiments.length - 1}
                onClick={() => setChapter(chapter + 1)}
              >
                下一课
              </Button>
            </div>
          </div>
          <Lab exp={experiments[chapter]} key={chapter} />
          <Textbook chapter={chapter} />
        </div>
      </div>
    </section>
  )
}
