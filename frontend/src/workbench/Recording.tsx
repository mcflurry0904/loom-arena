import { useState } from 'react'
import { Alert, Button, Input, Progress, Select, Steps } from 'antd'
import { CheckCircleFilled, ArrowRightOutlined } from '@ant-design/icons'
import { client } from '../api/client'
import { useAction, useActivity, useLibrary, usePhones, useRefresh } from '../api/hooks'
import { date, human, Loading, title, total } from '../common'
import { HelpTerm } from '../Guide'
import { go, useDeskRoute } from '../navigation'
import { Join, Counts } from '../session/PhoneDesk'
import { Slots } from '../session/Slots'

export function Recording() {
  const { args } = useDeskRoute()
  const id = args.get('id') || undefined
  const [slot, setSlot] = useState<string>()
  const [name, setName] = useState('')
  const library = useLibrary()
  const refresh = useRefresh()
  const ready = args.get('saved') === 'yes' && !!id && library.data?.default === id
  const phones = usePhones(!ready)
  const all = phones.isError ? [] : (phones.data ?? [])
  const selected =
    slot ??
    args.get('slot_id') ??
    all.find((p) => id && p.run_id === id)?.slot_id ??
    all[0]?.slot_id
  const phone = all.find((p) => p.slot_id === selected)
  const existing = library.data?.runs.find((r) => r.run_id === id && human(r))
  const progress = useActivity(id, !ready)
  const activity = progress.data
  const count = total(activity?.slots)
  const canSave = !!activity?.ended && !activity.online && count > 0 && !progress.isError
  const send = useAction(async (mode: 'swipe' | 'chat') => {
    if (!phone) return
    const rid = id ?? (await client.create(name.trim() || '手机录制 ' + date())).run_id
    if (!id) {
      void refresh()
      go(
        'guide',
        { task: 'record', id: rid, slot_id: phone.slot_id, exam: args.get('exam') ?? undefined },
        true,
      )
    }
    await client.switchPhone(phone.slot_id, mode, rid)
  })
  const save = useAction(async () => {
    if (!id || !canSave) return
    await client.edit(id, { make_default: true })
    await refresh()
    go('guide', { task: 'record', id, saved: 'yes', exam: args.get('exam') ?? undefined }, true)
  })
  if (!library.data) return <Loading error={library.error} retry={refresh} />
  const n = activity?.valid_swipes ?? 0
  const state = ready && canSave ? 2 : phone || canSave ? 1 : 0
  return (
    <div className="stack">
      <Steps
        size="small"
        current={state}
        items={['连接手机', '自然刷卡或聊天', '带着标准卷去考试'].map((title) => ({ title }))}
      />
      <div className="flow-body stack">
        {state === 2 && existing ? (
          <>
            <h2 className="good">
              <CheckCircleFilled /> 已设为默认真人标准卷
            </h2>
            <p>
              「{title(existing)}」已保存 <b>{count}</b> 次动作。下次考机器会优先选用这份记录。
            </p>
            <div className="tools">
              <Button
                size="large"
                type="primary"
                icon={<ArrowRightOutlined />}
                iconPosition="end"
                onClick={() =>
                  go('guide', {
                    task: 'test',
                    kind: 'behavior',
                    baseline: id,
                    exam: args.get('exam') ?? undefined,
                  })
                }
              >
                拿这份标准卷去考考机器
              </Button>
              <Button
                onClick={() =>
                  go('guide', { task: 'record', id, exam: args.get('exam') ?? undefined })
                }
              >
                继续补录
              </Button>
            </div>
          </>
        ) : (
          <>
            <h2>
              {state === 0 ? '手机和电脑连上同一网络' : '按平时的习惯操作'}{' '}
              <HelpTerm term="baseline" />
            </h2>
            <p>考场会记录触控和输入，请使用虚构内容。录制不会控制机械臂。</p>
            {(!phone || all.length > 1) && all.length > 0 && (
              <Select
                aria-label="录制手机"
                value={selected}
                onChange={setSlot}
                options={all.map((p) => ({ value: p.slot_id, label: p.slot_id }))}
              />
            )}
            {phones.isError && <Alert type="warning" message="无法读取手机状态，请检查连接。" />}
            {!phone && <Join id={existing?.run_id} />}
            {phone && (
              <>
                <div className="row flow-phone">
                  <strong className="good">
                    <CheckCircleFilled /> 已连接 <code>{phone.slot_id}</code>
                  </strong>
                  <span>
                    <code>{phone.rtt_ms.toFixed(1)} ms</code> <HelpTerm term="latency" />
                  </span>
                </div>
                {!id && (
                  <Input
                    value={name}
                    maxLength={128}
                    onChange={(e) => setName(e.target.value)}
                    aria-label="录制备注"
                    placeholder="给标准卷起个名字（可选）"
                  />
                )}
                <div className="tools">
                  {(['swipe', 'chat'] as const).map((mode) => (
                    <Button
                      key={mode}
                      data-remote={mode}
                      disabled={send.isPending || save.isPending}
                      loading={send.isPending && send.variables === mode}
                      type={mode === 'swipe' && !activity?.online ? 'primary' : 'default'}
                      onClick={() => send.mutate(mode)}
                    >
                      {mode === 'swipe' ? '在手机上刷卡' : '在手机上聊天'}
                    </Button>
                  ))}
                </div>
                <small>
                  {id ? '切换场景会沿用这份卷。' : '选择场景后自动新建一份标准卷。'}
                  做完在手机底部点「结束并保存」。
                </small>
              </>
            )}
            {progress.error && (
              <Alert
                type="warning"
                message="无法读取这份标准卷，请重新选择。"
                action={<Button onClick={() => go('guide', { task: 'record' })}>新建录制</Button>}
              />
            )}
          </>
        )}
        {activity && (
          <section className="monitor" id="live">
            <div className="row">
              <h3>
                {activity.online
                  ? activity.online + ' 台正在录制'
                  : activity.ended
                    ? '手机已保存'
                    : '等待手机录制'}
              </h3>
              <b>{count} 次动作</b>
            </div>
            {state !== 2 && <Slots slots={activity.slots} />}
            {phone?.mode === 'cloth' && phone.run_id === id && <Counts phone={phone} />}
            <Progress percent={Math.min(100, n * 5)} showInfo={false} />
            <div>
              有效拖拽 <b>{n}/20</b> ·{' '}
              {n < 20 ? (
                <span className="warn">综合模型还差 {20 - n} 条，其他项目可先测</span>
              ) : (
                <span className="good">已达到 ML 数量要求</span>
              )}{' '}
              <HelpTerm term="ml" />
            </div>
            {!count && activity.ended && <small>这份卷还没有动作，请重新进入刷卡或聊天。</small>}
          </section>
        )}
        {state !== 2 && (
          <Button
            type="primary"
            size="large"
            disabled={!canSave || send.isPending}
            loading={save.isPending}
            onClick={() => save.mutate(undefined)}
          >
            保存并设为默认标准卷
          </Button>
        )}
      </div>
    </div>
  )
}
