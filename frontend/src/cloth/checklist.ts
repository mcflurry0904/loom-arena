import { connect, send, navigate } from '../mobile/channel'
import { goals, SampleCounters } from './counters'

const panel = document.createElement('details')
panel.id = 'checklist'
panel.dataset.recorder = ''
panel.innerHTML = `
  <summary aria-label="标准卷通关清单">
    <span>标准卷通关清单</span>
    <span class="check-marks" aria-hidden="true">${goals.map(() => '<i></i>').join('')}</span>
  </summary>
  <div class="check-body">
    <div class="check-title"><strong>标准卷通关清单</strong><button type="button">回考场</button></div>
    <ul>${goals
      .map(([key, label]) => `<li data-check="${key}">${label}<span></span></li>`)
      .join('')}</ul>
    <p>有效拖拽至少 80 毫秒、6 个采样点。按平时的习惯操作，随时可以保存。</p>
  </div>`
const header = document.querySelector('header')
if (header?.lastElementChild) header.lastElementChild.before(panel)
else document.body.append(panel)

panel.querySelector('button')!.onclick = () => navigate('mobile')
window.addEventListener(
  'pointerdown',
  (event) => {
    if (event.target instanceof Node && !panel.contains(event.target)) panel.open = false
  },
  { passive: true, capture: true },
)
window.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') panel.open = false
})

const notice = document.createElement('div')
notice.id = 'samples-ready'
notice.setAttribute('role', 'status')
document.body.append(notice)

const params = new URLSearchParams(location.search)
let storageKey: string
let samples: SampleCounters

function publish() {
  send({ type: 'checklist', counts: samples.counts })
}

function display() {
  const { counts } = samples
  const marks = panel.querySelectorAll('.check-marks i')
  goals.forEach(([key, , goal], i) => {
    const row = panel.querySelector(`[data-check="${key}"]`)!
    const done = counts[key] >= goal
    marks[i].classList.toggle('done', done)
    row.classList.toggle('done', done)
    row.querySelector('span')!.textContent = `${counts[key]} / ${goal}`
  })
  const ready = goals.every(([key, , goal]) => counts[key] >= goal)
  panel.classList.toggle('complete', ready)
  return ready
}

function restore(runId: string | null) {
  const key = JSON.stringify(['cloth', runId, params.get('slot_id') || 'phone_01'])
  if (storageKey === key) return
  storageKey = key
  let saved
  try {
    saved = JSON.parse(sessionStorage.getItem(key) || 'null')
  } catch {
    /* Storage may be disabled in embedded browsers. */
  }
  samples = new SampleCounters(innerWidth, saved)
  display()
  publish()
}

restore(params.get('run_id'))
window.addEventListener('loom:recording', (event) => restore(event.detail.run_id))
window.addEventListener('loom:recorded', ({ detail }) => {
  if (!samples.accept(detail)) return
  try {
    sessionStorage.setItem(storageKey, JSON.stringify(samples.counts))
  } catch {
    /* Continue with per-page counts. */
  }
  const wasReady = panel.classList.contains('complete')
  if (display() && !wasReady) {
    notice.textContent = '样本已饱满，可随时交卷'
    window.setTimeout(() => {
      notice.textContent = ''
    }, 4500)
  }
  publish()
})
connect('cloth', (message) => {
  if (message.type === 'sync_ready') publish()
})
