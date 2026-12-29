import { Button, Empty } from 'antd'
import {
  ArrowRightOutlined,
  FileTextOutlined,
  RobotOutlined,
  SafetyCertificateOutlined,
  AimOutlined,
  UserOutlined,
  ExperimentOutlined,
} from '@ant-design/icons'
import { useArchive, useLibrary } from '../api/hooks'
import { action, kinds, merge, show, type Row } from './records'
import { date, Loading } from '../common'
const icons = {
  physical: <AimOutlined />,
  behavior: <RobotOutlined />,
  human: <UserOutlined />,
  human_mirror: <UserOutlined />,
  reference: <ExperimentOutlined />,
  audit: <SafetyCertificateOutlined />,
}
export function Title({ r, isDefault }: { r: Row; isDefault?: boolean }) {
  return (
    <div className="doc-title">
      <span className={'doc-icon ' + r.kind}>{icons[r.kind] || <FileTextOutlined />}</span>
      <div>
        <strong>
          {r.title}
          {isDefault && <small className="good"> 默认</small>}
        </strong>
        <small>{r.detail}</small>
      </div>
    </div>
  )
}
export function Grade({ r }: { r: Row }) {
  const v = r.verdict
  return v ? (
    <span className={'grade ' + v}>
      {r.score != null ? r.score.toFixed(1) + ' ' : ''}
      {{ PASS: '通过', WARN: '复核', HIGH_RISK: '高风险', FAIL: '未通过' }[v] ?? '样本不足'}
    </span>
  ) : (
    <small>{r.kind === 'behavior' ? '待分析' : '—'}</small>
  )
}
export function Recent() {
  const lib = useLibrary(),
    archive = useArchive()
  if (!lib.data || !archive.data) return <Loading error={lib.error || archive.error} />
  const rows = merge(lib.data, archive.data).slice(0, 4)
  return (
    <section className="recent">
      <div className="row">
        <h2>最近考卷</h2>
        <Button type="link" href="#library">
          全部档案 <ArrowRightOutlined />
        </Button>
      </div>
      <div className="recent-list">
        {rows.length ? (
          rows.map((r) => (
            <button key={r.id} className="recent-row" onClick={() => show(r, 'home')}>
              <Title r={r} isDefault={lib.data.default === r.id} />
              <span>{kinds[r.kind]}</span>
              <time>{date(r.date)}</time>
              <Grade r={r} />
              <span className="link">{action(r)}</span>
            </button>
          ))
        ) : (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description="完成第一场考试后，报告会留在这里。"
          />
        )}
      </div>
    </section>
  )
}
