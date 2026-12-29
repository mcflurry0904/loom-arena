import './checklist'
import { loadLayout } from './layout'
import { setupInterference } from './interference'
import { chat } from './chat'

const layout = await loadLayout()
setupInterference(layout)
chat(layout)
