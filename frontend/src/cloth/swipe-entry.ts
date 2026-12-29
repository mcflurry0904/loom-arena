import './checklist'
import { loadLayout } from './layout'
import { setupInterference } from './interference'
import { swipe } from './swipe'

const layout = await loadLayout()
setupInterference(layout)
swipe(layout)
