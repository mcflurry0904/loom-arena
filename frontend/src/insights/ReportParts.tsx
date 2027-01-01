import { type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Tag } from 'antd'
import { prefix, problem, request } from '../api/http'
import { HelpTerm } from '../Guide'
import { ReportLoading } from './ReportFrame'
import { unknownSource, type Snapshot } from './snapshot'

export const behaviorUrl = (candidate: string, baseline = '') =>
  prefix + 'report.json?' + new URLSearchParams({ candidate, baseline })

export function SnapshotView<T extends Snapshot>({
  url,
  children,
}: {
  url: string
  children: (snapshot: T) => ReactNode
}) {
  const q = useQuery({
    queryKey: ['snapshot', url],
    queryFn: ({ signal }) => request<T>(url, { signal }),
    refetchOnWindowFocus: false,
  })
  if (q.isPending) return <ReportLoading />
  if (q.isError)
    return (
      <Alert
        type="error"
        showIcon
        message={problem(q.error)}
        action={<Button onClick={() => void q.refetch()}>重试</Button>}
      />
    )
  return children(q.data)
}

const outcomes = {
  PASS: ['green', '通过'],
  WARN: ['gold', '值得复核'],
  FAIL: ['red', '未通过'],
  HIGH_RISK: ['red', '偏差明显'],
  insufficient_data: ['default', '暂不评分'],
}

export function Outcome({ s }: { s: Snapshot }) {
  const verdict = 'actions' in s ? s.overall_status : s.verdict
  const [color, label] = Object.hasOwn(outcomes, verdict)
    ? outcomes[verdict]
    : ['default', '未知判定，请复核原始报告']
  return (
    <Tag color={color}>
      {label} {verdict}
    </Tag>
  )
}

export function ReportSource({ s }: { s: Snapshot }) {
  return (
    <div className="ins-source">
      <Tag bordered={false}>数据来源</Tag>
      {s.banner || unknownSource} <HelpTerm term="source" />
    </div>
  )
}
