import { collect } from './capture'
import { connect, navigate, now, send } from './channel'
import { byId } from './dom'
import type { Feedback, Prompt, Sample } from './protocol'
import { describe, guide, instruction } from './targets'

const paper = byId<HTMLCanvasElement>('paper')
const context = paper.getContext('2d')
if (!context) throw new Error('此浏览器无法打开触控画布')
const ink = context
const timeline = byId('timeline')
const circle = byId<SVGCircleElement>('charge')
const feedback = byId('feedback')
const points = new Map<number, Sample>()
const motion = matchMedia('(prefers-reduced-motion: no-preference)')
let question: Prompt | undefined
let answered = false
let remaining = 0
let tick = 0
let slot = ''

byId('home').onclick = () => navigate('mobile')
byId('cloth').onclick = () => navigate('cloth')
paper.oncontextmenu = (event) => event.preventDefault()

function resize() {
  const { width, height } = paper.getBoundingClientRect()
  const scale = devicePixelRatio || 1
  paper.width = Math.round(width * scale)
  paper.height = Math.round(height * scale)
  ink.setTransform(scale, 0, 0, scale, 0, 0)
  ink.lineCap = 'round'
  if (question) guide(paper, question)
}
resize()
window.addEventListener('resize', resize)

function charge(started: number, duration: number) {
  const ratio = Math.max(0, Math.min(1, (now() - started) / duration))
  circle.setAttribute('stroke-dashoffset', String(1 - ratio))
  if (ratio < 1) tick = requestAnimationFrame(() => charge(started, duration))
  else circle.setAttribute('stroke', '#08876E')
}

function draw(point: Sample) {
  const { x_px: x, y_px: y, action, pointer_id: id } = point
  const prev = points.get(id)
  if (action === 'down') {
    ink.beginPath()
    ink.arc(x, y, 6, 0, 2 * Math.PI)
    ink.fillStyle = '#08876E'
    ink.fill()
    ink.lineWidth = 1.5
    ink.strokeStyle = 'white'
    ink.stroke()
    if (
      question?.module === 'timing_solenoid' &&
      question.intent.type === 'tap' &&
      question.count === 1 &&
      !answered
    ) {
      cancelAnimationFrame(tick)
      charge(point.ts_ms, question.intent.dwell_ms)
    }
  } else if (prev) {
    const ds = Math.hypot(x - prev.x_px, y - prev.y_px)
    const speed = (1000 * ds) / Math.max(1, point.ts_ms - prev.ts_ms) / paper.clientWidth
    ink.strokeStyle = speed < 0.6 ? '#08876E' : speed < 2 ? '#2563EB' : '#D97706'
    ink.lineWidth = 4
    ink.beginPath()
    ink.moveTo(prev.x_px, prev.y_px)
    ink.lineTo(x, y)
    ink.stroke()
  }
  if (action === 'up' || action === 'cancel') {
    cancelAnimationFrame(tick)
    points.delete(id)
    if (action === 'cancel') resetCharge()
    else if (remaining > 0) byId('remaining').textContent = String(--remaining)
  } else points.set(id, point)
}

// Non-target phones still upload contacts with an empty trace for relay crosstalk checks.
const capture = collect(paper, draw, (events) => {
  send({ type: 'touch_batch', trace: answered ? '' : question?.trace || '', events })
})

function resetCharge() {
  cancelAnimationFrame(tick)
  circle.setAttribute('stroke-dashoffset', '1')
  circle.removeAttribute('stroke')
}

function reset() {
  resetCharge()
  capture.reset()
  points.clear()
  answered = false
  document.body.classList.remove('answered')
  ink.clearRect(0, 0, paper.width, paper.height)
  feedback.hidden = true
}

function idle(status: string, detail: string, finished = false) {
  reset()
  question = undefined
  for (const key of Object.keys(paper.dataset)) delete paper.dataset[key]
  document.body.classList.remove('active', 'low', 'dock', 'inset')
  byId('speed').hidden = true
  byId('mode').textContent = '提线靶纸'
  byId('exam').textContent = slot
  byId('progress').textContent = ''
  byId('state').textContent = status
  byId('detail').textContent = detail
  const received = timeline.querySelectorAll('.PASS,.WARN,.FAIL').length
  byId('summary').textContent = `本机收到 ${received} 次反馈`
  byId('summary').hidden = !finished || !received
  timeline.replaceChildren()
}

function prompt(msg: Prompt) {
  reset()
  question = msg
  remaining = msg.count
  document.body.classList.add('active')
  guide(paper, msg)
  if (msg.step === 1 || timeline.childElementCount !== msg.total) {
    timeline.replaceChildren(
      ...Array.from({ length: msg.total }, () => document.createElement('i')),
    )
  }
  timeline.children[msg.step - 1]?.classList.add('current')
  byId('exam').textContent = msg.exam
  byId('mode').textContent = msg.mode === 'human_mirror' ? '人手同卷' : '机器体能'
  byId('progress').textContent = msg.step + '/' + msg.total
  byId('remaining').textContent = String(remaining)
  byId('instruction').textContent = msg.label
  byId('hint').textContent = instruction(msg)
  byId('instruction').hidden = false
  byId('hint').hidden = false
  if (motion.matches) {
    for (const id of ['guide', 'cue']) byId(id).animate?.([{ opacity: 0.35 }, { opacity: 1 }], 145)
  }
}

function respond(msg: Feedback) {
  if (!question || question.trace !== msg.trace) return
  answered = true
  document.body.classList.add('answered')
  cancelAnimationFrame(tick)
  timeline.children[msg.step - 1]?.classList.replace('current', msg.status)
  feedback.dataset.status = msg.status
  feedback.textContent = describe(msg, question)
  byId('hint').hidden = true
  byId('instruction').hidden = true
  feedback.hidden = false
}

connect('puppet', (message) => {
  switch (message.type) {
    case 'sync_ready':
      capture.setReady(true)
      slot = message.slot_id
      byId('rtt').textContent = 'RTT ' + message.rtt_ms.toFixed(1) + ' ms'
      idle('靶纸已就绪', '请在电脑上选好体能卷，保持手机方向不变')
      break
    case 'offline':
      capture.setReady(false)
      byId('rtt').textContent = 'RTT —'
      idle('连接已断开', message.detail)
      break
    case 'step_prompt':
      prompt(message)
      break
    case 'step_feedback':
      respond(message)
      break
    case 'exam_end':
      idle('本次考试已结束', message.detail, true)
      break
  }
})
