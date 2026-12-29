import { useLayoutEffect, useRef, useState } from 'react'
import { prefix } from '../api/http'

export const textbook = prefix + 'lessons'

/** 直接展示本机教材中对应的一节，公式与单文件报告共用 Python 的原始 MathML。 */
export function Formula({ chapter, id }: { chapter: number; id?: string }) {
  const frame = useRef<HTMLIFrameElement>(null)
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  useLayoutEffect(() => {
    const sheet = frame.current
    const doc = sheet?.contentDocument
    if (!sheet || !doc || !ready) return
    const selected = doc.getElementById('lesson' + chapter)
    if (!selected) {
      setFailed(true)
      return
    }
    setFailed(false)
    doc.querySelectorAll<HTMLElement>('nav, footer, section').forEach((el) => {
      el.style.display = el === selected ? 'block' : 'none'
    })
    const heading = selected.querySelector('h2')
    if (heading) heading.style.cssText = 'border:0;margin:0;padding:0;font-size:18px'
    const main = doc.querySelector('main')!
    main.style.padding = '0'
    const fit = () => {
      sheet.style.height = Math.ceil(main.getBoundingClientRect().height + 2) + 'px'
    }
    fit()
    const observer = new ResizeObserver(fit)
    observer.observe(main)
    return () => observer.disconnect()
  }, [chapter, ready])
  return (
    <>
      {failed && (
        <a href={textbook} target="_blank" rel="noopener">
          打开完整公式课
        </a>
      )}
      <iframe
        hidden={failed}
        id={id}
        title="考官公式课教材"
        className="ins-formula"
        ref={frame}
        src={textbook}
        onLoad={() => setReady(true)}
      />
    </>
  )
}
