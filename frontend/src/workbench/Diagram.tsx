import { useId } from 'react'

const catalog: Record<string, [string, string, string]> = {
  quick_check: ['装机速检', '五点定位与正交滑动', '#2463e9'],
  standard_physical: ['全科体能', '九宫格、六向滑动与连点', '#0c8e83'],
  backlash_corner_torture: ['背隙与四角', '反向趋近与边缘精度', '#8854da'],
  solenoid_fatigue: ['电磁铁耐力', '七档脉宽与高频连点', '#db7319'],
  multi_slot_relay: ['多机接力', '跨槽余震与触控串扰', '#087fb4'],
  puppet_human_mirror: ['人手镜像挑战', '人手与机器逐题对照', '#d25178'],
  matrix_anti_mutex: ['八机矩阵', '跨机重叠与换槽节奏', '#2563eb'],
  feed_scroll_audit: ['信息流刷屏', '滑动曲线与阅读停留', '#0c8e83'],
  chat_typing_audit: ['盲打与干扰', '连续击键与弹窗反应', '#8854da'],
}
export const summary = (id: string) => catalog[id]
function Target({ x, y, r = 7 }: { x: number; y: number; r?: number }) {
  return (
    <g transform={'translate(' + x + ' ' + y + ')'}>
      <circle r={r * 1.6} fill="currentColor" opacity=".09" stroke="none" />
      <circle r={r} fill="white" />
      <path d={`M0 -${r + 4}v6M0 ${r + 4}v-6M-${r + 4} 0h6M${r + 4} 0h-6`} />
      <circle r="1.8" fill="currentColor" stroke="none" />
    </g>
  )
}
function Drawing({ id }: { id: string }) {
  switch (id) {
    case 'quick_check':
      return (
        <>
          <rect x="57" y="14" width="110" height="66" rx="10" fill="#fff" />
          <rect x="61" y="18" width="102" height="58" rx="7" opacity=".2" />
          {[
            [74, 30],
            [150, 30],
            [74, 64],
            [150, 64],
          ].map(([x, y]) => (
            <Target key={x + y} x={x} y={y} r={5} />
          ))}
          <Target x={112} y={47} r={14} />
          <path opacity=".45" strokeDasharray="2 4" d="M112 12v16m0 38v17M82 47h10m40 0h10" />
        </>
      )
    case 'standard_physical':
      return (
        <>
          <path opacity=".32" d="M74 19h76v56H74zm38 0v56M74 47h76" />
          {[74, 112, 150].map((x) =>
            [19, 47, 75].map((y) => <circle key={x + '-' + y} cx={x} cy={y} r="5" fill="#fff" />),
          )}
          <path
            className="trace"
            strokeWidth="2.4"
            d="M74 75C90 70 106 38 112 47S145 41 150 19m-9 6 9-6 4 10"
          />
          <Target x={112} y={47} />
        </>
      )
    case 'backlash_corner_torture':
      return (
        <>
          <path strokeWidth="2" d="M66 34V17h17m58 0h17v17M66 60v17h17m58 0h17V60" />
          <path d="M46 47h46l-7-6m7 6-7 6m93-6h-46l7 6m-7-6 7-6M112 8v20l-5-5m5 5 5-5m-5 63V66l-5 5m5-5 5 5" />
          <Target x={112} y={47} r={11} />
          <circle cx="120" cy="47" r="11" strokeDasharray="2 4" />
        </>
      )
    case 'solenoid_fatigue':
      return (
        <>
          <path d="M43 21h138M43 47h138M43 73h138" strokeDasharray="2 4" opacity=".5" />
          {[20, 35, 52, 40, 27].map((h, i) => (
            <rect
              key={i}
              x={54 + i * 26}
              y={73 - h}
              width="12"
              height={h}
              stroke="none"
              fill="currentColor"
              opacity=".12"
            />
          ))}
          <path
            strokeWidth="2.1"
            d="M42 73H54V53h12v20h14V38h12v35h14V21h12v52h14V33h12v40h14V46h12v27h12"
          />
          <circle cx="112" cy="21" r="4" fill="#fff" />
        </>
      )
    case 'multi_slot_relay':
    case 'matrix_anti_mutex':
      return (
        <g transform="translate(112 47) scale(1 .72) rotate(-26)">
          {[-2, -1, 0, 1].map((i) =>
            [-1, 0].map((j) => (
              <g transform={`translate(${32 * i + 3} ${40 * j + 2})`} key={i + '-' + j}>
                <rect width="24" height="36" rx="4" fill="#fff" />
                <path d="M9 4h6M10 32h4" />
              </g>
            )),
          )}
          <path d="M-49 18H-17L15-20H47" strokeWidth="3" strokeDasharray="4 4" />
          <Target x={-49} y={18} />
          <Target x={47} y={-20} />
        </g>
      )
    case 'puppet_human_mirror':
      return (
        <>
          <path opacity=".6" strokeDasharray="3 4" d="M49 67Q67 65 84 40T121 48T175 24" />
          <path strokeWidth="2.4" d="M49 67C69 66 70 17 91 25S106 74 140 59Q153 54 175 24" />
          <Target x={49} y={67} />
          <Target x={175} y={24} />
          <path d="M112 12v70" strokeDasharray="2 4" />
          <circle cx="112" cy="51" r="4" fill="#fff" />
        </>
      )
    case 'feed_scroll_audit':
      return (
        <>
          <rect x="73" y="10" width="78" height="74" rx="9" fill="#fff" />
          <path d="M84 22h48M84 29h35M84 56h48M84 63h32M84 70h40" />
          <rect fill="currentColor" opacity=".18" x="84" y="35" width="56" height="14" rx="2" />
          <path d="M158 72q14-22 7-50l-7 10m7-10 9 9" strokeWidth="2" />
        </>
      )
    default:
      return (
        <>
          {[0, 1, 2].map((j) =>
            [0, 1, 2, 3, 4, 5].map((i) => (
              <rect
                key={i + '-' + j}
                x={48 + i * 21 + j * 4}
                y={18 + j * 20}
                width="17"
                height="16"
                rx="3"
                fill="#fff"
              />
            )),
          )}
          <path d="M61 46l37-20 29 40 21-20" strokeWidth="2" strokeDasharray="4 3" />
          <Target x={98} y={26} />
          <Target x={127} y={66} />
        </>
      )
  }
}

export default function Diagram({ id }: { id: string }) {
  const grid = useId().replaceAll(':', '')
  return (
    <svg
      viewBox="0 0 224 94"
      className="schematic"
      aria-hidden="true"
      style={{ color: catalog[id]?.[2] }}
    >
      <pattern id={grid} width="10" height="10" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r=".85" fill="currentColor" opacity=".19" />
      </pattern>
      <rect width="224" height="94" fill={'url(#' + grid + ')'} />
      <g
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      >
        <Drawing id={id} />
      </g>
    </svg>
  )
}
