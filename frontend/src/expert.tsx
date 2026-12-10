import { lazy, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Activity, ArrowUpRight, Bell, BrainCircuit, CloudRain, FileText, FlaskConical, HeartPulse, History as HistoryIcon, LayoutDashboard, LogOut, Map, MapPin, Radio, Settings2, ShieldAlert, Waves } from 'lucide-react'
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate, useOutletContext } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { AiRiskSummary } from './ai-prediction'
import { call, formatTime, getToken, optional, useApi, useStream } from './api'
import { Card, RiskMap, State, Status, Timestamp } from './components'
import { alertLabels, LanguagePicker, useLocale } from './i18n'
import type { Alert, History, Overview, Station } from './types'

const Chart = lazy(() => import('./chart'))

export const navigation = [
  ['',LayoutDashboard,'Overview','Vue d’ensemble','نظرة عامة'],
  ['live',Activity,'Live Monitoring','Suivi en direct','المراقبة المباشرة'],
  ['map',Map,'Flood Risk Map','Carte des crues','خريطة المخاطر'],
  ['predictions',BrainCircuit,'AI Predictions','Prévisions IA','توقعات الذكاء الاصطناعي'],
  ['alerts',Bell,'Alerts and Events','Alertes et événements','التنبيهات والأحداث'],
  ['devices',Radio,'Device Health','État des appareils','حالة الأجهزة'],
  ['history',HistoryIcon,'Historical Data','Données historiques','البيانات التاريخية'],
  ['reports',FileText,'Reports','Rapports','التقارير'],
  ['settings',Settings2,'Settings','Paramètres','الإعدادات'],
  ['simulation',FlaskConical,'Simulation Lab','Laboratoire de simulation','مختبر المحاكاة']
] as const

export function Login() {
  const { t } = useLocale()
  const navigate = useNavigate()
  const login = useMutation({ mutationFn: (data:FormData) => call<{access_token:string}>('/auth/login','POST',Object.fromEntries(data)),
    onSuccess: data => { sessionStorage.setItem('trikna-token',data.access_token); navigate('/expert',{replace:true}) } })
  return <main className="login"><Link to="/"><img src="/logo-expert.png" alt="TRIKNA"/></Link><LanguagePicker/>
    <form className="public-form" onSubmit={(e:FormEvent<HTMLFormElement>) => { e.preventDefault(); login.mutate(new FormData(e.currentTarget)) }}>
      <h1>{t('Expert area','Espace expert','مساحة الخبراء')}</h1>
      <label>{t('Username','Identifiant','اسم المستخدم')}<input name="username" autoComplete="username" required/></label>
      <label>{t('Password','Mot de passe','كلمة المرور')}<input name="password" type="password" autoComplete="current-password" required/></label>
      <button className="primary" disabled={login.isPending}>{t('Sign in','Se connecter','تسجيل الدخول')}</button>
      <State error={login.error}/>
    </form>
  </main>
}

type ExpertContext = { station?: Station; stations: Station[]; connected: boolean; meters: boolean; setMeters: (m:boolean)=>void }
export const useExpert = () => useOutletContext<ExpertContext>()
export const stationPollingMs = 5000

