import { Alert, Button, Descriptions } from 'antd'
import { resultPath } from '../api/client'
import { useActivity } from '../api/hooks'
import { date, Loading, total } from '../common'
import { SnapshotView } from '../insights/ReportParts'
import type { Audit } from '../insights/snapshot'
import { go } from '../navigation'
import { kinds, pair, type Row } from './records'

function Samples({ row }: { row: Row }) {
  const query = useActivity(row.id, row.run?.online)
  if (!query.data) return <Loading error={query.error} retry={query.refetch} />
  const { sessions, valid_swipes, slots } = query.data
  return (
    <>
      <Descriptions
        size="small"
        column={1}
        items={[
          { key: 'sessions', label: '录制会话', children: sessions },
          { key: 'slots', label: '设备数', children: Object.keys(slots).length },
          { key: 'total', label: '已保存动作', children: total(slots) },
          { key: 'swipes', label: '有效滑动', children: valid_swipes + ' / 20' },
        ]}
      />
      <p>
        {valid_swipes >= 20
          ? '参考滑动数量已达标。'
          : '距离模型所需的最少样本还差 ' + (20 - valid_swipes) + ' 条有效滑动。'}
      </p>
      {row.kind === 'human' ? (
        <Button onClick={() => go('record', { id: row.id })}>
          {row.run?.online ? '查看进度' : '继续录制'}
        </Button>
      ) : (
        <Button onClick={() => go('simulation', { baseline: row.id })}>用于离线模拟</Button>
      )}
    </>
  )
}

function AuditCounts({ matrix, holdout_source, run_id }: Audit) {
  return (
    <>
      <Descriptions
        size="small"
        column={1}
        items={[
          { key: 'tp', label: '捕获异常', children: matrix.tp },
          { key: 'fn', label: '漏报', children: matrix.fn },
          { key: 'tn', label: '正常通过', children: matrix.tn },
          { key: 'fp', label: '误报', children: matrix.fp },
          { key: 'unknown', label: '待复核', children: matrix.inconclusive },
          {
            key: 'holdout',
            label: '留出来源',
            children:
              holdout_source === 'recorded_human'
                ? '真人录制'
                : holdout_source === 'synthetic_reference'
                  ? '合成示例'
                  : '未记录',
          },
        ]}
      />
      <Button onClick={() => go('result', { rid: run_id })}>查看自检报告</Button>
    </>
  )
}

// 真人卷只比较样本覆盖。自检仅读取两份快照，两个入口都不发起阅卷。
export function Summaries({
  row,
  previous,
  rows,
}: {
  row: Row
  previous: string | null
  rows: Row[]
}) {
  const prior = rows.find((item) => item.id === previous)
  const audit = row.kind === 'audit'
  if ((previous || audit) && (!prior || pair(prior, row) !== (audit ? 'audit' : 'samples')))
    return <Alert type="info" message="请选择两份不同的同类记录。" />
  return (
    <div className="compare">
      <h2>
        {kinds[row.kind]}
        {prior ? ' · 前后对比' : ''}
      </h2>
      <p>
        {audit
          ? '自检仅衡量考官对内置样例的识别情况。'
          : row.kind === 'human'
            ? '你的操作习惯是机器的参考答案。这里只查看采集情况，不给人打分。'
            : '合成样本仅供离线联调，不能设为默认标准卷。'}
      </p>
      <div className="tools" style={{ alignItems: 'stretch' }}>
        {(prior ? [prior, row] : [row]).map((item, i) => (
          <div key={item.id} className="pairing">
            <small>
              {prior ? (i ? '后次 · ' : '前次 · ') : ''}
              <time>{date(item.date)}</time>
            </small>
            <h3>{item.title}</h3>
            <small>{item.id}</small>
            {audit ? (
              <SnapshotView<Audit> url={resultPath(item.id, 'json')}>
                {(snapshot) => <AuditCounts {...snapshot} />}
              </SnapshotView>
            ) : (
              <Samples row={item} />
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
