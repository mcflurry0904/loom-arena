import { readFileSync, statSync } from 'node:fs'
import { resolve } from 'node:path'
import { gzipSync } from 'node:zlib'
import assert from 'node:assert/strict'
const root = resolve('../src/loom_arena/web_dist')
const read = (file) => readFileSync(resolve(root, file))
const entries = JSON.parse(read('manifest.json'))
const sdk = 'sdk/arena-bridge.js'
statSync(resolve(root, 'cloth/layout.json'))
for (const page of [
  'index.html',
  'mobile/index.html',
  'puppet/index.html',
  'cloth/index.html',
  'cloth/chat.html',
  'cloth/swipe.html',
]) {
  const files = new Set()
  function collect(id) {
    const { file, css = [], imports = [], dynamicImports = [] } = entries[id]
    if (files.has(file)) return
    files.add(file)
    css.forEach((f) => files.add(f))
    imports.forEach(collect)
    if (page !== 'index.html') dynamicImports.forEach(collect)
  }
  const html = read(page).toString()
  for (const [, path] of html.matchAll(/<script[^>]*type="module"[^>]*src="\/([^"]+)"/g)) {
    const key = Object.keys(entries).find((id) => entries[id].file === path)
    assert(key, '缺少模块 ' + path)
    collect(key)
  }
  assert(files.size > 0, page + ' 缺少入口脚本')
  assert(!/\b(?:src|href)=["'](?:https?:)?\/\//i.test(html), page + ' 引用了远程资源')
  if (html.includes('/' + sdk)) files.add(sdk)
  const bytes = [...files].reduce((n, file) => n + gzipSync(read(file)).length, 0)
  if (page !== 'index.html') {
    assert(
      ![...files].some((f) => /assets\/(design|react|grid|primitives)-/.test(f)),
      page + ' 包含桌面依赖',
    )
    assert(bytes < 40 * 1024, page + ' 手机入口超出 40 KiB gzip 预算')
  }
  console.log(page, (bytes / 1024).toFixed(1), 'KiB gzip (JS + CSS)')
}
