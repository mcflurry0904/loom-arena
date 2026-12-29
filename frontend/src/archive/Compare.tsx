import { useState } from 'react'
import { Button, Select, App, Alert } from 'antd'
import { DownloadOutlined, SwapOutlined, CopyOutlined } from '@ant-design/icons'
import { copyText, prefix } from '../api/http'
import { params, resultPath } from '../api/client'
import { useArchive, useExams, useLibrary, useStart } from '../api/hooks'
import { go, useRoute } from '../navigation'
import { date, Health, Loading, ref, option } from '../common'
import { merge, pair, type Row } from './records'

interface FileProps {
  url: string
  title: string
}

export function FileView(props: FileProps) {
  return <FileContent key={props.url} {...props} />
}

function FileContent({ url, title }: FileProps) {
  const [error, setError] = useState('')
  const { message } = App.useApp()
  const [text, setText] = useState('')
  return (
    <>
      <div className="tools report-tools">
        <Button
          disabled={!text}
          icon={<CopyOutlined />}
          onClick={() =>
            copyText(text).then(
              () => message.success('已复制诊断摘要'),
              () => message.error('复制失败，请手动选择正文'),
            )
          }
        >
          复制诊断摘要
        </Button>
        <Button
          href={url + (url.includes('?') ? '&' : '?') + 'download=true'}
          icon={<DownloadOutlined />}
          download
        >
          下载离线报告
        </Button>
      </div>
      {error ? (
        <Alert type="error" showIcon message={error} />
      ) : (
        <iframe
          src={url}
          className="full-frame"
          title={title}
          onLoad={(e) => {
            const doc = e.currentTarget.contentDocument
            if (!doc || doc.URL === 'about:blank') return
            if (!doc.querySelector('main')) {
              let msg = '未找到可比记录，请核对考卷和起终点。'
              try {
                const detail = JSON.parse(doc.body.innerText).detail
                if (typeof detail === 'string') msg = detail
              } catch {
                /* non-JSON error */
              }
              setError(msg)
            } else setText(doc.body.innerText.slice(0, 2800))
          }}
        />
      )}
    </>
  )
}

function MissingPair({ primary, mirror }: { primary: Row; mirror: boolean }) {
  const exam = primary.entry?.exam_id
  if (!mirror || !exam)
    return <Alert type="warning" message="还缺一份可比记录，请再完成一次同类考试。" />
  const needMachine = primary.kind === 'human_mirror'
  function prepare() {
    if (needMachine && exam === 'puppet_human_mirror')
      go('guide', { task: 'pk', human: primary.id })
    else go('physical', { exam, mode: needMachine ? 'offline_replay' : 'human_mirror' })
  }
  return (
    <Alert
      type="warning"
      message={needMachine ? '还缺一份同题的机器体能卷。' : '还缺一份同题的人手记录。'}
      action={<Button onClick={prepare}>{needMachine ? '让机器做这套题' : '用手做这套题'}</Button>}
    />
  )
}

