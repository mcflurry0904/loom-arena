import { afterEach, expect, it, vi } from 'vitest'
import { emit } from './events'

// Run the SDK as a host page would, with actual DOM lifecycle events and mocked wires.
afterEach(() => {
  document.body.replaceChildren()
  delete document.body.dataset.scene
  delete window.loomFinish
  delete window.__LOOM_CLOTH_SETTINGS__
  delete window.LOOM_ARENA_CONFIG
  history.replaceState(null, '', '/')
  vi.useRealTimers()
})

it('publishes settings, uses the synchronized start time, retries unsaved actions and closes the session once', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  history.replaceState(null, '', '/cloth/swipe?run_id=trial&slot_id=phone_02')
  document.body.dataset.scene = 'swipe_deck'
  window.LOOM_ARENA_CONFIG = { account_id: 'subject' }
  const scene = { enabled: false, types: ['slide_captcha'], default_probability: 0 }
  const close = vi.fn()
  vi.stubGlobal(
    'WebSocket',
    class {
      close = close
    },
  )
  const requests: string[] = []
  const batches = vi.fn()
  const sessions = vi.fn()
  let offline = true
  const anchor = performance.timeOrigin + performance.now() + 5000
  vi.stubGlobal('fetch', async (url: string, opts: RequestInit) => {
    const route = new URL(url).pathname
    requests.push(route)
    switch (route) {
      case '/api/v1/clock/ping':
        return Response.json({ server_ts_ms: performance.timeOrigin + performance.now() + 5000 })
      case '/api/v1/ingest/scene':
        return Response.json({ interference: scene })
      case '/api/v1/sessions':
        sessions(JSON.parse(String(opts.body)))
        return Response.json({ session_id: 'current' })
      case '/api/v1/ingest/batch':
        batches(JSON.parse(String(opts.body)))
        return offline
          ? new Response(null, { status: 503 })
          : Response.json({ strokes: 0, ui_events: 1 })
      case '/api/v1/sessions/current/end':
        return Response.json({ discarded: 0 })
      default:
        throw Error('unexpected request ' + route)
    }
  })
  const confirmed = vi.fn()
  window.addEventListener('loom:recorded', confirmed)
  await import('./arena-bridge')
  await vi.waitFor(() => expect(document.querySelector('[data-session-id=current]')).not.toBeNull())
  expect(requests.filter((r) => r.endsWith('/ping'))).toHaveLength(5)
  expect(window.__LOOM_CLOTH_SETTINGS__).toEqual(scene)
  const registration = sessions.mock.calls[0][0]
  expect(registration).toMatchObject({
    run_id: 'trial',
    account_id: 'subject',
    slot_id: 'phone_02',
    scene: 'swipe_deck',
  })
  expect(Math.abs(registration.metadata.offset_ms - 5000)).toBeLessThan(100)
  expect(registration.started_at_ms).toBeGreaterThanOrEqual(anchor)
  emit('swipe.rebound', { card_id: 'test', drag_distance_px: 13 })
  window.dispatchEvent(new Event('pagehide'))
  await vi.waitFor(() => expect(document.body.textContent).toContain('暂未保存'))
  expect(confirmed).not.toHaveBeenCalled()
  expect(await window.loomFinish!()).toBe(false)
  expect(requests.some((r) => r.endsWith('/end'))).toBe(false)
  offline = false
  expect(await window.loomFinish!()).toBe(true)
  expect(await window.loomFinish!()).toBe(true)
  expect(confirmed).toHaveBeenCalledOnce()
  expect(batches.mock.calls[0][0]).toEqual(batches.mock.calls.at(-1)![0])
  expect(requests.filter((r) => r.endsWith('/end'))).toHaveLength(1)
  expect(close).toHaveBeenCalledOnce()
  window.removeEventListener('loom:recorded', confirmed)
})
