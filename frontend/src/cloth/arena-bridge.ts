// Standalone classic script. External Cloth scenes can also load it from another host.
import { capture, now } from './capture'
import { createClient, interferenceChannel, syncClock, uploadQueue } from './client'

const script = document.currentScript as HTMLScriptElement | null
const origin = script?.src ? new URL(script.src).origin : location.origin

function install() {
  const params = new URLSearchParams(location.search)
  const cfg = { ...Object.fromEntries(params), ...window.LOOM_ARENA_CONFIG }
  const base = (cfg.api_base || origin).replace(/\/$/, '')
  const role = cfg.role || cfg.session_type || 'human_baseline'
  const scene = cfg.scene || document.body.dataset.scene || 'mixed'
  const builtIn = document.body.dataset.scene && location.pathname.startsWith('/cloth/')
  const request = createClient(base)
  let sid = ''
  let count = 0
  let live = false
  let stopped = false
  let ending = false

  const bar = document.createElement('div')
  const status = document.createElement('span')
  const end = document.createElement('button')
  bar.dataset.recorder = ''
  bar.style.cssText =
    'position:fixed;bottom:0;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:8px;border-radius:14px 14px 0 0;background:#fff;border:1px solid #e5e7eb;padding:2px 9px;z-index:10;white-space:nowrap;font:11px/1.4 monospace;font-variant-numeric:tabular-nums;color:#475569'
  end.style.cssText =
    'font:12px system-ui;padding:3px 8px;background:#f7f8fa;color:#111827;border:0;border-radius:8px'
  // The last row of keys ends at 97.2% of the viewport. Keep the recorder
  // entirely in the remaining strip on portrait screens.
  if (builtIn && scene === 'chat_dm') {
    bar.style.paddingBlock = '0'
    bar.style.fontSize = 'clamp(9px, 1.4dvh, 11px)'
    end.style.paddingBlock = '0'
    end.style.lineHeight = 'clamp(14px, 2.5dvh, 21px)'
  }
  status.textContent = '同步中…'
  end.textContent = '结束并保存'
  end.type = 'button'
  end.disabled = true
  bar.append(status, end)
  document.body.append(bar)

  function update(online: boolean) {
    live = online
    status.style.color = live ? '#087657' : '#9c5410'
    const label = role === 'human_baseline' ? '真人' : '候选'
    status.textContent = `${live ? '●' : '○'} ${label} · ${sid.slice(-8)} · ${count} 笔`
    status.title = sid
  }
  const queue = uploadQueue(
    request,
    (n, detail) => {
      count += n
      if (builtIn) window.dispatchEvent(new CustomEvent('loom:recorded', { detail }))
      update(live)
    },
    () => {
      status.textContent = '暂未保存，重试中…'
    },
  )

  // Listen before the first scene event. Samples collected during clock sync are
  // stamped with the same offset as later ones when their batch is written.
  const stopCapture = capture((row) => {
    if (!ending && !stopped) queue.add(row)
  }, Boolean(cfg.native_only))
  const flush = () => {
    queue.flush()
  }
  document.addEventListener('visibilitychange', flush)
  window.addEventListener('pagehide', flush)

  function cleanup() {
    stopCapture()
    document.removeEventListener('visibilitychange', flush)
    window.removeEventListener('pagehide', flush)
    end.textContent = '返回'
    end.disabled = false
    end.onclick = () => {
      location.href = '/cloth/?' + params
    }
  }

  async function start() {
    const clock = await syncClock(request)
    const { interference } = await request('ingest/scene')
    const configure = () => {
      window.__LOOM_CLOTH_SETTINGS__ = interference
      window.dispatchEvent(new CustomEvent('cloth:settings', { detail: interference }))
    }
    configure()
    window.addEventListener('load', configure, { once: true })
    const run = cfg.run_id
      ? { run_id: cfg.run_id }
      : await request('runs', {
          name: cfg.account_id || scene,
          role,
          baseline_source: role === 'human_baseline' ? 'recorded_human' : 'gateway_probe',
        })
    const session = await request('sessions', {
      run_id: run.run_id,
      account_id: cfg.account_id || 'phone',
      slot_id: cfg.slot_id || 'phone_01',
      scene,
      device_kind: cfg.device_kind || 'real_phone',
      screen_w: innerWidth,
      screen_h: innerHeight,
      started_at_ms: now() + clock.offset_ms,
      metadata: { role, ...clock, dpr: devicePixelRatio },
    })
    sid = session.session_id
    bar.dataset.sessionId = sid
    bar.dataset.runId = run.run_id
    params.set('run_id', run.run_id)
    if (builtIn) {
      history.replaceState(null, '', location.pathname + '?' + params + location.hash)
      window.dispatchEvent(new CustomEvent('loom:recording', { detail: run }))
    }
    end.disabled = false
    const disconnect = interferenceChannel(base, sid, update)
    update(false)
    queue.register(sid, clock.offset_ms)
    const timer = window.setInterval(flush, 500)

    return async function finish() {
      if (stopped) return true
      if (ending) return false
      ending = true
      end.disabled = true
      try {
        await queue.flush()
        if (queue.pending()) throw Error('尚有未保存的操作')
        await request(`sessions/${sid}/end`)
        stopped = true
        window.clearInterval(timer)
        disconnect()
        cleanup()
        status.textContent = `已保存 ${count} 次操作`
        return true
      } catch {
        status.textContent = '保存失败，请重试'
        ending = false
        end.disabled = false
        return false
      }
    }
  }

  const ready = start().catch((err: unknown) => {
    cleanup()
    const reason = err instanceof Error ? err.message : '连接失败'
    const needRun = ['runs (403)', 'sessions (404)'].includes(reason)
    status.textContent = needRun ? '未录制，请在电脑建卷后扫码' : '未录制 · ' + reason
  })
  const finish = async () => {
    const stop = await ready
    return stop ? stop() : true
  }
  end.onclick = finish
  if (builtIn) {
    window.loomFinish = finish
    for (const link of document.querySelectorAll<HTMLAnchorElement>('header a[href^="/cloth/"]')) {
      link.onclick = async (event) => {
        event.preventDefault()
        if (await finish()) {
          params.delete('scene')
          location.replace(link.pathname + '?' + params)
        }
      }
    }
  }
}

if (document.body) install()
else document.addEventListener('DOMContentLoaded', install, { once: true })
