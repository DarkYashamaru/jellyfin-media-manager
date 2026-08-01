import { createRouter, createWebHistory } from 'vue-router'

import AnalysisResultsView from '@/views/AnalysisResultsView.vue'
import AnalysisView from '@/views/AnalysisView.vue'
import HomeView from '@/views/HomeView.vue'
import ReEncodeInspectionView from '@/views/ReEncodeInspectionView.vue'
import ReEncodePlanView from '@/views/ReEncodePlanView.vue'
import ReEncodeStatusView from '@/views/ReEncodeStatusView.vue'
import ReEncodeTitlesView from '@/views/ReEncodeTitlesView.vue'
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
      path: '/analysis/:libraryName',
      name: 'analysis-results',
      component: AnalysisResultsView,
    },
    {
      path: '/re-encode',
      name: 're-encode',
      component: ReEncodeView,
    },
    {
      path: '/re-encode/:libraryName',
      name: 're-encode-titles',
      component: ReEncodeTitlesView,
    },
    {
      path: '/re-encode/title/:titleId',
      name: 're-encode-inspection',
      component: ReEncodeInspectionView,
    },
    {
      path: '/re-encode/title/:titleId/plan',
      name: 're-encode-plan',
      component: ReEncodePlanView,
    },
    {
      path: '/re-encode/status',
      name: 're-encode-status',
      component: ReEncodeStatusView,
    },
  ],
})

export default router
