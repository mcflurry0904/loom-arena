import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import { build } from 'esbuild'
import { resolve } from 'node:path'

const pages: Record<string, string> = {
  '/': 'index.html',
  '/mobile': 'mobile/index.html',
  '/puppet': 'puppet/index.html',
  '/cloth': 'cloth/index.html',
  '/cloth/swipe': 'cloth/swipe.html',
  '/cloth/chat': 'cloth/chat.html',
}
const sdk = 'sdk/arena-bridge.js'

export function pageForPath(path: string) {
  return pages[path.replace(/\/$/, '') || '/']
}

export function manualChunks(id: string) {
  const path = id.replace(/\\/g, '/')
  if (!path.includes('/node_modules/')) return
  if (/\/node_modules\/(react|react-dom|scheduler)\//.test(path)) return 'react'
  // Let Rollup split Ant components by route and share their lower-level dependencies.
  if (/\/node_modules\/(rc-[^/]+|@rc-component|@ant-design)\//.test(path)) return 'primitives'
}

// The Vite manifest records chunk edges but omits which packages ended up in each file.
// Keep just source paths and package names. No machine-specific absolute paths in web_dist.
function modules(ids: string[]) {
  const prefix = resolve().replace(/\\/g, '/') + '/'
  const names = ids.map((id) => {
    const path = id.replace(/\\/g, '/').replace(/^\0/, '').split('?')[0]
    const pkg = path.match(/(?:^|.*\/)node_modules\/((?:@[^/]+\/)?[^/]+)/)
    if (pkg) return 'node_modules/' + pkg[1]
    return path.replace(prefix, '')
  })
  return [...new Set(names)].sort()
}

async function bridge(minify: boolean) {
  const result = await build({
    entryPoints: ['src/cloth/arena-bridge.ts'],
    write: false,
    bundle: true,
    metafile: true,
    target: 'es2022',
    format: 'iife',
    minify,
  })
  return { source: result.outputFiles[0].text, inputs: Object.keys(result.metafile.inputs) }
}

// SDK consumers include plain non-module script tags on external Cloth hosts.
function entrances(): Plugin {
  return {
    name: 'loom-routes',
    async generateBundle(_, bundle) {
      const { source, inputs } = await bridge(true)
      this.emitFile({ type: 'asset', fileName: sdk, source })
      const graph: Record<string, string[]> = { [sdk]: modules(inputs) }
      for (const chunk of Object.values(bundle)) {
        // Vite drops empty HTML forwarding chunks after this hook.
        if (chunk.type === 'chunk' && chunk.moduleIds.length)
          graph[chunk.fileName] = modules(chunk.moduleIds)
      }
      this.emitFile({
        type: 'asset',
        fileName: 'bundle-modules.json',
        source: JSON.stringify(graph, null, 2),
      })
    },
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const url = new URL(req.url || '/', 'http://localhost')
        if (url.pathname === '/' + sdk) {
          res.setHeader('Content-Type', 'text/javascript')
          try {
            res.end((await bridge(false)).source)
          } catch (error) {
            next(error)
          }
          return
        }
        const page = pageForPath(url.pathname)
        if (page) req.url = '/' + page + url.search
        next()
      })
    },
  }
}

const target = 'http://127.0.0.1:' + (process.env.ARENA_PORT || '8790')
export default defineConfig({
  plugins: [react(), entrances()],
  server: {
    host: '127.0.0.1',
    proxy: {
      '/api': {
        target,
        changeOrigin: true,
        configure(proxy) {
          proxy.on('proxyReq', (out, req) => {
            if (req.headers.origin === 'http://' + req.headers.host) out.setHeader('origin', target)
          })
        },
      },
      '/ws': { target, ws: true, changeOrigin: true },
    },
  },
  build: {
    target: 'es2022',
    outDir: '../src/loom_arena/web_dist',
    emptyOutDir: true,
    manifest: 'manifest.json',
    rollupOptions: {
      input: [...Object.values(pages).map((p) => resolve(p)), resolve('src/mobile/channel.ts')],
      preserveEntrySignatures: 'strict',
      output: { manualChunks },
    },
  },
})
