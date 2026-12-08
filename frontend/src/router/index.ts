import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import DockOccupancyView from '@/views/DockOccupancyView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/dock-occupancy', name: 'dock-occupancy', component: DockOccupancyView },
    { path: '/transport/dock-occupancy', name: 'transport-dock-occupancy', component: DockOccupancyView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
