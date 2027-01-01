import { useState } from 'react'
import { Alert, Button, Skeleton } from 'antd'
import './insights.css'

interface FrameProps {
  url: string
  title: string
  onText?: (text: string) => void
}

// 只改当前内嵌视图。保留原始文件和各卷的来源、覆盖范围与缺项。
function compactSources(doc: Document) {
  const style = doc.createElement('style')
  style.textContent = `
    main > aside, main .origin, main .notice {
      background:#f7f8fa; color:#475569; border:0; padding:6px 10px; margin:8px 0; font-size:13px
    }
    main .origin strong { font-weight:500 }
    main .origin small { margin:0 }
    main > .sources { padding:8px 12px; font-size:13px }
  `
  doc.head.append(style)
  const origins = [...doc.querySelectorAll('main > .origin')]
  if (origins.length !== 2) return
  const [before, after] = origins.map((el) =>
    el.querySelector('strong')?.textContent?.replace(/^(前次|本次) · 评测溯源\s*/, ''),
  )
  if (!before || !after) return
  const panel = doc.createElement('details')
  panel.className = 'sources'
  const title = doc.createElement('summary')
  const gaps = doc.querySelectorAll('main > .coverage li').length
  const source = before === after ? '两次均为' + before : '前次 ' + before + '　/　本次 ' + after
  title.textContent = source + (gaps ? ' · 查看 ' + gaps + ' 项样本缺口' : ' · 查看样本')
  panel.append(title)
  origins[0].before(panel)
  for (const origin of origins) {
    const coverage = origin.nextElementSibling
    panel.append(origin)
    if (coverage?.matches('.coverage')) panel.append(coverage)
  }
}

export function ReportLoading() {
  return (
    <div role="status" aria-label="正在读取报告">
      <Skeleton active paragraph={{ rows: 5 }} />
    </div>
  )
}

export default function ReportFrame(props: FrameProps) {
  return <Frame key={props.url} {...props} />
}

function Frame({ url, title, onText }: FrameProps) {
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const failed = '报告加载失败，请检查考场服务。'
  if (error)
    return (
      <Alert
        type="error"
        showIcon
        message={error}
        action={<Button onClick={() => setError('')}>重试</Button>}
      />
    )
  return (
    <div className="ins-frame">
      {!ready && <ReportLoading />}
      <iframe
        title={title}
        id={onText ? undefined : 'paper'}
        className={onText ? 'full-frame' : 'ins-paper'}
        src={url}
        style={{ visibility: ready ? 'visible' : 'hidden' }}
        onError={() => setError(failed)}
        onLoad={(event) => {
          const doc = event.currentTarget.contentDocument
          if (!doc || doc.URL === 'about:blank') {
            setError(failed)
            return
          }
          if (!doc.querySelector('main')) {
            let msg = '未找到可比记录，请核对考卷和起终点。'
            try {
              const detail = JSON.parse(doc.body.innerText).detail
              if (typeof detail === 'string') msg = detail
            } catch {
              // 网络错误页可能没有 JSON。
            }
            setError(msg)
            return
          }
          onText?.((doc.body.innerText || doc.body.textContent || '').slice(0, 2800))
          compactSources(doc)
          setReady(true)
        }}
      />
    </div>
  )
}
