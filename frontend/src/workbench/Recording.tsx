import { useState } from 'react'
import { Alert, Button, Input, Progress, Select, Tag } from 'antd'
import {
  CheckCircleFilled,
  ArrowRightOutlined,
  QrcodeOutlined,
  UserOutlined,
  PlusOutlined,
} from '@ant-design/icons'
import { client } from '../api/client'
import { useAction, usePhones, useRefresh } from '../api/hooks'
import type { Activity, Run } from '../api/types'
import { date, option, title, total } from '../common'
import { HelpTerm } from '../Guide'
import { go } from '../navigation'
import { Join, Counts } from '../session/PhoneDesk'
import { Slots } from '../session/Slots'

interface Props {
  choices: Run[]
  base?: Run
  defaultId: string | null
  activity?: Activity
  recording: boolean
}

function PhoneControls({ id, online }: { id: string; online: boolean }) {
  const [slot, setSlot] = useState<string>()
  const phones = usePhones(true)
  const all = phones.isError ? [] : (phones.data ?? [])
  const phone = all.find((p) => p.slot_id === slot) ?? all.find((p) => p.run_id === id) ?? all[0]
  const send = useAction((mode: 'swipe' | 'chat') => client.switchPhone(phone.slot_id, mode, id))
  return (
    <div className="record-panel reveal">
      <div className="stack">
        <Join id={id} />
      </div>
      <div className="stack">
        {phones.isError ? (
          <Alert type="warning" message="无法读取手机状态，请检查连接。" />
        ) : phone ? (
          <>
            <div className="row">
              <strong className="good">
                <CheckCircleFilled /> 已连接 {phone.slot_id}
              </strong>
              <small>
                {phone.rtt_ms.toFixed(1)} ms <HelpTerm term="latency" />
              </small>
            </div>
            {all.length > 1 && (
              <Select
                aria-label="录制手机"
                value={phone.slot_id}
                onChange={setSlot}
                options={all.map((p) => ({ value: p.slot_id, label: p.slot_id }))}
              />
            )}
            <div className="tools">
              {(['swipe', 'chat'] as const).map((mode) => (
                <Button
                  key={mode}
                  data-remote={mode}
                  disabled={send.isPending}
                  loading={send.isPending && send.variables === mode}
                  type={mode === 'swipe' && !online ? 'primary' : 'default'}
                  onClick={() => send.mutate(mode)}
                >
                  {mode === 'swipe' ? '在手机上刷卡' : '在手机上聊天'}
                </Button>
              ))}
            </div>
            {phone.mode === 'cloth' && phone.run_id === id && <Counts phone={phone} />}
          </>
        ) : (
          <h3>等待手机接入</h3>
        )}
        <p>
          在手机上选「真人标准卷录制」，或用电脑切到刷卡、聊天。按平时的习惯操作，随时可点「结束并保存」。
        </p>
        <small>触控和按键会保存在本机，请使用虚构内容。切换场景时沿用同一份答卷。</small>
      </div>
    </div>
  )
}

