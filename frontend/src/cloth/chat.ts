import { emit } from './events'
import { byId, place, coords, type Layout } from './layout'
import { landscape } from './landscape'

const labels: Record<string, string> = {
  backspace: '⌫',
  space: '空格',
  shift: '⇧',
  mode: '系统',
  enter: '发送',
}

export function chat(layout: Layout) {
  const input = byId<HTMLInputElement>('input')
  const list = byId('messages')
  const keys = byId('keys')
  byId('avatar').innerHTML = landscape(0)
  let incoming: string | undefined
  let received: number | undefined
  let focused: number | undefined
  type Centre = [number, number] | null
  let previous: { up: number; xy: Centre } | undefined
  let backspaces = 0
  let index = 0
  let upper = false

  function append(text: string, mine = false) {
    const bubble = document.createElement('p')
    bubble.textContent = text
    if (mine) bubble.className = 'mine'
    list.append(bubble)
    list.scrollTop = list.scrollHeight
  }

  function receive() {
    incoming = layout.replies[index % layout.replies.length]
    append(incoming)
    received = performance.now()
    byId('online').textContent = '在线'
    emit('chat.msg_received', {
      msg_id: 'in' + index++,
      char_count: incoming.length,
      is_question: incoming.endsWith('？'),
    })
  }

  function focus() {
    if (focused != null) return
    focused = performance.now()
    emit('chat.input_focus', { read_latency_ms: received == null ? null : focused - received })
  }

  function send() {
    if (!input.value.trim()) return
    append(input.value, true)
    const now = performance.now()
    emit('chat.msg_sent', {
      msg_id: 'out' + Date.now(),
      char_count: [...input.value].length,
      compose_duration_ms: now - (focused ?? now),
      backspace_count: backspaces,
      reply_to_char_count: incoming?.length ?? null,
    })
    input.value = ''
    focused = previous = undefined
    backspaces = 0
    byId('online').textContent = '正在输入…'
    window.setTimeout(receive, 1200 + (((index - 1) * 733) % 2601))
  }

  function record(key: string, down?: number, btn?: HTMLElement) {
    focus()
    const up = performance.now()
    const box = btn ? coords(btn) : null
    const xy: Centre = box ? [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2] : null
    if (key === 'backspace') backspaces++
    emit('chat.key_press', {
      key,
      is_backspace: key === 'backspace',
      key_center_px: xy,
      hold_ms: down == null ? null : up - down,
      flight_ms: previous && down != null ? down - previous.up : null,
      prev_key_dist_px:
        previous?.xy && xy ? Math.hypot(xy[0] - previous.xy[0], xy[1] - previous.xy[1]) : null,
      target_bbox_px: box,
    })
    previous = { up, xy }
  }

  function mode() {
    input.readOnly = !input.readOnly
    keys.hidden = !input.readOnly
    byId('mode').textContent = input.readOnly ? '系统键盘' : '内置键盘'
    if (!input.readOnly) input.focus()
    else input.blur()
  }

  byId('mode').onclick = mode
  input.onfocus = input.onclick = focus
  let downTime: number | undefined
  input.onkeydown = (e) => {
    downTime = performance.now()
    if (e.key === 'Enter' && !e.isComposing) send()
  }
  input.addEventListener('input', (event) => {
    const e = event as InputEvent
    record(e.inputType?.startsWith('delete') ? 'backspace' : e.data || 'input', downTime)
    downTime = undefined
  })
  byId('btn_send').onclick = send

  for (const [id, box] of Object.entries(layout.chat_dm)) {
    const existing = document.getElementById(id)
    if (existing) {
      place(existing, id, box)
      continue
    }
    const btn = document.createElement('button')
    btn.id = id
    const key = id.replace('key_', '')
    const quick = id.startsWith('quick_')
    const label = quick ? layout.quick[Number(id.at(-1)) - 1] : labels[key] || key
    btn.textContent = label
    btn.dataset.label = label
    btn.className = quick ? 'quick' : key.length === 1 ? 'letter' : 'special'
    const downs = new Map<number, number>()
    btn.onpointerdown = (e) => {
      if (e.button !== 0) return
      downs.set(e.pointerId, performance.now())
      btn.setPointerCapture(e.pointerId)
      focus()
    }
    btn.onpointercancel = btn.onlostpointercapture = (e) => downs.delete(e.pointerId)
    // A second finger need not generate a compatibility click.
    btn.onpointerup = (e) => {
      const down = downs.get(e.pointerId)
      if (down == null) return
      downs.delete(e.pointerId)
      press(down)
    }
    btn.onclick = (e) => {
      if (e.detail === 0) press()
    } // Keyboard or assistive activation.
    function press(down?: number) {
      if (key === 'shift') {
        upper = !upper
        keys.classList.toggle('upper', upper)
        return
      }
      if (key === 'mode') return mode()
      if (key === 'enter') return send()
      record(key, down, btn)
      if (key === 'backspace') input.value = [...input.value].slice(0, -1).join('')
      else input.value += key === 'space' ? ' ' : upper ? label.toUpperCase() : label
      input.scrollLeft = input.scrollWidth
    }
    keys.append(btn)
    place(btn, id, box)
  }

  let drag: { id: number; y: number } | undefined
  list.onpointerdown = (e) => {
    drag = { id: e.pointerId, y: e.clientY }
    list.setPointerCapture(e.pointerId)
  }
  list.onpointermove = (e) => {
    if (drag?.id !== e.pointerId) return
    list.scrollTop += drag.y - e.clientY
    drag.y = e.clientY
  }
  list.onpointerup =
    list.onpointercancel =
    list.onlostpointercapture =
      (e) => {
        if (drag?.id === e.pointerId) drag = undefined
      }
  let last = 0
  list.onscroll = () => {
    if (drag) emit('chat.scroll', { delta_y_px: list.scrollTop - last })
    last = list.scrollTop
  }
  append('今天路过河边，发现一条开满花的小路。')
  append('听起来很适合散步！', true)
  append('还有一家新开的咖啡店 ☕')
  append('下次一起去吧', true)
  receive()
}
