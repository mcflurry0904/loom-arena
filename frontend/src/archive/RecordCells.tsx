import {
  FileTextOutlined,
  RobotOutlined,
  SafetyCertificateOutlined,
  AimOutlined,
  UserOutlined,
  ExperimentOutlined,
} from '@ant-design/icons'
import type { Row } from './records'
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
    <small>
      {r.kind === 'behavior'
        ? '待分析'
        : r.kind === 'human'
          ? r.run?.stroke_count
            ? '标准答案'
            : '待录制'
          : '仅作参考'}
    </small>
  )
}