export function ExpertLayout() {
  const { t } = useLocale()
  const location = useLocation()
  const client = useQueryClient()
  const token = getToken()
  const [sid,setSid] = useState(() => sessionStorage.getItem('trikna-station') || '')
  const [meters,setMeters] = useState(() => localStorage.getItem('trikna-meters') === 'true')
  useEffect(() => { localStorage.setItem('trikna-meters',String(meters)) }, [meters])
  const connected = useStream(true,!!token)
  const all = useApi<Station[]>('/stations',!!token,connected ? undefined : stationPollingMs)
  const me = useApi<{username:string}>('/auth/me',!!token)
  const system = useApi<{simulation_enabled:boolean}>('/health',!!token)
  if (!token) return <Navigate to="/expert/login" replace/>
  if (me.error) return <main className="login"><State error={me.error}/><Link className="primary" to="/expert/login" onClick={() => {sessionStorage.removeItem('trikna-token'); client.clear()}}>{t('Sign in again','Se reconnecter','أعد تسجيل الدخول')}</Link></main>
  const stations = all.data || []
  const station = stations.find(s => s.id===sid) || stations[0]
  const page = navigation.find(([path]) => location.pathname === '/expert' + (path ? '/'+path : '')) || navigation[0]
  return <div className="expert-shell">
    <aside className="sidebar"><Link className="side-logo" to="/"><img src="/logo-expert.png" alt="TRIKNA"/></Link>
      <span className="workspace-label">{t('WORKSPACE','ESPACE DE TRAVAIL','مساحة العمل')}</span>
      <nav>{navigation.filter(([path]) => path !== 'simulation' || system.data?.simulation_enabled).map(([path,Icon,en,fr,ar]) =>
        <NavLink key={path} end={!path} to={'/expert'+(path?'/'+path:'')}><Icon size={20}/><span>{t(en,fr,ar)}</span></NavLink>)}</nav>
      <Link className="signout" to="/" onClick={() => {sessionStorage.removeItem('trikna-token');client.clear()}}><LogOut size={18}/>{t('Sign out','Déconnexion','تسجيل الخروج')}</Link>
    </aside>
    <main className="expert-main">
      <header className="expert-header"><div><h1>{t(page[2],page[3],page[4])}</h1>
        <span className="subline">{station?.source === 'SIMULATED' ? t('Simulation · Tunisia','Simulation · Tunisie','محاكاة · تونس') : 'TRIKNA'} <span className={connected?'online':'dim'}>● {connected ? t('Live','En direct','مباشر') : t('Reconnecting','Reconnexion','إعادة الاتصال')}</span></span></div>
        <div className="header-actions"><select aria-label={t('Station','Station','المحطة')} value={station?.id || ''} onChange={e => {setSid(e.target.value);sessionStorage.setItem('trikna-station',e.target.value)}}>
          {stations.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select><LanguagePicker/></div>
      </header>
      <State loading={all.isPending} error={all.error} empty={all.data?.length===0}/>
      <Outlet key={station?.id} context={{station,stations,connected,meters,setMeters} satisfies ExpertContext}/>
    </main>
  </div>
}

const ranges:Record<string,number> = {'1h':1,'6h':6,'24h':24,'7d':168}
export function useChartHistory(id?: string, range = '1h') {
  const {connected} = useExpert()
  const [anchor,setAnchor] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setAnchor(Date.now()), 60000)
    return () => clearInterval(timer)
  },[])
  const start = new Date(anchor-ranges[range]*3600000).toISOString()
  return useApi<History>('/stations/'+id+'/history?limit=4000&start='+encodeURIComponent(start),!!id,
    connected ? undefined : stationPollingMs)
}

export function Kpi({ label,value,unit,sub,icon,tone='' }: {label:string;value:ReactNode;unit?:string;sub?:ReactNode;icon:ReactNode;tone?:string}) {
  return <article className="kpi"><div className="kpi-top"><span>{label}</span><span className={'metric-icon '+tone}>{icon}</span></div>
    <div className="kpi-value">{value}{unit && <small>{unit}</small>}</div><div className="kpi-sub">{sub}</div></article>
}

export function AlertRows({ alerts, action }: { alerts: Alert[]; action?: (a:Alert)=>ReactNode }) {
  const { t } = useLocale()
  return <>{alerts.length ? alerts.map(a => <div key={a.id} className={'list-row alert-row'+(a.type === 'predicted_flood' ? ' anticipated-alert' : '')}>
    <div>
      {a.type === 'predicted_flood' && <span className="ai-alert-label">{t('Anticipatory AI alert','Alerte anticipée IA','إنذار استباقي بالذكاء الاصطناعي')}</span>}
      {a.type === 'critical_threshold' && <span className="observed-alert-label">{t('Observed critical alert','Alerte critique observée','إنذار حرج مرصود')}</span>}
      <strong>{alertLabels[a.type] ? t(...alertLabels[a.type]) : a.description}</strong><small>{a.station_id} · {formatTime(a.timestamp)}</small>{a.resolved_at&&<small>{t('Resolved','Résolue','محلول')} · {formatTime(a.resolved_at)}</small>}</div>
    <div><Status risk={a.severity}/><small>{a.active ? t('Active','Active','نشط') : t('Resolved','Résolue','محلول')} · {a.acknowledged_by ? t('Acknowledged','Acquittée','تم الإقرار') : t('Unacknowledged','Non acquittée','لم يتم الإقرار')}</small></div>
    {action?.(a)}
  </div>) : <State empty/>}</>
}

export const water = (v:number|null|undefined, meters:boolean) => v == null ? '—' : (v/(meters?100:1)).toFixed(meters?3:1)
function useWaterTrend(rate: number | null | undefined) {
  const {t} = useLocale()
  if (rate == null) return t('Unavailable','Indisponible','غير متاح')
  if (rate > 0) return t('Rising','Montée','ارتفاع')
  if (rate < 0) return t('Falling','Baisse','انخفاض')
  return t('Stable','Stable','مستقر')
}

