import { connect, currentSlot, navigate } from './channel'
import { byId } from './dom'

const current = currentSlot()
const editor = byId('editor')
const input = byId<HTMLInputElement>('slot-input')
const change = byId('change-slot')
const modes = ['puppet', 'cloth'] as const
const presets = byId('presets')
const lights = document.querySelectorAll('.channel circle')
byId('slot').textContent = current

function measurements() {
  byId('geometry').textContent = `${innerWidth} × ${innerHeight} CSS px · DPR ${devicePixelRatio}`
}
measurements()
window.addEventListener('resize', measurements)

function indicate() {
  for (const preset of presets.querySelectorAll('button')) {
    preset.setAttribute('aria-pressed', String(preset.value === input.value))
  }
}

for (let n = 1; n <= 8; n++) {
  const preset = document.createElement('button')
  preset.type = 'button'
  preset.textContent = '0' + n
  preset.value = 'phone_0' + n
  preset.setAttribute('aria-label', preset.value)
  preset.onclick = () => {
    input.value = preset.value
    indicate()
  }
  presets.append(preset)
}
input.oninput = indicate

function edit(open: boolean) {
  editor.hidden = !open
  change.setAttribute('aria-expanded', String(open))
  change.textContent = open ? '取消' : '切换槽位'
  if (open) {
    input.value = current
    indicate()
    presets.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus()
  } else change.focus()
}

change.onclick = () => edit(editor.hidden)
editor.onkeydown = (event) => {
  if (event.key === 'Escape') edit(false)
}
editor.onsubmit = (event) => {
  event.preventDefault()
  if (input.value === current) {
    edit(false)
    return
  }
  const url = new URL(location.href)
  url.searchParams.set('slot_id', input.value)
  location.replace(url.href)
}
byId('retry').onclick = () => location.reload()
for (const mode of modes) byId(mode).onclick = () => navigate(mode)

function progress(rounds: number) {
  byId('rounds').textContent = `${rounds}/5 轮`
  lights.forEach((light, i) => light.classList.toggle('complete', i < rounds))
}

connect(
  'mobile',
  (message) => {
    if (message.type !== 'sync_ready' && message.type !== 'offline') return
    const ready = message.type === 'sync_ready'
    document.body.dataset.state = ready ? 'ready' : 'offline'
    byId('status').textContent = ready ? '已连接' : '已断开'
    byId('rtt').textContent = ready ? message.rtt_ms.toFixed(1) + ' ms' : '— ms'
    byId('warning').hidden = ready
    byId('detail').textContent = ready ? '' : message.detail
    byId('next').textContent = ready
      ? '可以直接选择，也可以等电脑发来任务。'
      : '请确认手机与电脑连接同一局域网。'
    progress(ready ? message.rounds : 0)
    for (const mode of modes) byId<HTMLButtonElement>(mode).disabled = !ready
  },
  progress,
)
