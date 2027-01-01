import { useState } from 'react'
import { Button, App, Select, Alert } from 'antd'
import { CopyOutlined, ExportOutlined } from '@ant-design/icons'
import { useAction, usePhones, useSettings, useLibrary, useRefresh } from '../api/hooks'
import { client, params } from '../api/client'
import { copyText, prefix } from '../api/http'
import type { Phone, Remote } from '../api/types'
import { date, human, Loading } from '../common'
import { go } from '../navigation'
import { HelpTerm } from '../Guide'

const counts = [
  ['cards', '刷卡', 20],
  ['swipes', '有效拖拽', 20],
  ['replies', '回复', 3],
  ['interruptions', '处理干扰', 1],
] as const
export default function PhoneDesk() {
  const { message } = App.useApp()
  const library = useLibrary(),
    phones = usePhones(true),
    refresh = useRefresh()
  const remote = useAction(
    async ({ phone, mode }: { phone: Phone; mode: Remote }) => {
      let rid = phone.run_id
      if (mode === 'swipe' || mode === 'chat') {
        if (!rid || !library.data?.runs.some((r) => r.run_id === rid && human(r))) {
          rid = (await client.create('手机录制 ' + date())).run_id
          void refresh()
        }
        go('record', { id: rid }, true)
      } else rid = ''
      await client.switchPhone(phone.slot_id, mode, rid || undefined)
    },
    () => {
      void message.success('已发送切换指令')
    },
  )
  if (!library.data) return <Loading error={library.error} />
  return (
    <div className="phone-desk">
      <Join inDrawer />
      <h3>在线手机 · {phones.data?.length ?? 0}</h3>
      <small>真机靶纸接收校准目标。切换页面不会启动机械臂。</small>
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
                  loading={
                    remote.isPending &&
                    remote.variables.phone === p &&
                    remote.variables.mode === mode
                  }
                  disabled={p.mode === mode || remote.isPending}
                  onClick={() => remote.mutate({ phone: p, mode })}
                >
                  {
                    {
                      puppet: '活体靶纸',
                      mobile: '回入口',
                      swipe: p.run_id ? '标准卷刷卡' : '新建并刷卡',
                      chat: p.run_id ? '标准卷聊天' : '新建并聊天',
                    }[mode]
                  }
                </Button>
              ))}
            </div>
          </div>
        ))
      )}
      <Button block onClick={() => go('record')}>
        录制我的答卷
      </Button>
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