export function OverviewPage() {
  const { t } = useLocale()
  const {station,meters,connected} = useExpert()
  const [range,setRange] = useState('6h')
  const dash = useApi<Overview>('/dashboard/overview'+(station?'?station_id='+station.id:''),!!station,
    connected ? undefined : stationPollingMs)
  const history = useChartHistory(station?.id,range)
  const o = dash.data
  const rate = o?.station?.stale ? null : o?.station?.latest?.rise_rate_cm_per_min
  const trend = useWaterTrend(rate)
  if (!o) return <State loading={dash.isLoading} error={dash.error}/>
  const s = o.station
  const r = s?.latest
  const hardware = s?.source === 'HARDWARE'
  const unit = meters ? 'm' : 'cm'
  const level = hardware ? water(r?.water_level_filtered_cm,meters) : r?.sensor_valid ? water(r.water_level_cm,meters) : '—'
  const imputed = hardware && !s?.stale && r?.is_imputed
  return <>
    <div className="kpi-grid">
      <Kpi label={t('Monitored locations','Sites surveillés','المواقع المراقبة')} value={String(o.station_count).padStart(2,'0')} unit={t('crossings','passages','معابر')} sub={o.healthy+' '+t('healthy devices','appareils en bon état','أجهزة سليمة')} icon={<MapPin size={19}/>}/>
      <Kpi label={hardware ? t('Filtered water level','Niveau d’eau filtré','مستوى المياه المصفّى') : t('Current water level','Niveau d’eau actuel','مستوى المياه الحالي')} value={s?.stale ? '—' : level} unit={level === '—' || s?.stale ? undefined : unit}
        sub={s?.stale ? t('Stale observation','Mesure périmée','قياس قديم') : imputed ? t('Imputed value','Valeur imputée','قيمة مُقدّرة') : optional(r?.rise_rate_cm_per_min,' cm/min')} icon={<Waves size={19}/>} tone="blue"/>
      <Kpi label={t('Flood risk level','Risque d’inondation','خطر الفيضان')} value={<Status risk={s?.risk||'UNKNOWN'}/>} sub={t('Observed · rule based','Observé · règles','مرصود · قائم على القواعد')} icon={<ShieldAlert size={19}/>} tone="amber"/>
      {hardware ? <Kpi label={t('Filtered change rate','Vitesse de variation filtrée','سرعة التغير المصفّاة')} value={optional(rate)} unit={rate == null ? undefined : 'cm/min'} sub={trend} icon={<Activity size={19}/>} tone="blue"/> :
      <Kpi label={t('Recent rainfall','Pluie récente','الأمطار الأخيرة')} value={optional(o.rainfall_mm)} unit="mm" sub={t('Last 6 hours','6 dernières heures','آخر ٦ ساعات')} icon={<CloudRain size={19}/>} tone="blue"/>}
      <Kpi label={t('Active alerts','Alertes actives','التنبيهات النشطة')} value={String(o.active_alerts).padStart(2,'0')} sub={o.critical_alerts+' '+t('critical','critiques','حرجة')+' · '+o.unacknowledged+' '+t('unacknowledged','non acquittées','لم يتم إقرارها')} icon={<Bell size={19}/>} tone="red"/>
      <Kpi label={t('System health','Santé du système','صحة النظام')} value={optional(o.health_percent)} unit="%" sub={o.healthy+' / '+o.station_count+' '+t('healthy stations','stations opérationnelles','محطات سليمة')} icon={<HeartPulse size={19}/>}/>
    </div>
    {s && hardware && <AiRiskSummary station={s} polling={connected ? undefined : stationPollingMs}/>}
    {s && hardware && <Card title={t('Station communication','Communication de la station','اتصال المحطة')}>
      <CommunicationDetails station={s}/>
    </Card>}
    {hardware && !r && <State empty/>}
    <div className="overview-grid"><Card title={t('Water level monitoring','Suivi du niveau d’eau','مراقبة مستوى المياه')} detail={s?.name+' · '+s?.id}
      action={<div className="segmented">{Object.keys(ranges).map(v => <button key={v} aria-pressed={range===v} onClick={()=>setRange(v)}>{v}</button>)}</div>}>
      <div className="chart-summary"><strong>{level} <small>{unit}</small></strong><span>{s?.stale ? t('Stale','Périmée','قديم') : imputed ? t('Imputed value','Valeur imputée','قيمة مُقدّرة') : optional(r?.rise_rate_cm_per_min,' cm/min')}</span><Timestamp value={s?.last_update}/></div>
      <State loading={history.isLoading} error={history.error}/>
      {history.data && history.data.total > history.data.items.length &&
        <small>{t('Showing the latest 4,000 acquisitions in this period.','Affichage des 4 000 dernières acquisitions de cette période.','عرض آخر ٤٠٠٠ قراءة في هذه الفترة.')}</small>}
      {history.data && <Chart rows={history.data.items} metric={hardware ? 'water_level_filtered_cm' : 'water_level_cm'} settings={s?.settings} meters={meters}/>}
    </Card><Card title={t('Flood risk map','Carte des crues','خريطة مخاطر الفيضانات')} detail={t('Monitoring network across Tunisia','Réseau de surveillance en Tunisie','شبكة المراقبة في تونس')} action={<Link to="/expert/map" aria-label="Map"><ArrowUpRight size={19}/></Link>} className="map-card">
      {hardware && !o.stations.some(site => site.latitude != null && site.longitude != null) ? <State empty/> : <RiskMap stations={o.stations}/>}
    </Card></div>
    <Card title={t('Recent alerts and events','Alertes et événements récents','التنبيهات والأحداث الأخيرة')}><AlertRows alerts={o.recent_alerts}/></Card>
  </>
}

