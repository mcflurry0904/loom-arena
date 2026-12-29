import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { App, Alert, Button, Segmented, Spin, Tag } from 'antd'
import { CopyOutlined, DownloadOutlined, ExportOutlined } from '@ant-design/icons'
import { copyText, prefix, problem, request } from '../api/http'
import { nameOf, summary, type ReportProps, type Snapshot } from './snapshot'
import { AuditReview, BehaviorReview, PhysicalReview } from './Diagnostics'
import './insights.css'

const outcomes = {
  PASS: ['green', '通过'],
  WARN: ['gold', '值得复核'],
  FAIL: ['red', '未通过'],
  HIGH_RISK: ['red', '偏差明显'],
  insufficient_data: ['default', '暂不评分'],
}

export default function Report(props: ReportProps) {
  const { kind, id, baseline, htmlUrl, onCompare, onRecord } = props
  const [raw, setRaw] = useState(false)
  const { message } = App.useApp()
  const json =
    props.jsonUrl ||
    prefix +
      (kind === 'behavior'
        ? 'report.json?' + new URLSearchParams({ candidate: id, baseline: baseline || '' })
        : 'exam-results/' + encodeURIComponent(id) + '.json')
  const q = useQuery({
    queryKey: ['snapshot', json],
    queryFn: ({ signal }) => request<Snapshot>(json, { signal }),
    refetchOnWindowFocus: false,
  })
  if (q.isPending) return <Spin aria-label="正在读取报告" />
  if (q.isError)
    return (
      <Alert
        type="error"
        message={problem(q.error)}
        action={<Button onClick={() => void q.refetch()}>重试</Button>}
      />
    )
  const s = q.data
  const verdict = 'actions' in s ? s.overall_status : s.verdict
  const [color, label] = outcomes[verdict]
  const download = htmlUrl + (htmlUrl.includes('?') ? '&' : '?') + 'download=true'
  const copy = async (value: string) => {
    try {
      await copyText(value)
      void message.success('已复制到剪贴板')
    } catch (err) {
      void message.error(problem(err))
    }
  }
  return (
    <div className="ins ins-report">
      <div className="ins-line">
        <h2>
          {nameOf(s)}{' '}
          <Tag color={color}>
            {label} {verdict}
          </Tag>
        </h2>
        <Button onClick={onCompare}>
          {'matrix' in s
            ? '综合联考总单'
            : 'actions' in s && s.mode === 'human_mirror'
              ? '机手对照'
              : '前后对比'}
        </Button>
      </div>
      <Alert
        type={s.provenance === 'production_live' ? 'info' : 'warning'}
        showIcon
        message={s.banner}
      />
      <div className="ins-actions ins-tools">
        <Segmented
          value={raw ? '原始报告' : '互动诊断'}
          options={['互动诊断', '原始报告']}
          onChange={(v) => setRaw(v === '原始报告')}
        />
        <Button icon={<CopyOutlined />} onClick={() => void copy(summary(s))}>
          复制诊断摘要
        </Button>
        {'actions' in s && s.patch_yaml && (
          <Button onClick={() => void copy(s.patch_yaml)}>
            复制 machine.yaml {s.provenance === 'production_live' ? '候选补丁' : '演示值'}
          </Button>
        )}
        <Button icon={<DownloadOutlined />} href={download} download>
          下载离线报告
        </Button>
        <Button href={json} download>
          下载 JSON
        </Button>
        <Button icon={<ExportOutlined />} href={htmlUrl} target="_blank" rel="noopener">
          单独打开
        </Button>
      </div>
      {raw ? (
        <iframe src={htmlUrl} title="原始报告" id="paper" className="ins-paper" />
      ) : 'actions' in s ? (
        <PhysicalReview key={id} s={s} />
      ) : 'matrix' in s ? (
        <AuditReview key={id} s={s} />
      ) : (
        <BehaviorReview key={json} s={s} onRecord={onRecord} />
      )}
    </div>
  )
}