export function Recording({ choices, base, defaultId, activity, recording }: Props) {
  const refresh = useRefresh()
  const [name, setName] = useState('')
  const create = useAction(async () => {
    const run = await client.create(name.trim() || '我的答卷 ' + date())
    await refresh()
    go('record', { id: run.run_id }, true)
  })
  const id = base?.run_id
  const save = useAction(async () => {
    if (id) {
      await client.edit(id, { make_default: true })
      await refresh()
    }
  })
  const n = activity?.valid_swipes ?? 0
  const count = total(activity?.slots)
  const online = !!activity?.online
  const ready = n >= 20 && !online
  const next = () =>
    go('home', { baseline: id, step: 'machine', partial: n < 20 ? String(n) : undefined })
  const record = () => (id ? go('record', { id }) : create.mutate(undefined))
  return (
    <div className="stack answer">
      <div className="row">
        <h2>
          <UserOutlined /> 我的答卷{' '}
          <Tag color="blue" bordered={false}>
            标准答案
          </Tag>
        </h2>
        {choices.length > 0 && (
          <div className="tools">
            <Select
              aria-label="切换我的答卷"
              showSearch
              optionFilterProp="label"
              optionLabelProp="name"
              className="choose-run"
              value={id}
              placeholder="选择已有答卷"
              options={choices.map((r) => ({ ...option(r), name: title(r) }))}
              onChange={(id) => go('home', { baseline: id }, true)}
            />
            {id && (
              <Button
                type="text"
                icon={<PlusOutlined />}
                onClick={() => go('home', { new: 'yes' })}
              >
                新录一份
              </Button>
            )}
          </div>
        )}
      </div>
      <section className="answer-sheet" id="live">
        <div className="summary-line">
          <div>
            <h3>{base ? title(base) : '先用手机留下一份日常操作'}</h3>
            <p>
              {base ? (
                <>
                  {online ? activity.online + ' 台正在录制' : count ? '手机已保存' : '等待录制'} ·{' '}
                  {count} 次动作
                  {defaultId === id && ' · 默认标准卷'}
                </>
              ) : (
                '像平时一样刷卡、聊天。考官会用你的习惯来评估机器。'
              )}
            </p>
          </div>
          {ready ? (
            <strong className="good">
              <CheckCircleFilled /> 已就绪
            </strong>
          ) : online ? (
            <Tag color="processing">录制中</Tag>
          ) : (
            <Tag bordered={false}>{id ? '待补录' : '尚未录制'}</Tag>
          )}
        </div>
        <div>
          <div className="row">
            <strong>
              有效滑动 <HelpTerm term="ml" />
            </strong>
            <span>
              <b className="amount">{n}</b> / 20 条
            </span>
          </div>
          <Progress
            showInfo={false}
            percent={Math.min(100, n * 5)}
            status={online && n < 20 ? 'active' : undefined}
          />
          <small>
            {n >= 20 ? (
              <span className="good">已满足综合模型的真人样本要求。</span>
            ) : (
              '综合模型还差 ' + (20 - n) + ' 条有效滑动。'
            )}
            机器还需至少 6 条，其他评分项按实际采集内容开放。
          </small>
        </div>
        {recording && activity && Object.keys(activity.slots).length > 1 && (
          <Slots slots={activity.slots} />
        )}
      </section>
      {!base && (
        <Input
          value={name}
          maxLength={128}
          aria-label="录制备注"
          onChange={(e) => setName(e.target.value)}
          placeholder="给答卷起个名字，例如「午休刷卡」（可选）"
        />
      )}
      {recording && id && <PhoneControls id={id} online={online} />}
      <div className="flow-nav">
        <div className="tools">
          {id && recording ? (
            <Button type="text" onClick={() => go('home', { baseline: id }, true)}>
              收起扫码区
            </Button>
          ) : (
            <Button
              type={ready ? 'default' : 'primary'}
              size="large"
              icon={<QrcodeOutlined />}
              onClick={record}
              loading={create.isPending}
            >
              {online ? '查看录制' : id ? '手机扫码补录' : '手机扫码作答'}
            </Button>
          )}
          {id && defaultId !== id && count > 0 && !online && (
            <Button type="text" loading={save.isPending} onClick={() => save.mutate(undefined)}>
              设为默认标准卷
            </Button>
          )}
        </div>
        {online ? (
          <small>请先在手机上结束并保存，再让机器作答。</small>
        ) : (
          count > 0 && (
            <Button
              type={ready ? 'primary' : 'default'}
              size="large"
              icon={<ArrowRightOutlined />}
              iconPosition="end"
              onClick={next}
            >
              {ready ? '下一步，机器作答' : '先测已有项目（不含综合模型）'}
            </Button>
          )
        )}
      </div>
    </div>
  )
}