function CommunicationDetails({ station }: {station:Station}) {
  const {t} = useLocale()
  const state = station.communication_state ?? (station.stale || !station.latest ? 'DISCONNECTED' : 'UNKNOWN')
  const [label, detail] = {
    WIFI_DIRECT: [
      t('Direct Wi-Fi','Wi-Fi direct','واي فاي مباشر'),
      t('Station A → Wi-Fi → Backend','Station A → Wi-Fi → Backend','المحطة A ← واي فاي ← الخادم'),
    ],
    LORA_RELAY: [
      t('LoRa fallback','LoRa de secours','اتصال LoRa الاحتياطي'),
      t('Station A → LoRa → Station B → Wi-Fi → Backend','Station A → LoRa → Station B → Wi-Fi → Backend','المحطة A ← LoRa ← المحطة B ← واي فاي ← الخادم'),
    ],
    DISCONNECTED: [
      t('Disconnected','Déconnecté','غير متصل'),
      t('No recent acquisition','Aucune acquisition récente','لا توجد قراءة حديثة'),
    ],
    UNKNOWN: [
      t('Unknown','Inconnu','غير معروف'),
      t('Communication mode not reported','Mode de communication non renseigné','لم يُبلّغ عن وضع الاتصال'),
    ],
  }[state]
  const {rssi_dbm, snr_db} = station.latest ?? {}
  return <dl className="details">
    <div><dt>{t('Communication path','Chemin de communication','مسار الاتصال')}</dt><dd><strong>{label}</strong><br/>{detail}</dd></div>
    <div><dt>{t('Last acquisition','Dernière acquisition','آخر قراءة')}</dt><dd>{formatTime(station.last_update)}</dd></div>
    {rssi_dbm != null && <div><dt>RSSI</dt><dd>{optional(rssi_dbm,' dBm')}</dd></div>}
    {snr_db != null && <div><dt>SNR</dt><dd>{optional(snr_db,' dB')}</dd></div>}
  </dl>
}

