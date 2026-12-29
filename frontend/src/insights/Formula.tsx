import { useLayoutEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { prefix } from '../api/http'

export const textbook = prefix + 'lessons'

function Fallback({ chapter }: { chapter: number }) {
  return (
    <a href={textbook + '#lesson' + chapter} target="_blank" rel="noopener">
      此节暂时无法显示，打开完整公式课
    </a>
  )
}

/** 报告只摘录指定章节。所有指标共用本机生成的静态教材，样式与报告隔离。 */
export function Formula({ chapter }: { chapter: number }) {
  const host = useRef<HTMLDivElement>(null)
  const { data, isPending } = useQuery({
    queryKey: ['textbook'],
    queryFn: async () => {
      const response = await fetch(textbook, { mode: 'same-origin', redirect: 'error' })
      if (!response.ok) throw Error('读取教材失败')
      return new DOMParser().parseFromString(await response.text(), 'text/html')
    },
    staleTime: Infinity,
    retry: false,
  })
  const section = data?.querySelector('main > section#lesson' + chapter)
  const style = data?.querySelector('head > style')
  useLayoutEffect(() => {
    if (!host.current || !section || !style) return
    const root = host.current.shadowRoot ?? host.current.attachShadow({ mode: 'open' })
    root.replaceChildren(style.cloneNode(true), section.cloneNode(true))
    const heading = root.querySelector('h2')
    if (heading) heading.style.cssText = 'border:0;margin:0;padding:0;font-size:18px'
  }, [section, style])
  if (isPending) return <p aria-live="polite">正在读取公式…</p>
  if (!section || !style) return <Fallback chapter={chapter} />
  return <div className="ins-formula" ref={host} />
}

/** 公式实验室只挂载一次完整教材，首次定位完成再显示，切课不重新请求。 */
export function Textbook({ chapter }: { chapter: number }) {
  const frame = useRef<HTMLIFrameElement>(null)
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  useLayoutEffect(() => {
    const sheet = frame.current
    const doc = sheet?.contentDocument
    if (!sheet || !doc || !ready) return
    const selected = doc.getElementById('lesson' + chapter)
    const main = doc.querySelector('main')
    if (!selected || !main) {
      setFailed(true)
      return
    }
    setFailed(false)
    doc.querySelectorAll<HTMLElement>('nav, footer, section').forEach((el) => {
      el.style.display = el === selected ? 'block' : 'none'
    })
    const heading = selected.querySelector('h2')
    if (heading) heading.style.cssText = 'border:0;margin:0;padding:0;font-size:18px'
    main.style.padding = '0'
    const fit = () => {
      sheet.style.height = Math.ceil(main.getBoundingClientRect().height + 2) + 'px'
    }
    fit()
    sheet.style.visibility = 'visible'
    const observer = new ResizeObserver(fit)
    observer.observe(main)
    return () => observer.disconnect()
  }, [chapter, ready])
  return (
    <>
      {failed && <Fallback chapter={chapter} />}
      <iframe
        hidden={failed}
        id="lessons-paper"
        title="考官公式课教材"
        className="ins-formula"
        ref={frame}
        src={textbook}
        onLoad={() => setReady(true)}
      />
    </>
  )
}
