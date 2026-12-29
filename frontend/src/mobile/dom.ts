/** Shared, fail-fast binding for the two static Vite page templates. */
export function byId<T extends Element = HTMLElement>(id: string): T {
  const element = document.querySelector<T>('#' + id)
  if (!element) throw new Error('页面缺少元素 #' + id)
  return element
}