export default function Compare() {
  const { args, view } = useRoute()
  const library = useLibrary(),
    archive = useArchive(),
    exams = useExams(),
    start = useStart()
  const [swap, toggle] = useState(false)
  const [base, setBase] = useState(args.get('baseline') ?? undefined)
  const [policy, choose] = useState('')
  const [other, select] = useState<string>()
  const [file, setFile] = useState('')
  if (!library.data || !archive.data) return <Loading error={library.error || archive.error} />
  const mode = args.get('compare')
  if (mode === 'joint')
    return <FileView url={prefix + 'joint_scorecard.html'} title="综合联考总单" />
  if (file) return <FileView url={file} title="同卷对照" />
  const all = merge(library.data, archive.data)
  const analyze = view === 'analyze'
  const requested = args.get('physical') || args.get('candidate')
  const primary = requested
    ? all.find((r) => r.id === requested)
    : all.find((r) => r.kind === (mode === 'diff' || mode === 'mirror' ? 'physical' : 'behavior'))
  if (!primary || (analyze && primary.kind !== 'behavior'))
    return <Alert message="档案中没有合适的待测卷，请先完成考试。" />
  const options = all.filter((r) => pair(primary, r) && (!mode || mode === pair(primary, r)))
  const previous = other || args.get('previous')
  const alt = previous ? options.find((r) => r.id === previous) : options[0]
  const mirror =
    primary.kind === 'human_mirror' ||
    mode === 'mirror' ||
    (!!alt && pair(primary, alt) === 'mirror')
  const [a, b] =
    (mirror ? primary.kind === 'human_mirror' : swap) && !analyze ? [primary, alt] : [alt, primary]
  const refs = library.data.runs.filter(ref)
  const baseline =
    refs.find((r) => r.run_id === (base || b?.run?.report?.baseline || library.data?.default)) ||
    refs[0]
  const behavior = primary.kind === 'behavior'
  const disabled = !b || (!analyze && !a) || (behavior && !baseline)
  const run = () => {
    if (disabled) return
    if (behavior && baseline) {
      start.mutate({
        mode: analyze ? 'analyze' : 'diff',
        baseline: baseline.run_id,
        candidate: b.id,
        previous: analyze ? undefined : a?.id,
        exam_id: policy,
      })
    } else if (a) setFile(resultPath(b.id) + params({ [mirror ? 'human' : 'previous']: a.id }))
  }
  function row(r: Row | undefined, label: string) {
    return (
      <div className="pairing">
        <small>{label}</small>
        {r && r === primary ? (
          <>
            <h3>{primary.title}</h3>
            <time>{date(primary.date)}</time>
          </>
        ) : (
          <Select
            aria-label={label}
            value={r?.id}
            placeholder="请选择另一份考卷"
            options={options.map((o) => ({
              value: o.id,
              label: o.title + ' · ' + date(o.date) + ' · ' + o.id.slice(-6),
            }))}
            onChange={select}
          />
        )}
      </div>
    )
  }
  return (
    <div className="compare">
      <h2>
        {analyze
          ? '重新阅卷'
          : mirror
            ? '人手与机器逐题对照'
            : behavior
              ? '行为前后对比'
              : '体能前后对比'}
      </h2>
      <div className="tools">
        {!analyze && row(a, mirror ? '人手' : '改动前')}
        {!analyze && !mirror && (
          <Button icon={<SwapOutlined />} aria-label="交换顺序" onClick={() => toggle(!swap)} />
        )}
        {row(b, analyze ? '待测卷' : mirror ? '机器' : '改动后')}
      </div>
      {!analyze &&
        !alt &&
        (options.length ? (
          <Alert type="warning" message="原先选择的记录已不可用，请重新选择。" />
        ) : (
          <MissingPair primary={primary} mirror={mirror} />
        ))}
      {behavior && (
        <>
          <label className="field">
            统一参考卷
            <Select
              showSearch
              optionFilterProp="label"
              options={refs.map(option)}
              value={baseline?.run_id}
              onChange={setBase}
            />
          </label>
          <Health run={baseline} />
          <label className="field">
            审查范围
            <Select
              value={policy}
              onChange={choose}
              options={[
                { value: '', label: '综合行为评测' },
                ...(exams.data ?? [])
                  .filter((e) => e.kind === 'behavioral' && e.id !== 'adversarial_blind_audit')
                  .map((e) => ({ value: e.id, label: e.title })),
              ]}
            />
          </label>
          <p>重新阅卷将更新该参考卷组合的报告。分数越低，整体偏差越小。</p>
        </>
      )}
      <Button type="primary" disabled={disabled} loading={start.isPending} onClick={run}>
        {analyze ? '生成报告' : mirror ? '生成机手对照' : '开始对比'}
      </Button>
    </div>
  )
}
