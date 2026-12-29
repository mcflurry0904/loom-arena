import { useState } from 'react'
import { Button, Input, App, Select, Progress, Alert } from 'antd'
import { CopyOutlined, ExportOutlined, PlusOutlined } from '@ant-design/icons'
import {
  useAction,
  useActivity,
  usePhones,
  useLibrary,
  useSettings,
  useRefresh,
} from '../api/hooks'
import { client, params } from '../api/client'
import { copyText, prefix } from '../api/http'
import type { Phone, Remote } from '../api/types'
import { date, human, Loading, option, total } from '../common'
import { go, readRoute, useRoute } from '../navigation'
import { HelpTerm } from '../Guide'
import { Slots } from './Slots'

const counts = [
  ['cards', '刷卡', 20],
  ['swipes', '有效拖拽', 20],
  ['replies', '回复', 3],
  ['interruptions', '处理干扰', 1],
] as const
export default function PhoneDesk({ recording }: { recording: boolean }) {
  const { args, section } = useRoute()
  const { message } = App.useApp()
  const cfg = useSettings(),
    library = useLibrary(),
    phones = usePhones(true),
    refresh = useRefresh()
  const [name, setName] = useState('')
  const id = args.get('id') || undefined
  const progress = useActivity(id, true)
  const activity = progress.data
  const create = useAction(
    () => client.create(name.trim() || '手机录制 ' + date()),
    (r) => {
      void refresh()
      go('record', { id: r.run_id, from: section }, true)
      setName('')
    },
  )
  const save = useAction(
    () => client.edit(id!, { make_default: true }),
    () => {
      void message.success('已设为默认真人标准卷')
      void refresh()
      if (args.get('back')) location.replace('#' + readRoute(location.hash).desk)
      else go(section, {}, true)
    },
  )
  const remote = useAction(
    async ({ phone, mode }: { phone: Phone; mode: Remote }) => {
      let rid = id || phone.run_id
      if (mode === 'swipe' || mode === 'chat') {
        if (!rid || !library.data?.runs.some((r) => r.run_id === rid && human(r))) {
          rid = (await client.create(name.trim() || '手机录制 ' + date())).run_id
          void refresh()
        }
        go('record', { id: rid, from: section }, true)
      } else rid = ''
      await client.switchPhone(phone.slot_id, mode, rid || undefined)
    },
    () => {
      void message.success('已发送切换指令')
    },
  )
  if (!cfg.data || !library.data) return <Loading error={cfg.error || library.error} />
  const choices = library.data.runs.filter(human)
  return (
    <div className="phone-desk">
      {recording && (
        <div className="stack">
          {choices.length > 0 && (
            <label className="field">
              选择标准卷
              <Select
                showSearch
                optionFilterProp="label"
                options={[{ value: '', label: '新建真人标准卷' }, ...choices.map(option)]}
                value={id ?? ''}
                onChange={(id) => go('record', { id, from: section }, true)}
              />
            </label>
          )}
          {!id && (
            <div className="tools">
              <Input
                value={name}
                maxLength={128}
                aria-label="录制备注"
                placeholder="录制备注，如午休刷卡"
                onChange={(e) => setName(e.target.value)}
              />
              <Button
                type="primary"
                icon={<PlusOutlined />}
                loading={create.isPending}
                onClick={() => create.mutate(undefined)}
              >
                创建录制链接
              </Button>
            </div>
          )}
          {id && activity && (
            <section id="live" className="monitor">
              <div className="row">
                <h3>
                  {activity.online
                    ? activity.online + ' 台正在录制'
                    : activity.ended
                      ? '手机已保存'
                      : '等待手机录制'}
                </h3>
                <b>{total(activity.slots)} 次动作</b>
              </div>
              <Slots slots={activity.slots} />
              <Progress percent={Math.min(100, activity.valid_swipes * 5)} showInfo={false} />
              <small>
                有效拖拽 {activity.valid_swipes}/20{' '}
                {activity.valid_swipes < 20
                  ? 'ML 还差 ' + (20 - activity.valid_swipes) + ' 条'
                  : '已达到 ML 数量要求'}
              </small>
              {id !== library.data.default && (
                <Button
                  disabled={!activity.ended || !total(activity.slots)}
                  onClick={() => save.mutate(undefined)}
                  loading={save.isPending}
                >
                  保存并设为默认标准卷
                </Button>
              )}
            </section>
          )}
          {progress.error && <Alert type="warning" message="未找到这份录制，请重新选卷。" />}
          <small>
            按平时习惯刷卡和聊天，随时点手机底部「结束并保存」。操作与按键会保存在本机，请使用虚构内容。
          </small>
        </div>
      )}
      <Join id={id} inDrawer />
      <h3>在线手机 · {phones.data?.length ?? 0}</h3>
      <small>
        活体靶纸用于跟着目标做题。切换页面不会启动机械臂。
        <HelpTerm term="human_mirror" />
      </small>
      {phones.error ? (
        <Alert type="error" message="未能获取手机状态" />
      ) : !phones.data?.length ? (
        <p>连接后可在这里切换靶纸、刷卡和聊天。</p>
      ) : (
        phones.data.map((p) => (
          <div className="device stack" key={p.slot_id}>
            <div className="row">
              <b>{p.slot_id}</b>
              <span className="good">
                {{ mobile: '已连接', puppet: '靶纸就绪', cloth: '标准卷录制页' }[p.mode]}
              </span>
            </div>
            <code>
              {p.width} × {p.height} RTT {p.rtt_ms.toFixed(1)} ms 同步 {p.rounds}/5
              <HelpTerm term="latency" />
            </code>
            {p.step.step && (
              <p>
                {p.step.exam} {p.step.step}/{p.step.total} {p.step.label}
              </p>
            )}
            {p.mode === 'cloth' && <Counts phone={p} />}
            <div className="tools">
              {(['puppet', 'swipe', 'chat', 'mobile'] as const).map((mode) => (
                <Button
                  key={mode}
                  data-remote={mode}
                  size="small"
                  disabled={p.mode === mode || remote.isPending}
                  onClick={() => remote.mutate({ phone: p, mode })}
                >
                  {
                    {
                      puppet: '活体靶纸',
                      mobile: '回入口',
                      swipe: id || p.run_id ? '标准卷刷卡' : '新建并刷卡',
                      chat: id || p.run_id ? '标准卷聊天' : '新建并聊天',
                    }[mode]
                  }
                </Button>
              ))}
            </div>
            {p.mode === 'puppet' && (
              <Button
                type="primary"
                onClick={() =>
                  go('physical', {
                    slot_id: p.slot_id,
                    exam: 'puppet_human_mirror',
                    mode: 'human_mirror',
                  })
                }
              >
                前往人手同卷挑战
              </Button>
            )}
          </div>
        ))
      )}
      {!recording && (
        <Button block onClick={() => go('record', { from: section }, true)}>
          录真人标准卷
        </Button>
      )}
    </div>
  )
}
export function Counts({ phone: p }: { phone: Phone }) {
  return (
    <div className="counts">
      {counts.map(([k, text, n]) => (
        <small key={k} className={(p.counts[k] ?? 0) >= n ? 'good' : ''}>
          {text} {p.counts[k] ?? 0}/{n}
        </small>
      ))}
    </div>
  )
}

