import { Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ExpertLayout, LivePage, Login, MapPage, OverviewPage } from './expert'
import { AlertsPage, DevicesPage, HistoryPage, PredictionPage, ReportsPage, SettingsPage, SimulationPage } from './operations'
import { Home, PublicLayout, PublicMap, ReportDanger } from './public'
import { LanguageProvider } from './i18n'
import { State } from './components'
import './styles.css'

const client = new QueryClient({defaultOptions:{queries:{staleTime:15000, refetchOnWindowFocus:true}}})
createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={client}><LanguageProvider><BrowserRouter><Routes>
    <Route element={<PublicLayout/>}>
      <Route index element={<Home/>}/><Route path="map" element={<PublicMap/>}/><Route path="report" element={<ReportDanger/>}/>
    </Route>
    <Route path="expert/login" element={<Login/>}/>
    <Route path="expert" element={<Suspense fallback={<State loading/>}><ExpertLayout/></Suspense>}>
      <Route index element={<OverviewPage/>}/><Route path="live" element={<LivePage/>}/><Route path="map" element={<MapPage/>}/>
      <Route path="predictions" element={<PredictionPage/>}/><Route path="alerts" element={<AlertsPage/>}/><Route path="devices" element={<DevicesPage/>}/>
      <Route path="history" element={<HistoryPage/>}/><Route path="reports" element={<ReportsPage/>}/><Route path="settings" element={<SettingsPage/>}/>
      <Route path="simulation" element={<SimulationPage/>}/>
    </Route>
    <Route path="*" element={<Navigate to="/" replace/>}/>
  </Routes></BrowserRouter></LanguageProvider></QueryClientProvider>
)
