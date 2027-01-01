import { Button } from 'antd'
import {
  FileSearchOutlined,
  SafetyCertificateOutlined,
  SwapOutlined,
  UserOutlined,
} from '@ant-design/icons'
import { format } from './experiments'
import { behaviorUrl, Outcome, ReportSource, SnapshotView } from './ReportParts'
import { nameOf, type Behavior } from './snapshot'
import './insights.css'

interface CheckupProps {
  id: string
  baseline: string
  onOpen: () => void
  onCompare?: () => void
  comparing?: boolean
}

// 挑出报告里可直接对照的分布，展示两卷中位数，不在页面上另算总分。
const measures: Record<string, [string, string]> = {
  decision_iai_sec: ['两次决定之间的间隔', ' 秒'],
  read_latency_ms: ['收到消息到点开输入框的用时', ' 毫秒'],
  content_dwell_ms: ['浏览一张卡片的用时', ' 毫秒'],
  reaction_ms: ['处理弹窗的用时', ' 毫秒'],
  swipe_duration_ms: ['滑动时长', ' 毫秒'],
  tap_dwell_ms: ['按住按钮的时长', ' 毫秒'],
  tap_radius: ['落点离按钮中心的距离', ' 像素'],
  velocity_peak_ratio: ['滑动达到最快时的时间占比', '%'],
  tremor_psd_ratio: ['滑动中的微颤能量占比', '%'],
  sign_flip_rate: ['滑动换向占比', '%'],
  curvature_entropy: ['滑动转弯的多样性', ''],
  ldlj: ['滑动平滑度', ''],
}

function Habits({ s }: { s: Behavior }) {
  const highest = Object.entries(s.drift)
    .filter(([key, d]) => Object.hasOwn(measures, key) && Number.isFinite(d.score))
    .sort(([, a], [, b]) => b.score - a.score)[0]
  if (!highest) return <p>两卷还缺少能直接对照的同类动作。请在相同场景下多录几次。</p>
  const [key, drift] = highest
  const [label, unit] = measures[key]
  const reading = (n: number) => format(unit === '%' ? 100 * n : n, 2) + unit
  return (
    <>
      <p>
        {label}的分布{drift.score > 65 ? '差异明显' : drift.score > 35 ? '值得复核' : '较接近'}。
      </p>
      <small>中位数</small>
      <div className="ins-actions">
        <span>{s.baseline_source === 'recorded_human' ? '你' : '参考卷'}</span>
        <strong>{reading(drift.baseline)}</strong>
        <span>机器</span>
        <strong>{reading(drift.candidate)}</strong>
      </div>
    </>
  )
}

function Risks({ s }: { s: Behavior }) {
  const checks = [
    ['多台设备排队操作，极少同时触屏', s.layers.l3_matrix.risks.mutex],
    ['操作节拍固定或间隔过短', s.layers.l2_session.risks.cadence],
    ['滑动过于雷同，变化范围太小', s.layers.ensemble_ml.risks.mode_collapse],
  ] as const
  return checks.map(([name, score]) => (
    <div className="ins-line" key={name}>
      <span>{name}</span>
      <strong className={score > 65 ? 'ins-fail' : score > 35 ? 'ins-warn' : 'ins-muted'}>
        {score == null ? '未测' : score > 65 ? '风险高' : score > 35 ? '需复核' : '风险低'}
      </strong>
    </div>
  ))
}

export default function Checkup({ id, baseline, onOpen, onCompare, comparing }: CheckupProps) {
  return (
    <SnapshotView<Behavior> url={behaviorUrl(id, baseline)}>
      {(s) => {
        const hint = s.hints[0]
        const gaps = s.health?.gaps
        return (
          <section className="ins ins-checkup" aria-label="机器体检单">
            <div className="ins-line">
              <div>
                <h2>
                  {nameOf(s)} <Outcome s={s} />
                </h2>
                <small>
                  标准卷 {s.baseline.name} · 机器在 {s.counts.slots} 个槽位完成 {s.counts.strokes}{' '}
                  次触控
                </small>
              </div>
              <div className="ins-actions">
                机器风险分 <code>{format(s.total_score, 2)}</code> / 100
              </div>
            </div>
            <ReportSource s={s} />
            <div className="ins-views">
              <div>
                <h3>
                  <UserOutlined />{' '}
                  {s.baseline_source === 'recorded_human' ? '对比你的习惯' : '对比参考卷'}
                </h3>
                <Habits s={s} />
              </div>
              <div>
                <h3>
                  <SafetyCertificateOutlined /> 考官的客观风控检查
                </h3>
                <Risks s={s} />
              </div>
            </div>
            {hint ? (
              <div className="ins-tip">
                <strong>
                  优先检查 {hint.target_repo} · {hint.parameter}
                </strong>
                <p>
                  {hint.finding.split('\u3000')[0]}。{hint.recommendation}
                </p>
              </div>
            ) : (
              <p>
                {s.total_score == null ? '有效样本不足，暂时无法判断。' : '本次没有触发调参建议。'}
              </p>
            )}
            {!gaps && <p>旧报告没有记录样本覆盖情况，请重新阅卷。</p>}
            {!!gaps?.length && (
              <p>
                还有 {gaps.length} 项样本缺口。{gaps[0]}。缺项不代表通过。
              </p>
            )}
            <div className="ins-actions">
              <Button type="primary" icon={<FileSearchOutlined />} onClick={onOpen}>
                查看完整报告
              </Button>
              {onCompare ? (
                <Button icon={<SwapOutlined />} onClick={onCompare} loading={comparing}>
                  与上一次机器答卷对比
                </Button>
              ) : (
                <small>暂无可对比的上一份机器答卷。</small>
              )}
            </div>
          </section>
        )
      }}
    </SnapshotView>
  )
}
