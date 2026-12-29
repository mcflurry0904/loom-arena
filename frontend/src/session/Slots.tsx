import { useState } from 'react'
import { Button } from 'antd'

export function Slots({ slots }: { slots: Record<string, number> }) {
  const [focus, select] = useState('')
  const max = Math.max(1, ...Object.values(slots))
  if (!Object.keys(slots).length) return null
  return (
    <div className="slot-grid">
      {Object.entries(slots).map(([slot, n]) => (
        <button
          key={slot}
          aria-pressed={focus === slot}
          title={slot + ' · ' + n + ' 次动作'}
          onClick={() => select(slot === focus ? '' : slot)}
        >
          <code>{slot}</code>
          <strong key={n}>{n}</strong>
          <i style={{ width: (n / max) * 100 + '%' }} />
        </button>
      ))}
      {focus && slots[focus] != null && (
        <div className="row">
          <small>
            {focus} 占已采集动作的{' '}
            {(
              (100 * slots[focus]) /
              Math.max(
                1,
                Object.values(slots).reduce((a, b) => a + b, 0),
              )
            ).toFixed(1)}
            %
          </small>
          <Button type="link" size="small" onClick={() => select('')}>
            取消聚焦
          </Button>
        </div>
      )}
    </div>
  )
}
