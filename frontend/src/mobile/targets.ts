import { byId } from './dom'
import type { Feedback, Pair, Prompt } from './protocol'

const angles = { 'x+': 0, 'x-': 180, 'y+': 90, 'y-': -90 }

export function target({ intent, screen }: Prompt, width: number, height: number) {
  const local = ([x, y]: Pair): Pair => [(x * width) / screen[0], (y * height) / screen[1]]
  if (intent.type === 'tap') {
    return { start: local(intent.pixel_xy), end: null, duration: intent.dwell_ms }
  }
  return { start: local(intent.start_px), end: local(intent.end_px), duration: intent.duration_ms }
}

export function guide(paper: HTMLCanvasElement, question: Prompt) {
  const { count, step, trace, direction, module } = question
  const { width, height } = paper.getBoundingClientRect()
  const { start, end, duration } = target(question, width, height)
  const [x, y] = start
  Object.assign(paper.dataset, {
    trace,
    step,
    count,
    start: JSON.stringify(start),
    end: JSON.stringify(end),
    duration,
  })

  // Keep the prompt off the target. The overlay never captures pointer events.
  const top = Math.min(y, end?.[1] ?? y)
  const bottom = height - Math.max(y, end?.[1] ?? y)
  document.body.classList.toggle('low', top < 150 && bottom > top)
  document.body.classList.toggle('dock', top < 80 && bottom >= 80)
  document.body.classList.toggle('inset', top < 80 && bottom < 80)
  byId('target').setAttribute('transform', `translate(${x} ${y})`)
  byId('route').toggleAttribute('hidden', !end)
  byId('speed').hidden = !end
  byId('burst').toggleAttribute('hidden', count <= 1)
  byId('hold').toggleAttribute('hidden', module !== 'timing_solenoid' || count > 1)
  byId('approach').toggleAttribute('hidden', !direction)
  if (direction) byId('approach').setAttribute('transform', `rotate(${angles[direction]})`)
  if (end) {
    const [u, v] = end
    const path = 'M' + start + 'L' + end
    byId('corridor').setAttribute('d', path)
    byId('flow').setAttribute('d', path)
    const angle = (Math.atan2(v - y, u - x) * 180) / Math.PI
    byId('finish').setAttribute('transform', `translate(${u} ${v}) rotate(${angle})`)
  }
}

export function instruction({ mode, intent, count, module }: Prompt) {
  if (mode !== 'human_mirror') return '机器执行中，请勿触屏'
  if (intent.type === 'swipe') return `从十字滑到箭头 · ${intent.duration_ms} ms`
  if (count > 1) return `在同一靶心连续点击 ${count} 次`
  if (module === 'timing_solenoid') return `按住 ${intent.dwell_ms} ms，圆环填满时松开`
  return '轻触十字中心'
}

export function describe(result: Feedback, question: Prompt) {
  const measured = result.frechet_px ?? result.error_px
  const issues: Record<string, string> = { missed: '漏点', split: '断触', stuck: '粘手' }
  const notes = [...new Set(result.anomalies)].map((k) => issues[k] || k)
  if (result.dwell_error_ms != null && question.module === 'timing_solenoid') {
    notes.push('时差 ' + Math.round(result.dwell_error_ms) + ' ms')
  }
  const sign = { PASS: '✓', WARN: '△', FAIL: '×' }[result.status]
  const label = result.frechet_px == null ? '偏差 ' : '轨迹偏差 '
  const value = measured == null ? '未测到落点' : label + measured.toFixed(1) + ' px'
  return [sign + ' ' + value, ...notes].join(' · ')
}
