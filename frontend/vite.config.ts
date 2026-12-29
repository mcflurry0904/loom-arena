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
async function bridge(minify: boolean) {
  const result = await build({
    entryPoints: ['src/cloth/arena-bridge.ts'],
    write: false,
    bundle: true,
    target: 'es2022',
    format: 'iife',
    minify,
  })
  return result.outputFiles[0].text
}

// SDK consumers include plain non-module script tags on external Cloth hosts.
function entrances(): Plugin {
  return {
    name: 'loom-routes',
    async generateBundle() {
      this.emitFile({ type: 'asset', fileName: sdk, source: await bridge(true) })
    },
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const url = new URL(req.url || '/', 'http://localhost')
        if (url.pathname === '/' + sdk) {
          res.setHeader('Content-Type', 'text/javascript')
          try {
            res.end(await bridge(false))
          } catch (error) {
            next(error)
          }
          return
        }
        const page = pages[url.pathname.replace(/\/$/, '')]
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
      output: {
        manualChunks(id) {
          if (!id.includes('/node_modules/')) return
          if (/\/(react|react-dom|scheduler)\//.test(id)) return 'react'
          // Let Rollup split Ant components by route. Their shared dependencies
          // form a lower layer which never imports antd itself.
          if (/\/(rc-[^/]+|@rc-component|@ant-design)\//.test(id)) return 'primitives'
        },
      },
    },
  },
})
