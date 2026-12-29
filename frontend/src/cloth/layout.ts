import type { Box } from './events'

export interface Profile {
  name: string
  age: number
  km: string
  tags: string[]
  bio: string
  photos: number
  complexity: number
}

export interface Layout {
  chat_dm: Record<string, Box>
  swipe_deck: Record<string, Box>
  overlay: Record<string, Box>
  cards: Profile[]
  replies: string[]
  quick: string[]
}

export const byId = <T extends HTMLElement = HTMLElement>(id: string) => {
  const el = document.getElementById(id)
  if (!el) throw Error('页面缺少控件 ' + id)
  return el as T
}

export function place(el: HTMLElement, id: string, box: Box) {
  const [x, y, r, b] = box
  el.dataset.targetId = id
  Object.assign(el.style, {
    left: x * 100 + '%',
    top: y * 100 + '%',
    width: (r - x) * 100 + '%',
    height: (b - y) * 100 + '%',
  })
}

export function coords(el: HTMLElement): Box {
  const b = el.getBoundingClientRect()
  return [b.left, b.top, b.right, b.bottom]
}

export async function loadLayout(): Promise<Layout> {
  const response = await fetch('/cloth/layout.json')
  if (!response.ok) throw Error('未能读取场景布局')
  return response.json()
}
