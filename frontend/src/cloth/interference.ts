import { emit } from './events'
import { coords, place, type Layout } from './layout'

export function slider(btn: HTMLButtonElement, done: (success: boolean) => void) {
  let start: { id: number; x: number } | undefined
  const geometry = () => {
    const { left, right, width, height } = btn.getBoundingClientRect()
    const thumb = Math.min(height, width * 0.4)
    return { left, right, width, thumb, travel: Math.max(1, width - thumb) }
  }
  const reset = (e: PointerEvent) => {
    if (start?.id !== e.pointerId) return
    start = undefined
    btn.style.setProperty('--x', '0px')
  }
  btn.onpointerdown = (e) => {
    if (start) return
    const { left, thumb, width } = geometry()
    if (e.clientX <= left + Math.max(thumb * 1.5, width * 0.35)) {
      start = { id: e.pointerId, x: e.clientX }
      btn.setPointerCapture(e.pointerId)
    }
  }
  btn.onpointermove = (e) => {
    if (!start || start.id !== e.pointerId || !btn.hasPointerCapture(e.pointerId)) return
    const { travel } = geometry()
    btn.style.setProperty('--x', Math.min(travel, Math.max(0, e.clientX - start.x)) + 'px')
  }
  btn.onpointerup = (e) => {
    if (!start || start.id !== e.pointerId || !btn.hasPointerCapture(e.pointerId)) return
    const { right, thumb, travel } = geometry()
    const passed = (e.clientX - start.x) / travel >= 0.88 || e.clientX >= right - thumb * 0.65
    reset(e)
    done(passed)
  }
  btn.onpointercancel = btn.onlostpointercapture = reset
}

export function setupInterference(layout: Layout) {
  let prefs = window.__LOOM_CLOTH_SETTINGS__ ?? {
    enabled: true,
    default_probability: 0.12,
    types: Object.keys(layout.overlay),
  }
  window.addEventListener('cloth:settings', ({ detail }) => {
    prefs = detail
  })
  const overlay = document.createElement('aside')
  overlay.hidden = true
  document.body.append(overlay)

  function popup(kind: string, interference_id: string) {
    if (!overlay.hidden || !Object.hasOwn(layout.overlay, kind)) return
    const slide = kind === 'slide_captcha'
    const promo = kind === 'promo_popup'
    overlay.innerHTML = '<section><h2></h2><p></p></section><button></button>'
    overlay.querySelector('h2')!.textContent = slide ? '滑动验证' : promo ? '漫游会员' : '互相喜欢'
    overlay.querySelector('p')!.textContent = slide
      ? '向右拖到滑轨末端'
      : promo
        ? '解锁更多附近的人'
        : '你们有共同的兴趣'
    const btn = overlay.querySelector('button')!
    btn.setAttribute('aria-label', slide ? '滑动验证' : promo ? '关闭' : '继续探索')
    btn.textContent = slide ? '' : promo ? '×' : '继续探索'
    btn.className = slide ? 'slider' : ''
    place(btn, kind, layout.overlay[kind])
    overlay.hidden = false
    const started = performance.now()
    emit('interference.shown', { interference_id, kind, dismiss_bbox_px: coords(btn) })
    function done(success: boolean) {
      emit('interference.dismissed', {
        interference_id,
        kind,
        reaction_ms: performance.now() - started,
        success,
      })
      overlay.hidden = success
    }
    if (slide) slider(btn, done)
    else btn.onclick = () => done(true)
  }
  window.addEventListener('cloth:inject', ({ detail }) =>
    popup(detail.kind, detail.interference_id),
  )
  let actions = 0
  window.addEventListener('cloth:event', ({ detail }) => {
    if (
      !prefs.enabled ||
      !['swipe.decision', 'chat.msg_sent', 'chat.key_press'].includes(detail.event_type)
    )
      return
    if (++actions >= 6 && Math.random() < prefs.default_probability) {
      actions = 0
      window.setTimeout(() => {
        popup(prefs.types[Math.floor(Math.random() * prefs.types.length)], 'local_' + Date.now())
      }, 280)
    }
  })
}
