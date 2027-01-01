import { useState } from 'react'
import { App, Button, Segmented } from 'antd'
import { CopyOutlined, DownloadOutlined, ExportOutlined } from '@ant-design/icons'
import { copyText, problem } from '../api/http'
import { resultPath } from '../api/client'
import { nameOf, summary, type ReportProps, type Snapshot } from './snapshot'
import { AuditReview, BehaviorReview, PhysicalReview } from './Diagnostics'
import ReportFrame from './ReportFrame'
import { behaviorUrl, Outcome, ReportSource, SnapshotView } from './ReportParts'
import './insights.css'

export default function Report(props: ReportProps) {
  const { kind, id, baseline, jsonUrl } = props
  const json = jsonUrl || (kind === 'behavior' ? behaviorUrl(id, baseline) : resultPath(id, 'json'))
  return (
    <SnapshotView url={json}>
      {(s) => <Detail key={json} {...props} s={s} json={json} />}
    </SnapshotView>
  )
}

function Detail(props: ReportProps & { s: Snapshot; json: string }) {
  const { id, htmlUrl, onCompare, onRecord, s, json } = props
  const [raw, setRaw] = useState(false)
  const { message } = App.useApp()
  const live = s.provenance === 'production_live' && !!s.banner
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
          {nameOf(s)} <Outcome s={s} />
        </h2>
        <Button onClick={onCompare}>
          {props.compareLabel ??
            ('matrix' in s
              ? '综合联考总单'
              : 'actions' in s && s.mode === 'human_mirror'
                ? '机手对照'
                : '前后对比')}
        </Button>
      </div>
      {!raw && <ReportSource s={s} />}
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
            复制 machine.yaml {live ? '候选补丁' : '演示值'}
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
        <ReportFrame url={htmlUrl} title="原始报告" />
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
