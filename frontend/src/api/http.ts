export const prefix = '/api/v1/console/'

export async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, { cache: 'no-store', ...options })
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null)
    const detail = data && typeof data === 'object' && 'detail' in data ? data.detail : null
    if (typeof detail === 'string' && /[\u4e00-\u9fff]/.test(detail)) throw Error(detail)
    const reasons: Record<number, string> = {
      400: '请求参数有误，请核对考卷、地址和输入内容。',
      403: '请在考场电脑上用 127.0.0.1 打开控制台。',
      404: '未找到记录，请刷新考卷档案。',
      409: '当前状态不允许该操作，请检查手机和考试状态。',
      422: '请检查卷号、备注和数字范围。',
    }
    throw Error(reasons[response.status] ?? '考场服务暂时不可用，请稍后重试。')
  }
  return response.json() as Promise<T>
}

export async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const el = document.createElement('textarea')
    el.value = text
    el.style.cssText = 'position:fixed;opacity:0;top:0'
    document.body.append(el)
    try {
      el.select()
      if (!document.execCommand?.('copy')) throw Error('浏览器未允许复制，请手动选择。')
    } finally {
      el.remove()
    }
  }
}

export const problem = (error: unknown) =>
  error instanceof Error && !(error instanceof TypeError)
    ? error.message
    : '连接中断，请检查考场服务。'
