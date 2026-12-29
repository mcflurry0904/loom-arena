// @vitest-environment node
import { expect, it } from 'vitest'
import { manualChunks, pageForPath } from '../../vite.config'

it('routes the root and optional trailing slashes in Vite dev without intercepting API paths', () => {
  expect(pageForPath('/')).toBe('index.html')
  expect(pageForPath('/mobile/')).toBe('mobile/index.html')
  expect(pageForPath('/cloth/swipe')).toBe('cloth/swipe.html')
  expect(pageForPath('/api/v1/console/library')).toBeUndefined()
})

it('assigns desktop packages by their actual package directory on Windows and POSIX', () => {
  expect(manualChunks('C:\\app\\node_modules\\react\\jsx-runtime.js')).toBe('react')
  expect(manualChunks('C:\\app\\node_modules\\@ant-design\\icons\\es\\index.js')).toBe('primitives')
  expect(manualChunks('/app/node_modules/react-dom/index.js')).toBe('react')
  expect(manualChunks('/app/node_modules/rc-motion/es/index.js')).toBe('primitives')
  expect(manualChunks('/app/node_modules/other/react/index.js')).toBeUndefined()
  expect(manualChunks('C:\\app\\src\\mobile\\native.ts')).toBeUndefined()
})