export function TelemetryValues({ s, meters }: {s:Station;meters:boolean}) {
  const { t } = useLocale()
  const r = s.latest
  const hardware = s.source === 'HARDWARE'
  const rate = hardware && s.stale ? null : r?.rise_rate_cm_per_min
  const trend = useWaterTrend(rate)
  const hardwareData: [string, ReactNode][] = [
    ['ESP32',s.health],
    ['HC-SR04',r ? (r.sensor_valid ? t('Valid','Valide','صالح') : r.fault_code || t('Invalid','Invalide','غير صالح')) : '—'],
    [t('Ultrasonic distance','Distance ultrasonique','مسافة الموجات فوق الصوتية'),optional(r?.distance_cm,' cm')],
    [t('Filtered water level','Niveau d’eau filtré','مستوى المياه المصفّى'),r?.water_level_filtered_cm == null ? '—' : <>
      {water(r.water_level_filtered_cm,meters)} {meters?'m':'cm'}
      {r.is_imputed && <small> · {t('Imputed value','Valeur imputée','قيمة مُقدّرة')}</small>}</>],
    [t('Red LED command','Commande LED rouge','أمر المصباح الأحمر'),r?.red_led_active == null ? '—' : r.red_led_active ? t('On','Activée','مفعّل') : t('Off','Désactivée','متوقف')],
    [t('Buzzer command','Commande du buzzer','أمر الجرس'),r?.local_alert_active == null ? '—' : <>{r.local_alert_active ? t('On','Activée','مفعّل') : t('Off','Désactivée','متوقف')}
      <br/><small>{t('Reported command · no physical feedback','Commande déclarée · sans retour physique','أمر مُبلّغ عنه · دون تحقق فعلي')}</small></>],
    [t('Measurement received by API','Mesure reçue par l’API','استلام القياس'),formatTime(r?.received_at)]
  ]
  const data = [
    [hardware ? t('Raw water level','Niveau d’eau brut','مستوى المياه الخام') : t('Water level','Niveau d’eau','مستوى المياه'),r?.sensor_valid ? water(r.water_level_cm,meters)+' '+(meters?'m':'cm'):'—'],
    [hardware ? t('Filtered change rate','Vitesse de variation filtrée','سرعة التغير المصفّاة') : t('Water-level change rate','Vitesse de variation du niveau','سرعة تغير المستوى'),rate == null
      ? '—' : hardware ? optional(rate,' cm/min')+' · '+trend : optional(rate,' cm/min')],
    ...(!hardware ? [[t('Flow','Débit','التدفق'),optional(r?.flow_rate_l_min,' L/min')]] : []),
    ...(!hardware ? [[t('Rainfall','Pluie','الأمطار'),optional(r?.rainfall_mm,' mm')]] : []),
    [t('Sensor validity','Validité du capteur','صلاحية المستشعر'),r ? (r.sensor_valid ? t('Valid','Valide','صالح') : t('Invalid','Invalide','غير صالح')):'—'],
    ...(!hardware ? [[t('Battery','Batterie','البطارية'),optional(r?.battery_percent,' %')+' / '+optional(r?.battery_voltage_v,' V')]] : []),
    ...(!hardware || r?.mains_available != null ? [[t('Supply','Alimentation','التغذية'),optional(r?.power_source)]] : []),
    ...(!hardware ? [
      ['LoRa',s.health==='OFFLINE'?t('Offline','Hors ligne','غير متصل'):r?.lora_connected ? t('Connected','Connecté','متصل'):'—'],
      ['RSSI / SNR',optional(r?.rssi_dbm,' dBm')+' / '+optional(r?.snr_db,' dB')],
      [t('Heartbeat','Dernier signal','آخر نبضة'),formatTime(s.last_update)],
    ] : []),
    [t('Local warning','Alerte locale','التحذير المحلي'),optional(r?.local_alert_state)],
    [t('Firmware','Firmware','البرنامج الثابت'),optional(r?.firmware_version)],
    ...(hardware ? hardwareData : [])
  ]
  return <><div className="list-row"><span>{hardware && <span>{t('Observed risk','Risque observé','الخطر المرصود')}</span>} <Status risk={s.risk}/></span><strong>{s.health}</strong>{s.stale&&<span className="warning-text">{t('Stale observation','Observation périmée','قياس قديم')}</span>}</div>
    {hardware && <CommunicationDetails station={s}/>}
    <dl className="details">{data.map(([key,value])=><div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl></>
}

export function LivePage() {
  const { t } = useLocale()
  const {station,meters,connected} = useExpert()
  const history = useChartHistory(station?.id)
  if (!station) return null
  return <><Card title={station.name} detail={station.id}><TelemetryValues s={station} meters={meters}/></Card>
    {station.source === 'HARDWARE' && <AiRiskSummary station={station} polling={connected ? undefined : stationPollingMs}/>}
    {!connected && <p className="state">{t('Live connection unavailable. Retrying…','Connexion directe indisponible. Nouvelle tentative…','الاتصال المباشر غير متاح. جارٍ إعادة المحاولة…')}</p>}
    <Card title={t('Live water level','Niveau en direct','مستوى المياه المباشر')}><State loading={history.isLoading} error={history.error}/>{history.data&&<Chart rows={history.data.items} metric={station.source === 'HARDWARE' ? 'water_level_filtered_cm' : 'water_level_cm'} settings={station.settings} meters={meters}/>}</Card>
    {station.source !== 'HARDWARE' && <Card title={t('Water flow','Débit','تدفق المياه')}>{history.data&&<Chart rows={history.data.items} metric="flow_rate_l_min"/>}</Card>}</>
}

export function MapPage() {
  const {t} = useLocale()
  const {stations} = useExpert()
  return <Card title={t('Crossing conditions','État des passages','حالة المعابر')} className="map-card">
    {stations.some(s=>s.latitude != null && s.longitude != null) ? <RiskMap stations={stations} full/> : <State empty/>}
  </Card>
}
