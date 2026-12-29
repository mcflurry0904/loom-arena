import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { gzipSync } from 'node:zlib'
import { JSDOM } from 'jsdom'

const root = resolve(import.meta.dirname, '../../src/loom_arena/web_dist')
const read = (file) => readFileSync(resolve(root, file))
const entries = JSON.parse(read('manifest.json'))
const modules = JSON.parse(read('bundle-modules.json'))
const byFile = new Map(Object.values(entries).map((chunk) => [chunk.file, chunk]))
const sdk = 'sdk/arena-bridge.js'
const size = (file) => gzipSync(read(file)).length
const kib = (bytes) => (bytes / 1024).toFixed(1) + ' KiB gzip'
assert(
  read('cloth/layout.json').equals(
    readFileSync(resolve(import.meta.dirname, '../public/cloth/layout.json')),
  ),
)
assert(modules[sdk]?.includes('src/cloth/arena-bridge.ts'), 'SDK 缺少采集入口')

// Vite may inline an HTML entry as multiple scripts without a page key in the manifest.
// Start from actual tags, then include the transitive chunk graph and associated CSS once.
function collect(page, includeLazy) {
  const files = new Set()
  function visit(file) {
    if (files.has(file)) return
    files.add(file)
    if (file.endsWith('.css')) return
    assert(modules[file]?.length, page + ' 缺少模块归属 ' + file)
    if (file === sdk) return
    const chunk = byFile.get(file)
    assert(chunk, page + ' 缺少构建清单项 ' + file)
    for (const css of chunk.css ?? []) files.add(css)
    const imports = [...(chunk.imports ?? []), ...(includeLazy ? (chunk.dynamicImports ?? []) : [])]
    for (const id of imports) {
      assert(entries[id], page + ' 引用了不存在的模块 ' + id)
      visit(entries[id].file)
    }
  }
  const html = JSDOM.fragment(read(page).toString())
  for (const tag of html.querySelectorAll('[src], [href]')) {
    const url = tag.getAttribute('src') ?? tag.getAttribute('href')
    assert(!/^(?:https?:)?\/\//i.test(url.trim()), page + ' 引用了远程资源 ' + url)
    if (
      tag.matches('script,link[rel="modulepreload"],link[rel="stylesheet"],link[rel="preload"]')
    ) {
      assert(url.startsWith('/'), page + ' 资源必须使用本地绝对路径 ' + url)
      visit(url.slice(1))
    }
  }
  assert(html.querySelector('script[type="module"][src]'), page + ' 缺少入口脚本')
  if (/^cloth\/(chat|swipe)\.html$/.test(page)) assert(files.has(sdk), page + ' 缺少 SDK')
  return [...files]
}

const initial = collect('index.html', false)
const desktop = new Set(collect('index.html', true))
for (const [name, pkg] of [
  ['react', 'node_modules/react'],
  ['primitives', 'node_modules/@ant-design/icons'],
]) {
  const file = initial.find((file) => byFile.get(file)?.name === name)
  assert(file && modules[file].includes(pkg), '桌面缺少独立分包 ' + name + ' 或其依赖 ' + pkg)
  console.log(name, file, kib(size(file)))
}
assert(
  [...desktop].some((file) => modules[file]?.includes('node_modules/antd')),
  '未识别桌面 antd',
)
const total = (files) => files.reduce((sum, file) => sum + size(file), 0)
console.log('index.html', kib(total(initial)), '(首屏 JS + CSS)')

const desktopModule =
  /^(?:src\/(?!mobile\/|cloth\/)|node_modules\/(?:react(?:-dom)?$|scheduler$|antd$|@ant-design\/|rc-|@rc-component\/|@tanstack\/react-))/
for (const [page, entry] of [
  ['mobile/index.html', 'src/mobile/landing.ts'],
  ['puppet/index.html', 'src/mobile/puppet.ts'],
  ['cloth/index.html', 'src/cloth/index.ts'],
  ['cloth/chat.html', 'src/cloth/chat-entry.ts'],
  ['cloth/swipe.html', 'src/cloth/swipe-entry.ts'],
]) {
  const files = collect(page, true)
  assert(
    files.some((file) => modules[file]?.includes(entry)),
    page + ' 缺少手机入口 ' + entry,
  )
  for (const file of files) {
    const sources = modules[file] ?? []
    const blocked = sources.find((id) => desktopModule.test(id))
    assert(!blocked, page + ' 包含桌面依赖 ' + blocked + ' → ' + file)
    // Only Vite runtime helpers (e.g. modulepreload) may be shared with the console.
    const runtime = sources.length && sources.every((id) => id.startsWith('vite/'))
    assert(!desktop.has(file) || runtime, page + ' 引入了桌面公共块 ' + file)
  }
  const bytes = total(files)
  assert(bytes < 40 * 1024, page + ' 手机入口超出 40 KiB gzip 预算')
  console.log(page, kib(bytes), '(含动态依赖、样式及所用 SDK)')
}
