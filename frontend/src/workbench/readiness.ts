import type { CaptureMode, Environment, PhysicalMode } from '../api/types'

export function indicator(env: Environment | undefined, phones: number) {
  const rack = env?.hardware_ready
    ? '实体机柜空闲，已抬笔'
    : env?.hardware_ready === false
      ? '实体机柜未就绪'
      : env
        ? {
            ready: '虚拟机柜空闲',
            busy: '虚拟机柜忙碌',
            nonvirtual: '驱动类型未识别',
            offline: '未连接',
          }[env.gateway]
        : '检查中'
  const virtual = !!env?.stage.length && env.gateway === 'ready'
  const connected = !!(phones || virtual || env?.hardware_ready)
  return { rack, connected }
}

// A status snapshot can explain a blocked launch, never authorize a real move.
export function missing(
  mode: CaptureMode | PhysicalMode,
  env: Environment | undefined,
  slots: string[],
) {
  if (['offline_replay', 'human_mirror', 'sim_local'].includes(mode)) return []
  if (!env) return ['等待考场返回设备状态。']
  if (mode === 'puppet_phone')
    return env.hardware_ready
      ? []
      : ['需要连接实体网关。请核对机架编号、已抬笔、空闲且允许执行，再检查一次。']
  const problems: string[] = []
  if (!env.stage.length)
    problems.push('请在本机启动 3D 舞台（virtual-loom serve --preset matrix_8）。')
  else if (mode !== 'capture') {
    // The read-only capture backend discovers the active layout. The configured
    // probe slots only constrain active probes, not a one-phone capture.
    const absent = slots.filter((slot) => !env.stage.includes(slot))
    if (absent.length) problems.push('舞台缺少槽位 ' + absent.join('、') + '，请核对设备编号。')
  }
  if (mode !== 'capture' && env.gateway !== 'ready')
    problems.push(
      env.gateway === 'busy'
        ? '虚拟机柜正忙。请停止其他控制程序，等机柜空闲。'
        : '需要空闲的虚拟网关（loom-gateway serve --preset virtual）。',
    )
  return problems
}
