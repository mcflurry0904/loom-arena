import { useState } from 'react'
import { Drawer, Input, Popover } from 'antd'
import {
  QuestionCircleOutlined,
  SearchOutlined,
  BookOutlined,
  AimOutlined,
  UserOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons'
import { Boundary } from './Boundary'

const terms = {
  physical: [
    '硬件校准',
    '检查机器点得准不准、滑动会不会断、按压时长对不对。无需真人标准卷。',
    '仅「真机靶纸」会驱动实体机架。',
  ],
  behavior: [
    '仿人评测',
    '把机器刷卡、聊天和换设备的节奏与参考卷对照。分数越高，差异越大。',
    '考场不会驱动实体机架。',
  ],
  baseline: [
    '真人标准卷',
    '你平时刷卡、聊天留下的自然动作，供仿人评测作参考。下次可以继续补录。',
    '只记录手机操作，不控制机械臂。',
  ],
  puppet_phone: [
    '真机靶纸',
    '把手机固定在机架上，打开显示目标的靶纸，测量机械臂真实触点。活体指逐题响应，不做人脸识别。',
    '开考会驱动实体机架，先检查槽号、标定和行程净空。',
  ],
  human_mirror: [
    '人手同卷',
    '跟随手机靶纸点、滑、按，再让机器做相同题目。跟提示做的动作不能当成自然标准卷。',
    '人手这一轮不会驱动机械臂。',
  ],
  capture: [
    'Weaver 旁路直采',
    'Weaver 是安排机器动作的程序。它运行时，考场只旁听 3D 舞台的触控。填本机 Weaver 端口可逐笔核验来源。',
    '考场只读，不控制或停止其他程序。',
  ],
  gateway: [
    '虚拟机柜探针',
    '用考场自带的动作脚本主动测试空闲的虚拟机柜。先停止其他控制程序。',
    '只向虚拟驱动发动作，仅供内部联调。',
  ],
  virtual_stage: [
    '3D 虚拟舞台',
    '电脑里的模拟机架与手机。可以先验证规划和执行能否接通。',
    '只驱动虚拟机柜，不能验证实体精度。',
  ],
  offline_replay: [
    '离线快速体验',
    '用本地生成的触点演示硬件校准和报告。',
    '不用接设备，不会驱动机械臂。',
  ],
  sim_local: [
    '离线模拟',
    '在电脑上生成机器行为，可以搭配真人或合成参考卷练习看报告。',
    '不会驱动机械臂，结果仅供内部联调。',
  ],
  source: [
    '溯源等级',
    '实战级看实体触控或真人卷与逐笔核实的 Weaver 行为。虚拟闭环只验证舞台。内部联调用于探针、回放、合成参考等。',
    '来源说明测了什么。即便通过，也不能把虚拟触控当成硬件达标。',
  ],
  audit: [
    '考官自检',
    '用 8 类已知异常和 2 组正常对照，看评分程序有没有漏报或误报。真人样本不够时会注明合成替代。',
    '在本机运行，不会驱动机械臂。',
  ],
  ml: [
    '综合模型（ML）',
    '一起比较多种滑动特征。参考卷至少要 20 条有效滑动，机器卷至少 6 条。时长需达 80 毫秒，至少 6 个不同采样时刻。',
    '样本不足时只看能测的项目，数量达标也要检查数据是否有变化。',
  ],
  slot: [
    '槽位',
    '每台手机在机架里的位置编号。手机、网关和舞台要指向同一位置。',
    '选择槽位不会移动机械臂。',
  ],
  latency: [
    '往返延迟（RTT）',
    '电脑发出消息到收到手机回复的耗时。数字越小说明连接响应越快。',
    '校时不会控制机械臂。',
  ],
} as const

export type Term = keyof typeof terms
function Explanation({ term }: { term: Term }) {
  const [, meaning, limit] = terms[term]
  return (
    <div className="definition">
      <p>{meaning}</p>
      <small className={term === 'puppet_phone' ? 'warn' : ''}>{limit}</small>
    </div>
  )
}

export function HelpTerm({ term }: { term: Term }) {
  const title = terms[term][0]
  return (
    <Popover
      trigger={['hover', 'click', 'focus']}
      title={title}
      content={<Explanation term={term} />}
    >
      <button type="button" className="term-help" aria-label={'了解' + title}>
        <QuestionCircleOutlined />
      </button>
    </Popover>
  )
}

export function Guide() {
  const [open, setOpen] = useState(false)
  const [query, search] = useState('')
  const keys = (Object.keys(terms) as Term[]).filter((k) =>
    terms[k].join(' ').toLowerCase().includes(query.trim().toLowerCase()),
  )
  const close = () => {
    setOpen(false)
    search('')
  }
  return (
    <>
      <button
        type="button"
        className="manual"
        onClick={() => setOpen(true)}
        aria-label="考场说明书"
        title="考场说明书"
      >
        <BookOutlined />
        <span>说明书</span>
      </button>
      <Drawer title="考场说明书" open={open} width={510} onClose={close} destroyOnHidden>
        <Boundary onBack={close}>
          <div className="stack manual-content">
            <h2>先看你想知道什么</h2>
            <div className="three-ways">
              <div>
                <AimOutlined />
                点得准吗？<strong>硬件校准</strong>
              </div>
              <div>
                <UserOutlined />
                像真人吗？<strong>仿人评测</strong>
              </div>
              <div>
                <SafetyCertificateOutlined />
                评分准吗？<strong>考官自检</strong>
              </div>
            </div>
            <div className="equipment">
              <p>
                <strong>只有电脑</strong>打开右上角「开发与自检」，试跑示例或查考官。
              </p>
              <p>
                <strong>有手机</strong>在「仿人评测」里自然刷卡、聊天，留下标准答案。
              </p>
              <p>
                <strong>有 3D 舞台</strong>接虚拟网关测执行，或旁听 Weaver 跑任务。
              </p>
              <p>
                <strong>有实体机架</strong>固定并标定手机，再选「真机靶纸」。
              </p>
            </div>
            <h2>术语速查</h2>
            <Input
              allowClear
              prefix={<SearchOutlined />}
              value={query}
              onChange={(e) => search(e.target.value)}
              placeholder="搜索考法、设备或来源"
              aria-label="搜索术语"
            />
            {keys.map((k) => (
              <section key={k}>
                <h3>{terms[k][0]}</h3>
                <Explanation term={k} />
              </section>
            ))}
            {!keys.length && <p>没有匹配的术语，试试「机架」或「标准卷」。</p>}
          </div>
        </Boundary>
      </Drawer>
    </>
  )
}
