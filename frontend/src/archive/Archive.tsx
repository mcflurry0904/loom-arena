import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { App, Button, Dropdown, Empty, Input, Modal, Segmented, Table, Tooltip } from 'antd'
import { EllipsisOutlined, SwapOutlined, SearchOutlined, ReloadOutlined } from '@ant-design/icons'
import { date, Loading } from '../common'
import { HelpTerm } from '../Guide'
import { client, resultPath } from '../api/client'
import { busy, useAction, useArchive, useJob, useLibrary, useRefresh } from '../api/hooks'
import { go, useDeskRoute } from '../navigation'
import {
  action,
  filterRows,
  filters,
  kinds,
  merge,
  pair,
  show,
  type Filter,
  type Row,
} from './records'
import { Title, Grade } from './RecordCells'

export default function Archive() {
  const tab = useDeskRoute().args.get('tab') || ''
  const filter = Object.hasOwn(filters, tab) ? (tab as Filter) : 'all'
  return <Records key={filter} filter={filter} />
}

function Records({ filter }: { filter: Filter }) {
  const library = useLibrary(),
    archive = useArchive(),
    job = useJob(),
    refresh = useRefresh()
  const [term, search] = useState('')
  const [selected, select] = useState<string[]>([])
  const [renaming, rename] = useState<Row>()
  const [name, setName] = useState('')
  const { message, modal } = App.useApp()
  const edit = useAction(
    ({ row, name }: { row: Row; name?: string }) =>
      row.entry && name
        ? client.renameExam(row.id, name)
        : client.edit(row.id, name ? { name } : { make_default: true }),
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
      } else {
        await client.remove(r.id)
        cache.removeQueries({ queryKey: ['activity', r.id] })
      }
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
  const rows = filterRows(all, filter, term)
  const picks = selected
    .map((id) => all.find((r) => r.id === id))
    .filter((r): r is Row => !!r)
    .sort((a, b) => a.date - b.date)
  const mode = picks.length === 2 ? pair(picks[0], picks[1]) : undefined
  function compare() {
    let [a, b] = picks
    if (!mode) return
    if (mode === 'mirror' && b.kind === 'human_mirror') [a, b] = [b, a]
    go('diff', { compare: mode, previous: a.id, candidate: b.id })
  }
  function save() {
    if (renaming && name.trim() && !edit.isPending)
      edit.mutate({ row: renaming, name: name.trim() })
  }
  function menu(r: Row) {
    const items = [{ key: 'rename', label: '修改备注名' }]
    if (r.kind === 'human')
      items.push({ key: 'record', label: r.run?.online ? '查看进度' : '继续录制' })
    if (r.kind === 'human' && r.run?.stroke_count && r.id !== data.default)
      items.push({ key: 'default', label: '设为默认标准卷' })
    if (r.kind === 'reference') items.push({ key: 'simulate', label: '用于离线模拟' })
    if (r.kind === 'behavior' && r.run?.report)
      items.push({ key: 'analyze', label: '重新选择参考卷' })
    const protectedBy = busy(job.data) ? '任务进行中' : r.run?.online ? '录制中' : ''
    return (
      <Dropdown
        disabled={remove.isPending || edit.isPending}
        menu={{
          items: [
            ...items,
            {
              key: 'delete',
              label: protectedBy ? '删除考卷（' + protectedBy + '）' : '删除考卷',
              danger: true,
              disabled: !!protectedBy,
            },
          ],
          onClick: ({ key }) => {
            if (key === 'rename') {
              setName(r.run?.name ?? r.title)
              rename(r)
            }
            if (key === 'default') edit.mutate({ row: r })
            if (key === 'record') go('record', { id: r.id })
            if (key === 'simulate') go('simulation', { baseline: r.id })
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
                onOk: () => remove.mutateAsync(r),
              })
          },
        }}
        trigger={['click']}
      >
        <Button
          size="small"
          type="text"
          loading={edit.isPending && edit.variables.row.id === r.id}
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
            {filter === 'dev'
              ? '离线模拟、实验与自检记录仅供联调。'
              : '勾选两份同类记录查看前后变化。硬件校准需选择同一套题。'}{' '}
            数据来源 <HelpTerm term="source" />
          </p>
        </div>
        <Button
          icon={<ReloadOutlined />}
          loading={library.isFetching || archive.isFetching}
          onClick={() => void refresh()}
          aria-label="刷新档案"
        />
      </div>
      <div className="row filters">
        <div className="scroll">
          <Segmented
            value={filter}
            onChange={(value) => go('library', { tab: value === 'all' ? undefined : value }, true)}
            options={Object.entries(filters).map(([value, label]) => ({ value, label }))}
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
                ? picks[0].kind === 'human_mirror'
                  ? '再选一份同题记录，可和机器逐题对照'
                  : picks[0].kind === 'physical'
                    ? '再选一份相同考卷的记录'
                    : '再选一份' + kinds[picks[0].kind]
                : mode === 'mirror'
                  ? '按题目逐项配对'
                  : '按记录时间从早到晚排列'}
            </small>
          </div>
          <div className="tools">
            <Button onClick={() => select([])}>清空</Button>
            <Button type="primary" disabled={!mode} onClick={compare} icon={<SwapOutlined />}>
              {mode === 'mirror' ? '机手同卷对照' : '前后对比'}
            </Button>
          </div>
        </div>
      )}
      <Table<Row>
        dataSource={rows}
        rowKey="id"
        locale={{
          emptyText: (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description={
                term.trim()
                  ? '没有匹配的记录'
                  : filter === 'dev'
                    ? '还没有开发记录'
                    : filter === 'physical'
                      ? '还没有硬件校准单'
                      : filter === 'behavior'
                        ? '还没有机器答卷'
                        : '还没有答卷，先去仿人评测录一份自己的答卷。'
              }
            >
              {term.trim() ? (
                <Button onClick={() => search('')}>清除搜索</Button>
              ) : filter === 'physical' ? (
                <Button href="#hardware">去硬件校准</Button>
              ) : (
                filter !== 'dev' && <Button href="#home">去仿人评测</Button>
              )}
            </Empty>
          ),
        }}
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
              !selected.includes(r.id) &&
              (picks.length >= 2 || (!!picks.length && !pair(picks[0], r))),
          }),
          renderCell: (_checked, r, _index, node) =>
            selected.length && !selected.includes(r.id) && picks[0] && !pair(picks[0], r) ? (
              <Tooltip title="请选择同类记录，校准单还需同题">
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
          { title: '类型', width: 164, render: (_, r) => kinds[r.kind] },
          {
            title: '记录时间',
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
        onOk={save}
      >
        <Input
          aria-label="备注名"
          maxLength={128}
          value={name}
          onChange={(e) => setName(e.target.value)}
          onPressEnter={save}
        />
        {renaming?.entry && <small>备注只用于查找，保留原报告中的考卷名称和测量结果。</small>}
      </Modal>
    </>
  )
}
