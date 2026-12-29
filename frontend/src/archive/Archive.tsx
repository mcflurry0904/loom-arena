import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { App, Button, Dropdown, Input, Modal, Segmented, Table, Tooltip } from 'antd'
import {
  EllipsisOutlined,
  FileDoneOutlined,
  SwapOutlined,
  SearchOutlined,
  ReloadOutlined,
} from '@ant-design/icons'
import { date, Loading } from '../common'
import { HelpTerm } from '../Guide'
import { client, resultPath } from '../api/client'
import { useAction, useArchive, useLibrary, useRefresh } from '../api/hooks'
import { go, useRoute } from '../navigation'
import { action, comparable, kinds, merge, pair, show, type Kind, type Row } from './records'
import { Title, Grade } from './Recent'

const keys = ['all', ...Object.keys(kinds)]
export default function Archive() {
  const library = useLibrary(),
    archive = useArchive(),
    refresh = useRefresh()
  const { args } = useRoute()
  const [filter, filterBy] = useState(keys[Number(args.get('tab'))] ?? 'all')
  const [term, search] = useState('')
  const [selected, select] = useState<string[]>([])
  const [renaming, rename] = useState<Row>()
  const [name, setName] = useState('')
  const { message, modal } = App.useApp()
  const edit = useAction(
    (data: { id: string; name?: string; make_default?: boolean }) =>
      client.edit(data.id, { name: data.name, make_default: data.make_default }),
    () => {
      rename(undefined)
      void refresh()
      void message.success('已保存更改')
    },
  )
  const cache = useQueryClient()
  const remove = useAction(
    async (r: Row) => {
      if (r.entry) {
        await client.removeExam(r.id)
        cache.removeQueries({ queryKey: ['snapshot', resultPath(r.id, 'json')] })
      } else await client.remove(r.id)
      return r.id
    },
    (id) => {
      void refresh()
      select((ids) => ids.filter((key) => key !== id))
      void message.success('已删除考卷')
    },
  )
  if (!library.data || !archive.data)
    return <Loading error={library.error || archive.error} retry={refresh} />
  const data = library.data
  const all = merge(data, archive.data)
  const rows = all.filter(
    (r) =>
      (filter === 'all' || filter === r.kind) &&
      [r.id, r.title, r.run?.name, r.entry?.exam_id, r.verdict, r.detail, kinds[r.kind]]
        .join(' ')
        .toLowerCase()
        .includes(term.toLowerCase().trim()),
  )
  const picks = selected.map((id) => all.find((r) => r.id === id)).filter((r): r is Row => !!r)
  function compare() {
    let [a, b] = picks
    if (!a || !b) return
    const mode = pair(a, b)
    if (mode === 'mirror' ? b.kind === 'human_mirror' : a.date > b.date) [a, b] = [b, a]
    go('diff', { compare: mode, previous: a.id, candidate: b.id })
  }
  function menu(r: Row) {
    const items = r.run ? [{ key: 'rename', label: '修改备注名' }] : []
    if (r.kind === 'human' && r.run?.stroke_count && r.id !== data.default)
      items.push({ key: 'default', label: '设为默认标准卷' })
    if (r.kind === 'behavior') items.push({ key: 'analyze', label: '重新选择参考卷' })
    return (
      <Dropdown
        menu={{
          items: [...items, { key: 'delete', label: '删除考卷', danger: true }],
          onClick: ({ key }) => {
            if (key === 'rename' && r.run) {
              setName(r.run.name)
              rename(r)
            }
            if (key === 'default') edit.mutate({ id: r.id, make_default: true })
            if (key === 'analyze') go('analyze', { candidate: r.id })
            if (key === 'delete')
              modal.confirm({
                title: '删除「' + r.title + '」？',
                content: (
                  <>
                    <p>
                      {kinds[r.kind]} · {date(r.date)} · {r.id.slice(-8)}
                    </p>
                    {r.entry
                      ? '这份归档记录会永久删除。其他报告中已保存的对照数据和已导出的文件保留。'
                      : '动作、页面事件和关联报告会永久删除。已导出的文件保留。'}
                  </>
                ),
                okText: '确认删除',
                cancelText: '取消',
                okButtonProps: { danger: true },
                onOk: () => remove.mutate(r),
              })
          },
        }}
        trigger={['click']}
      >
        <Button
          size="small"
          type="text"
          disabled={remove.isPending}
          aria-label={'管理 ' + r.title}
          icon={<EllipsisOutlined />}
        />
      </Dropdown>
    )
  }
  return (
    <>
      <div className="heading">
        <div>
          <h1>考卷档案</h1>
          <p>
            勾选两份机器卷查看前后变化，或选同题的人手卷与机器卷逐题对照。溯源等级{' '}
            <HelpTerm term="source" />
          </p>
        </div>
        <div className="tools">
          <Button icon={<ReloadOutlined />} onClick={() => void refresh()} aria-label="刷新档案" />
          <Button icon={<FileDoneOutlined />} onClick={() => go('diff', { compare: 'joint' })}>
            综合联考总单
          </Button>
        </div>
      </div>
      <div className="row filters">
        <div className="scroll">
          <Segmented
            value={filter}
            onChange={filterBy}
            options={keys.map((k) => ({
              value: k,
              label: k === 'all' ? '全部' : kinds[k as Kind],
            }))}
          />
        </div>
        <Input
          allowClear
          prefix={<SearchOutlined />}
          aria-label="搜索档案"
          placeholder="名称、编号或来源"
          value={term}
          onChange={(e) => search(e.target.value)}
        />
      </div>
      {picks.length > 0 && (
        <div className="selection-bar">
          <div>
            <strong>已选 {picks.length}/2</strong> {picks.map((p) => p.title).join(' / ')}
            <small>
              {picks.length === 1
                ? picks[0].kind === 'behavior'
                  ? '再选一份机器行为卷'
                  : picks[0].kind === 'human_mirror'
                    ? '再选一份同题的机器体能卷'
                    : '再选一次相同考卷的记录'
                : '可在对比前核对顺序'}
            </small>
          </div>
          <div className="tools">
            <Button onClick={() => select([])}>清空</Button>
            <Button
              type="primary"
              disabled={picks.length < 2}
              onClick={compare}
              icon={<SwapOutlined />}
            >
              {picks.some((r) => r.kind === 'human_mirror') ? '机手同卷对照' : '前后对比'}
            </Button>
          </div>
        </div>
      )}
      <Table<Row>
        dataSource={rows}
        rowKey="id"
        scroll={{ x: 850 }}
        pagination={{ pageSize: 12, showSizeChanger: false, hideOnSinglePage: true }}
        rowSelection={{
          selectedRowKeys: picks.map((p) => p.id),
          hideSelectAll: true,
          preserveSelectedRowKeys: true,
          onChange: (ids) => select(ids.map(String)),
          getCheckboxProps: (r) => ({
            'aria-label': '选择 ' + r.title,
            disabled:
              !comparable(r) ||
              (!selected.includes(r.id) &&
                (picks.length >= 2 || (!!picks.length && !pair(picks[0], r)))),
          }),
          renderCell: (_checked, r, _index, node) =>
            !comparable(r) ? null : selected.length &&
              !selected.includes(r.id) &&
              picks[0] &&
              !pair(picks[0], r) ? (
              <Tooltip title="请选择同类行为卷或同题体能卷">
                <span>{node}</span>
              </Tooltip>
            ) : (
              node
            ),
        }}
        columns={[
          {
            title: '考卷',
            render: (_, r) => (
              <Tooltip title={r.id}>
                <div>
                  <Title r={r} isDefault={data.default === r.id} />
                </div>
              </Tooltip>
            ),
          },
          { title: '类型', width: 130, render: (_, r) => kinds[r.kind] },
          {
            title: '考试时间',
            width: 190,
            sorter: (a, b) => a.date - b.date,
            render: (_, r) => <time>{date(r.date)}</time>,
          },
          { title: '结果', width: 144, render: (_, r) => <Grade r={r} /> },
          {
            title: '操作',
            width: 156,
            render: (_, r) => (
              <div className="tools">
                <Button type="link" size="small" onClick={() => show(r, 'library')}>
                  {action(r)}
                </Button>
                {menu(r)}
              </div>
            ),
          },
        ]}
      />
      <Modal
        open={!!renaming}
        title="修改备注名"
        onCancel={() => rename(undefined)}
        okText="保存"
        okButtonProps={{ disabled: !name.trim() }}
        confirmLoading={edit.isPending}
        onOk={() => renaming && edit.mutate({ id: renaming.id, name: name.trim() })}
      >
        <Input
          aria-label="备注名"
          maxLength={128}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </Modal>
    </>
  )
}
