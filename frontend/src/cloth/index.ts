import './checklist'
import { landscape } from './landscape'
import { byId } from './layout'

byId('cover').innerHTML = landscape(0)
const form = document.querySelector('form')!
const query = new URLSearchParams(location.search)
const role = form.querySelector('select')!
const run = form.querySelector<HTMLInputElement>('[name=run_id]')!
for (const input of form.querySelectorAll<HTMLInputElement | HTMLSelectElement>('input, select')) {
  const value = query.get(input.name)
  if (value) input.value = value
}
if (!query.has('role') && query.get('session_type')) role.value = query.get('session_type')!

const help = byId('join-help')
const local = ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname)
function checkId() {
  help.hidden = Boolean(run.value.trim())
  run.required = !local
  if (!local) help.textContent = '请在电脑上新建真人标准卷，然后扫码或输入实验编号。'
  form.querySelector('h1 small')!.textContent =
    role.value === 'human_baseline' ? '真人标准卷' : '候选测试'
}
checkId()
role.onchange = () => {
  run.value = ''
  checkId()
}
run.oninput = checkId
form.onsubmit = (e) => {
  e.preventDefault()
  for (const [k, v] of new FormData(form)) query.set(k, String(v).trim())
  const scene =
    e.submitter instanceof HTMLButtonElement && e.submitter.value === 'chat' ? 'chat' : 'swipe'
  query.delete('scene')
  location.assign('/cloth/' + scene + '?' + query)
}
