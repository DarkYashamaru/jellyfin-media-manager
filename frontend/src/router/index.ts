import { createRouter, createWebHistory } from 'vue-router'

import AnalysisView from '@/views/AnalysisView.vue'
import HomeView from '@/views/HomeView.vue'
import ReEncodeView from '@/views/ReEncodeView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'home',
      component: HomeView,
    },
    {
      path: '/analysis',
      name: 'analysis',
      component: AnalysisView,
    },
    {
      path: '/re-encode',
      name: 're-encode',
      component: ReEncodeView,
    },
  ],
})

export default router
