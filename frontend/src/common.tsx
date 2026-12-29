import { Alert, Button, Spin } from 'antd'
import { problem } from './api/http'
import type { Run, PhysicalMode, Entry } from './api/types'
import { useActivity } from './api/hooks'
import { go } from './navigation'
export const labels: Record<PhysicalMode, string> = {
  offline_replay: '离线快速体验',
  puppet_phone: '手机扫码活体',
  human_mirror: '人手同卷挑战',
  virtual_stage: '3D 虚拟舞台',
}
export const source: Record<Entry['provenance'], string> = {
  production_live: '实战级验收',
  virtual_stage: '虚拟闭环参考',
  probe_or_synthetic_ref: '内部联调参考',
}
export const human = (r: Run) => r.baseline_source === 'recorded_human'
export const ref = (r: Run) => r.role !== 'loom_candidate' && r.stroke_count > 0
export const date = (n = Date.now()) => new Date(n).toLocaleString('sv-SE').slice(0, 16)
export const title = (r: Run) =>
  new Map([
    ['naive_round_robin', '顺序轮换'],
    ['burst_randomized', '分段轮换'],
    ['weaver_live', 'Weaver 旁路录制'],
  ]).get(r.name) ??
  (/^reference_\d+$/.test(r.name) && r.baseline_source === 'synthetic_reference'
    ? '合成示例 ' + r.name.slice(10)
    : r.name)
export const option = (r: Run) => ({
  label: title(r) + ' · ' + date(r.created_at_ms) + ' · ' + r.stroke_count + ' 次',
  value: r.run_id,
})
export function Loading({ error, retry }: { error?: unknown; retry?: () => void }) {
  return (
    <div className="load">
      {error ? (
        <Alert
          type="error"
          showIcon
          message={problem(error)}
          action={retry && <Button onClick={retry}>重试</Button>}
        />
      ) : (
        <Spin aria-label="正在加载" />
      )}
    </div>
  )
}
export function Health({ run }: { run?: Run }) {
  const id = run && human(run) ? run.run_id : undefined
  const q = useActivity(id)
  if (!run)
    return (
      <Button type="link" onClick={() => go('record')}>
        先录一份真人标准卷
      </Button>
    )
  if (!id) return <p className="warn">合成参考卷仅供内部联调。</p>
  const n = q.data?.valid_swipes
  if (n == null) return <small>{q.error ? '无法核对样本' : '核对样本中…'}</small>
  return (
    <div className="health">
      {n >= 20 ? (
        <span className="good">有效滑动 {n}/20，ML 数量达标</span>
      ) : (
        <>
          <span className="warn">
            有效滑动 {n}/20，ML 还差 {20 - n} 条
          </span>
          <Button size="small" type="link" onClick={() => go('record', { id })}>
            补录
          </Button>
        </>
      )}
    </div>
  )
}
export const total = (counts: Record<string, number> = {}) =>
  Object.values(counts).reduce((a, b) => a + b, 0)