export function Join({ id, inDrawer }: { id?: string; inDrawer?: boolean }) {
  const [addr, setAddr] = useState('')
  const { message } = App.useApp()
  const cfg = useSettings()
  if (!cfg.data) return <Loading error={cfg.error} />
  const hosts = cfg.data.hosts.length ? cfg.data.hosts : ['127.0.0.1']
  const host = addr || hosts[0]
  const path = '/mobile' + params({ run_id: id })
  const url = 'http://' + host + ':' + cfg.data.port + path

  return (
    <>
      <div className="join">
        <img
          className="qr"
          id={inDrawer ? 'qr' : undefined}
          width="164"
          height="164"
          alt="统一手机入口二维码"
          src={prefix + 'qr' + params({ host, run_id: id })}
        />
        <div className="stack">
          <h3>{id ? '扫码继续录制' : '用手机扫描二维码'}</h3>
          <Select
            aria-label="连接地址"
            value={host}
            options={hosts.map((value) => ({ value }))}
            onChange={setAddr}
          />
          <code>{url.split('?')[0]}</code>
          <div className="tools">
            <Button
              size="small"
              icon={<CopyOutlined />}
              onClick={() =>
                copyText(url).then(
                  () => message.success('链接已复制'),
                  () => message.error('请手动复制链接'),
                )
              }
            >
              复制链接
            </Button>
            <Button
              size="small"
              icon={<ExportOutlined />}
              href={path}
              target="_blank"
              rel="noopener"
            >
              本机打开
            </Button>
          </div>
        </div>
      </div>
      <small>
        {cfg.data.local_only
          ? '当前仅本机可用。局域网扫码请用 loom-arena serve --host 0.0.0.0 启动。'
          : '手机和电脑接入同一可信局域网，选择对应网卡地址。多台手机请分别设置槽号。'}
      </small>
    </>
  )
}
