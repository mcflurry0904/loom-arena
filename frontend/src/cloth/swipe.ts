import { type Decision, emit } from './events'
import { byId, place, type Layout } from './layout'
import { landscape } from './landscape'

export function swipe(layout: Layout) {
  const deck = byId('deck')
  const profile = byId('profile')
  const stamp = byId('stamp')
  let index = 0
  let card = layout.cards[index]
  let photo = 0
  let shown = 0
  let busy = false
  let drag: { start: PointerEvent; prev: PointerEvent; latest: PointerEvent } | null = null
  place(deck, 'card', layout.swipe_deck.card)

  function paint() {
    byId('art').innerHTML = landscape(index + photo)
    byId('progress').innerHTML = Array.from({ length: card.photos }, (_, p) =>
      p === photo ? '<i class="on"></i>' : '<i></i>',
    ).join('')
  }

  function show() {
    card = layout.cards[index % layout.cards.length]
    photo = 0
    profile.classList.remove('open')
    const meta = document.createElement('small')
    meta.textContent = `${card.km} km · 附近`
    profile.querySelector('h1')!.replaceChildren(`${card.name} ${card.age}`, meta)
    profile.querySelector('p')!.textContent = card.bio
    byId('tags').replaceChildren(
      ...card.tags.map((tag) => {
        const el = document.createElement('span')
        el.textContent = tag
        return el
      }),
    )
    paint()
    deck.style.transition = 'none'
    deck.style.transform = ''
    stamp.textContent = ''
    busy = false
    shown = performance.now()
    emit('card.shown', {
      card_id: String(index),
      bio_length: card.bio.length,
      photo_count: card.photos,
      tag_count: card.tags.length,
      complexity_score: card.complexity,
    })
  }

  function decide(decision: Decision, trigger: 'button' | 'drag') {
    if (busy) return
    busy = true
    drag = null
    emit('swipe.decision', {
      card_id: String(index),
      decision,
      trigger,
      dwell_before_decision_ms: performance.now() - shown,
      card_complexity: card.complexity,
    })
    deck.style.transition = 'transform .24s ease-in'
    deck.style.transform =
      decision === 'superlike'
        ? 'translateY(-110vh)'
        : decision === 'nope'
          ? 'translateX(-130vw) rotate(-20deg)'
          : 'translateX(130vw) rotate(20deg)'
    index++
    window.setTimeout(show, 250)
  }

  for (const action of ['nope', 'superlike', 'like'] as const) {
    const btn = byId('btn_' + action)
    place(btn, btn.id, layout.swipe_deck[btn.id])
    btn.onclick = () => decide(action, 'button')
  }
  deck.onpointerdown = (e) => {
    if (busy || !e.isPrimary) return
    deck.setPointerCapture(e.pointerId)
    deck.style.transition = 'none'
    drag = { start: e, prev: e, latest: e }
  }
  deck.onpointermove = (e) => {
    if (!drag || e.pointerId !== drag.start.pointerId) return
    const dx = e.clientX - drag.start.clientX
    const angle = Math.max(-18, Math.min(18, dx / 22))
    deck.style.transform = `translateX(${dx}px) rotate(${angle}deg)`
    stamp.textContent = Math.abs(dx) < 18 ? '' : dx > 0 ? '喜欢' : '跳过'
    stamp.style.color = dx > 0 ? '#006837' : '#b42138'
    if (e.timeStamp - drag.prev.timeStamp > 48) drag.prev = drag.latest
    drag.latest = e
  }
  function reset(e: PointerEvent) {
    if (drag?.start.pointerId !== e.pointerId) return
    drag = null
    deck.style.transform = ''
    stamp.textContent = ''
  }
  deck.onpointercancel = deck.onlostpointercapture = reset
  deck.onpointerup = (e) => {
    if (!drag || e.pointerId !== drag.start.pointerId) return
    const dx = e.clientX - drag.start.clientX
    const dt = e.timeStamp - drag.start.timeStamp
    const v = (e.clientX - drag.prev.clientX) / Math.max(1, e.timeStamp - drag.prev.timeStamp)
    const card_id = String(index)
    if (Math.abs(dx) >= innerWidth * 0.24 || (Math.abs(dx) > 8 && Math.abs(v) > 0.65)) {
      decide(dx > 0 ? 'like' : 'nope', 'drag')
      return
    }
    deck.style.transition = 'transform .35s cubic-bezier(.2,1.6,.4,1)'
    reset(e)
    if (Math.abs(dx) >= 12 || dt > 500) {
      emit('swipe.rebound', { card_id, drag_distance_px: Math.abs(dx) })
    } else if (e.clientY >= innerHeight * 0.62 || profile.classList.contains('open')) {
      emit('card.detail_toggle', { card_id, expanded: profile.classList.toggle('open') })
    } else if (Math.abs(e.clientX / innerWidth - 0.5) > 0.05) {
      const next = e.clientX > innerWidth / 2
      photo = (photo + (next ? 1 : -1) + card.photos) % card.photos
      paint()
      emit('card.photo_switch', { card_id, photo_index: photo, direction: next ? 'next' : 'prev' })
    }
  }
  show()
}
