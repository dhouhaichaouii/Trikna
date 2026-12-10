import { lazy, useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, Navigate } from 'react-router-dom'
import { HardwarePredictionPage } from './ai-prediction'
import { call, download, formatTime, optional, useApi } from './api'
import { Card, metrics, State, type Metric } from './components'
import { AlertRows, stationPollingMs, TelemetryValues, useChartHistory, useExpert, water } from './expert'
import { LanguagePicker, useLocale } from './i18n'
import { categories } from './public'
import type { Alert, CitizenReport, History, Prediction, Report, Settings, Simulation, Station } from './types'

const Chart = lazy(() => import('./chart'))

function useAction<T>(path:string, method = 'POST') {
  const client = useQueryClient()
  return useMutation({mutationFn:(data?:unknown)=>call<T>(path,method,data),onSuccess:()=>client.invalidateQueries()})
}

function DateFilters({ start,end,onStart,onEnd }: {start:string;end:string;onStart:(s:string)=>void;onEnd:(s:string)=>void}) {
  const {t} = useLocale()
  return <><label>{t('From','Du','من')}<input type="date" value={start} onChange={e=>onStart(e.target.value)}/></label>
    <label>{t('Through','Au','إلى')}<input type="date" value={end} onChange={e=>onEnd(e.target.value)}/></label></>
}
function dates(start:string,end:string) {
  const params = new URLSearchParams()
  if (start) params.set('start', new Date(start+'T00:00:00').toISOString())
  if (end) params.set('end',new Date(end+'T23:59:59.999').toISOString())
  return params
}

export function PredictionPage() {
  const {station,connected} = useExpert()
  if (!station) return null
  return station.source === 'HARDWARE' || station.classifier_enabled
    ? <HardwarePredictionPage station={station} polling={connected ? undefined : stationPollingMs}/>
    : <SimulationPredictionPage/>
}

function SimulationPredictionPage() {
  const {t} = useLocale()
  const {station,meters} = useExpert()
  const base = '/stations/'+station?.id+'/predictions'
  const prediction = useApi<Prediction|null>(base,!!station)
  const history = useChartHistory(station?.id)
  const run = useAction<Prediction>(base+'/run')
  const [mode,setMode] = useState(''), [unit,setUnit] = useState('seconds'), [horizons,setHorizons] = useState('30,60,120')
  function submit(e:FormEvent) {
    e.preventDefault()
    run.mutate({ mode:mode==='persistence'||mode==='trend' ? 'BASELINE' : mode||null,baseline:mode==='persistence'?'persistence':'trend',
      horizons:horizons.trim()?horizons.split(',').map(v=>Number(v.trim())):null,unit })
  }
  const p = prediction.data
  return <><Card title={t('Forecast configuration','Configuration des prévisions','إعدادات التوقع')}>
    <form className="filters" onSubmit={submit}>
      <label>{t('Model','Modèle','النموذج')}<select value={mode} onChange={e=>setMode(e.target.value)}><option value="">{t('Server default','Défaut serveur','افتراضي الخادم')}</option>
        <option>MOCK</option><option value="persistence">BASELINE · Persistence</option><option value="trend">BASELINE · Trend</option><option>REAL_MODEL</option></select></label>
      <label>{t('Horizons','Horizons','الآفاق')}<input value={horizons} pattern="[0-9]+(, *[0-9]+)*" onChange={e=>setHorizons(e.target.value)}/></label>
      <label>{t('Time unit','Unité de temps','وحدة الزمن')}<select value={unit} onChange={e=>{setUnit(e.target.value);setHorizons(e.target.value==='hours'?'1,2,3':e.target.value==='minutes'?'1,2,5':'30,60,120')}}>
        <option value="seconds">{t('Seconds','Secondes','ثوانٍ')}</option><option value="minutes">{t('Minutes','Minutes','دقائق')}</option><option value="hours">{t('Hours','Heures','ساعات')}</option>
      </select></label>
      <button className="primary" disabled={!station||run.isPending}>{t('Generate forecast','Générer une prévision','إنشاء توقع')}</button>
    </form><State error={run.error||prediction.error}/>
  </Card><Card title={t('Observed and predicted water level','Niveau observé et prévu','المنسوب المرصود والمتوقع')}>
    <p>{t('Latest measurement','Dernière mesure','آخر قياس')} · {station?.latest?.sensor_valid ? water(station.latest.water_level_cm,meters)+' '+(meters?'m':'cm') : '—'} · {formatTime(station?.last_update)} {station?.stale ? t('· stale','· périmée','· قديم'):''}</p>
    {history.data&&<Chart rows={history.data.items} forecast={p?.points} settings={station?.settings} meters={meters}/>}
    <State loading={prediction.isLoading} empty={!prediction.isPending && !p}/>
    {p&&<><div className="list-row"><strong>{p.source} · {p.model_name} {p.model_version}</strong><span>{formatTime(p.generated_at)}</span><span>{p.data_quality}</span></div>
    {p.reason&&<p className="state">{p.reason}</p>}
    {p.weather_assumptions&&<p>{t('Weather inputs: fixed demo assumptions','Entrées météo : hypothèses fixes de démonstration','مدخلات الطقس: افتراضات تجريبية ثابتة')} · {p.weather_assumptions.source}</p>}
    {p.probability_points?.map(point=><div className="list-row" key={point.target_timestamp}>
      <span>{t('Threshold crossing probability','Probabilité de dépassement du seuil','احتمال تجاوز العتبة')} · {point.event_threshold_cm} cm</span>
      <span>{point.horizon} {point.unit}</span><strong>{(100*point.crossing_probability).toFixed(1)}%</strong>
    </div>)}
    {p.points.map(point=><div className="list-row" key={point.target_timestamp}><span>{point.horizon} {point.unit}</span><span>{formatTime(point.target_timestamp)}</span><strong>{water(point.water_level_cm,meters)} {meters?'m':'cm'}</strong><span>{point.threshold||'—'}</span></div>)}
    {!p.probability_points?.length && <p>{t('Estimated warning lead time','Délai estimé avant alerte','مهلة التحذير المقدرة')} · {optional(p.lead_time_seconds,' s')}</p>}</>}
  </Card></>
}

export function AlertsPage() {
  const {t} = useLocale()
  const {stations,connected} = useExpert()
  const [station,setStation] = useState(''), [severity,setSeverity] = useState(''), [status,setStatus] = useState('')
  const [start,setStart] = useState(''), [end,setEnd] = useState('')
  const p = dates(start,end)
  if(station) p.set('station_id',station)
  if(severity) p.set('severity',severity)
  if(status) p.set('status',status)
  const polling = connected ? undefined : stationPollingMs
  const alerts = useApi<Alert[]>('/alerts?'+p,true,polling)
  const reports = useApi<CitizenReport[]>('/citizen-reports',true,stationPollingMs)
  const client = useQueryClient()
  const action = useMutation({mutationFn:({path,method,body}:{path:string;method:string;body?:unknown})=>call(path,method,body),
    onSuccess:()=>client.invalidateQueries()})
  const photo = useMutation({mutationFn:(id:number)=>download('/citizen-reports/'+id+'/photo','report-'+id+'.jpg')})
  return <><Card title={t('Station alerts','Alertes des stations','تنبيهات المحطات')}>
    <div className="filters">
      <label>{t('Station','Station','المحطة')}<select value={station} onChange={e=>setStation(e.target.value)}><option value="">{t('All','Toutes','الكل')}</option>{stations.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
      <label>{t('Severity','Gravité','الخطورة')}<select value={severity} onChange={e=>setSeverity(e.target.value)}><option value="">{t('All','Toutes','الكل')}</option>{['MODERATE','HIGH','CRITICAL','NORMAL'].map(v=><option key={v}>{v}</option>)}</select></label>
      <label>{t('Status','État','الحالة')}<select value={status} onChange={e=>setStatus(e.target.value)}><option value="">{t('All','Tous','الكل')}</option>{['active','resolved','acknowledged','unacknowledged'].map(v=><option key={v}>{v}</option>)}</select></label>
      <DateFilters start={start} end={end} onStart={setStart} onEnd={setEnd}/>
    </div><State loading={alerts.isPending} error={alerts.error||action.error}/>
    {alerts.data&&<AlertRows alerts={alerts.data} action={a=>!a.acknowledged_by&&<button className="secondary" disabled={action.isPending} onClick={()=>action.mutate({path:'/alerts/'+a.id+'/acknowledge',method:'POST'})}>{t('Acknowledge','Acquitter','إقرار')}</button>}/>}
  </Card><Card title={t('Citizen reports','Signalements citoyens','بلاغات المواطنين')}>
    <State loading={reports.isPending} empty={reports.data?.length===0} error={reports.error||photo.error}/>
    {reports.data?.map(r=><div className="list-row" key={r.id}><div><strong>#{r.id} {r.location} · {t(...categories[r.category as keyof typeof categories])}</strong><small>{r.description}</small><small>{r.source} · {formatTime(r.timestamp)}</small></div>
      {r.has_photo&&<button className="secondary" onClick={()=>photo.mutate(r.id)}>{t('Photo','Photo','صورة')}</button>}
      <select aria-label={t('Report status','État du signalement','حالة البلاغ')} value={r.status} disabled={action.isPending} onChange={e=>action.mutate({path:'/citizen-reports/'+r.id+'/status',method:'PATCH',body:{status:e.target.value}})}>
        <option value="pending">{t('Pending','En attente','قيد المراجعة')}</option><option value="verified">{t('Verified','Vérifié','مؤكد')}</option><option value="rejected">{t('Rejected','Rejeté','مرفوض')}</option>
      </select>
    </div>)}
  </Card></>
}

export function DevicesPage() {
  const {t} = useLocale()
  const {station,meters,connected} = useExpert()
  const health = useApi<Station>('/stations/'+station?.id+'/health',!!station,connected ? undefined : stationPollingMs)
  const s = health.data
  return <><State loading={health.isLoading} error={health.error}/>
    {s&&<><Card title={s.name}><TelemetryValues s={s} meters={meters} loraUnavailable={health.isError}/></Card>
    <Card title={t('Fault and restart history','Historique des pannes et redémarrages','سجل الأعطال وإعادة التشغيل')}>
      <State empty={!s.events?.length}/>{s.events?.map(e=><div className="list-row" key={e.id}><strong>{e.type}</strong><span>{formatTime(e.timestamp)}</span></div>)}
    </Card><Card title={t('Maintenance records','Historique de maintenance','سجلات الصيانة')}>
      <State empty={!s.maintenance?.length}/>{s.maintenance?.map(e=><div className="list-row" key={e.id}><strong>{e.description}</strong><span>{formatTime(e.timestamp)}</span></div>)}
    </Card></>}</>
}

export function HistoryPage() {
  const {t} = useLocale()
  const {station,meters,connected} = useExpert()
  const hardware = station?.source === 'HARDWARE'
  const [start,setStart] = useState(''), [end,setEnd] = useState(''), [page,setPage] = useState(0), [metric,setMetric] = useState<Metric>(hardware ? 'water_level_filtered_cm' : 'water_level_cm')
  const params = dates(start,end)
  const filters = params.toString()
  const path = '/stations/'+station?.id+'/history?'+filters
  const polling = connected ? undefined : stationPollingMs
  const rows = useApi<History>(path+'&limit=25&offset='+page*25,!!station,polling)
  const chart = useApi<History>(path+'&limit=4000',!!station,polling)
  const csv = useMutation({mutationFn:()=>download('/reports/export?station_id='+station?.id+'&'+filters,'telemetry.csv')})
  const levelMetric = metric === 'water_level_cm' || metric === 'water_level_filtered_cm'
  const shownUnit = levelMetric && meters ? 'm' : metrics[metric][3]
  return <Card title={t('Stored telemetry','Télémétrie enregistrée','القياسات المخزنة')}>
    <div className="filters">
      <DateFilters start={start} end={end} onStart={s=>{setStart(s);setPage(0)}} onEnd={s=>{setEnd(s);setPage(0)}}/>
      <label>{t('Measurement','Mesure','القياس')}<select value={metric} onChange={e=>setMetric(e.target.value as Metric)}>{Object.entries(metrics).filter(([k])=>hardware ? ['water_level_cm','water_level_filtered_cm','rise_rate_cm_per_min'].includes(k) : k !== 'water_level_filtered_cm').map(([k,[en,fr,ar]])=><option value={k} key={k}>{hardware && k === 'water_level_cm' ? t('Raw water level','Niveau d’eau brut','مستوى المياه الخام') : hardware && k === 'rise_rate_cm_per_min' ? t('Filtered change rate','Vitesse de variation filtrée','سرعة التغير المصفّاة') : t(en,fr,ar)}</option>)}</select></label>
      <button className="secondary" disabled={!station||csv.isPending} onClick={()=>csv.mutate()}>CSV</button>
    </div><State loading={rows.isLoading} error={rows.error||chart.error||csv.error}/>
    {chart.data && chart.data.total > chart.data.items.length &&
      <small>{t('Chart limited to the latest 4,000 acquisitions.','Graphique limité aux 4 000 dernières acquisitions.','يقتصر الرسم على آخر ٤٠٠٠ قراءة.')}</small>}
    {chart.data&&<Chart rows={chart.data.items} metric={metric} meters={meters} settings={station?.settings}/>}
    {rows.data&&<><div className="table-wrap"><table><thead><tr><th>{t('Measurement time','Heure de mesure','وقت القياس')}</th><th>{t('Value','Valeur','القيمة')} ({shownUnit})</th><th>{t('Sensor quality','Qualité capteur','جودة المستشعر')}</th><th>{t('Source','Source','المصدر')}</th></tr></thead>
    <tbody>{rows.data.items.map(r=><tr key={r.message_id}><td>{formatTime(r.timestamp)}</td><td>
      {levelMetric ? water(metric === 'water_level_cm' && !r.sensor_valid ? null : r[metric],meters) : optional(r[metric])}
      {metric === 'water_level_filtered_cm' && r.is_imputed && <small> · {t('Imputed','Imputé','مُقدّر')}</small>}
    </td><td>{r.fault_code || (r.sensor_valid?t('Valid','Valide','صالح'):t('Invalid','Invalide','غير صالح'))}</td><td>{r.source}</td></tr>)}</tbody></table></div>
    <div className="pager"><button className="secondary" disabled={!page} onClick={()=>setPage(page-1)}>{t('Previous','Précédent','السابق')}</button>
      <span>{rows.data.total ? page*25+1 : 0}–{Math.min((page+1)*25,rows.data.total)} / {rows.data.total}</span>
      <button className="secondary" disabled={(page+1)*25>=rows.data.total} onClick={()=>setPage(page+1)}>{t('Next','Suivant','التالي')}</button></div></>}
  </Card>
}

export function ReportsPage() {
  const {t} = useLocale()
  const {station,meters,connected} = useExpert()
  const [start,setStart] = useState(''), [end,setEnd] = useState('')
  const filters = 'station_id='+station?.id+'&'+dates(start,end)
  const query = useApi<Report>('/reports/summary?'+filters,!!station,connected ? undefined : stationPollingMs)
  const csv = useMutation({mutationFn:()=>download('/reports/export?kind=report&'+filters,'station-report.csv')})
  const r = query.data
  return <Card title={t('Station report','Rapport de station','تقرير المحطة')} detail={station?.name}>
    <div className="filters no-print"><DateFilters start={start} end={end} onStart={setStart} onEnd={setEnd}/>
      <button className="secondary" disabled={!r} onClick={()=>csv.mutate()}>CSV</button>
      <button className="secondary" disabled={!r} onClick={()=>window.print()}>{t('Print','Imprimer','طباعة')}</button>
    </div><State loading={query.isLoading} error={query.error||csv.error}/>
    {r&&<><dl className="details">
      <div><dt>{r.source === 'HARDWARE' ? t('Maximum raw level','Niveau brut maximal','أقصى مستوى خام') : t('Maximum water level','Niveau maximal','أعلى مستوى مياه')}</dt><dd>{r.maximum_cm == null ? '—' : water(r.maximum_cm,meters)+' '+(meters?'m':'cm')}</dd></div>
      {r.source === 'HARDWARE' && <>
        <div><dt>{t('Maximum filtered level','Niveau filtré maximal','أقصى مستوى مصفّى')}</dt><dd>{r.maximum_filtered_cm == null ? '—' : water(r.maximum_filtered_cm,meters)+' '+(meters?'m':'cm')}</dd></div>
        <div><dt>{t('Maximum filtered change rate','Vitesse de variation filtrée maximale','أقصى سرعة تغير مصفّاة')}</dt><dd>{optional(r.maximum_rise_rate_cm_per_min,' cm/min')}</dd></div>
      </>}
      <div><dt>{t('Valid sample share','Part de mesures valides','نسبة العينات الصالحة')}</dt><dd>{optional(r.availability,'%')}</dd></div>
      <div><dt>{t('Invalid measurements','Mesures invalides','قياسات غير صالحة')}</dt><dd>{r.invalid} / {r.count}</dd></div>
      <div><dt>{t('Communication interruptions','Interruptions de communication','انقطاعات الاتصال')}</dt><dd>{r.communication_interruptions}</dd></div>
      <div><dt>{t('Source','Source','المصدر')}</dt><dd>{r.source}</dd></div></dl>
    <Chart rows={r.levels} metric={r.source === 'HARDWARE' ? 'water_level_filtered_cm' : 'water_level_cm'} settings={station?.settings} meters={meters}/>
    <h2>{t('Recorded alerts','Alertes enregistrées','التنبيهات المسجلة')}</h2><AlertRows alerts={r.alerts}/>
    <h2>{t('Maintenance','Maintenance','الصيانة')}</h2><State empty={!r.maintenance.length}/>{r.maintenance.map(m=><div className="list-row" key={m.id}>{m.description}<span>{formatTime(m.timestamp)}</span></div>)}</>}
  </Card>
}

export function SettingsPage() {
  const {t} = useLocale()
  const {station,meters,setMeters} = useExpert()
  return <><Card title={t('Dashboard preferences','Préférences du tableau de bord','تفضيلات اللوحة')}>
    <div className="filters"><label>{t('Water-level unit','Unité du niveau d’eau','وحدة مستوى المياه')}<select value={meters?'m':'cm'} onChange={e=>setMeters(e.target.value==='m')}><option>cm</option><option>m</option></select></label><LanguagePicker/></div>
    <div className="list-row"><Link to="/expert/predictions">{t('AI forecasts','Prévisions IA','توقعات الذكاء الاصطناعي')}</Link>{station?.source==='SIMULATED'&&<Link to="/expert/simulation">{t('Demo configuration','Configuration démo','إعدادات المحاكاة')}</Link>}</div>
  </Card>{station&&<StationForm key={station.id+JSON.stringify(station.settings)} station={station}/>}</>
}

function StationForm({station}:{station:Station}) {
  const {t} = useLocale()
  const save = useAction<Settings>('/stations/'+station.id+'/settings','PATCH')
  const [settings,setSettings] = useState(station.settings)
  const fixedTimeout = station.source === 'HARDWARE' && station.id === 'TRIKNA-LAB'
  const maxLevel = station.max_water_level_cm ?? station.tank_height_cm
  const labels = [
    ['warning',t('Warning threshold (cm)','Seuil de vigilance (cm)','عتبة التحذير (سم)'),.01,maxLevel ?? 3000,.01],
    ['critical',t('Critical threshold (cm)','Seuil critique (cm)','العتبة الحرجة (سم)'),.01,maxLevel ?? 3000,.01],
    ['stale_seconds',t('Stale-data timeout (s)','Délai de péremption (s)','مهلة تقادم البيانات (ث)'),5,86400,1],
    ['sampling_seconds',t('Sampling interval (s)','Intervalle de mesure (s)','فاصل القياس (ث)'),.25,3600,.25],
  ] as const
  return <Card title={station.name} detail={station.region+' · '+station.id}>
    {station.hardware_profile && <p>{station.hardware_profile}{maxLevel != null &&
      <> · {t('Maximum measurable level','Niveau maximal mesurable','أقصى مستوى قابل للقياس')} {maxLevel} cm</>}</p>}
    <p>{station.source === 'HARDWARE' ? t('Dashboard settings only. Apply calibration, sampling and thresholds separately in the ESP32 firmware.',
      'Réglages du tableau de bord. Appliquez séparément l’étalonnage, l’échantillonnage et les seuils au firmware ESP32.',
      'إعدادات اللوحة فقط. اضبط المعايرة وأخذ العينات والعتبات في برنامج ESP32 بشكل مستقل.') :
      t('Demonstration thresholds apply to server-side risk evaluation.','Les seuils de démonstration s’appliquent à l’évaluation côté serveur.','تطبق العتبات التجريبية على تقييم المخاطر في الخادم.')}</p>
    <form className="filters" onSubmit={e=>{e.preventDefault();save.mutate(settings)}}>
      {labels.map(([key,label,min,max,step])=><label key={key}>{label}<input type="number" required min={min} max={max} step={step} value={settings[key]} readOnly={key === 'stale_seconds' && fixedTimeout} onChange={e=>setSettings({...settings,[key]:Number(e.target.value)})}/></label>)}
      {station.source === 'HARDWARE' && <label>{t('Calibrated reference distance (cm)','Distance de référence étalonnée (cm)','المسافة المرجعية المعايرة (سم)')}
        <input type="number" required min=".01" max="3000" step=".01" value={settings.reference_distance_cm ?? ''} onChange={e=>setSettings({...settings,reference_distance_cm:Number(e.target.value)})}/>
      </label>}
      <button className="primary" disabled={save.isPending}>{t('Save','Enregistrer','حفظ')}</button>
    </form><State error={save.error}/>{save.isSuccess&&<p role="status">{t('Saved','Enregistré','تم الحفظ')}</p>}
  </Card>
}

export function SimulationPage() {
  const system = useApi<{simulation_enabled:boolean}>('/health')
  if (!system.data) return <State loading={system.isPending} error={system.error}/>
  return system.data.simulation_enabled ? <SimulationLab/> : <Navigate to="/expert" replace/>
}

function SimulationLab() {
  const {t} = useLocale()
  const {station} = useExpert()
  const client = useQueryClient()
  const simulation = useApi<Simulation>('/simulation/status',true,1200)
  const scenarios = useApi<Record<string,string>>('/simulation/scenarios')
  const action = useMutation({mutationFn:({kind,body}:{kind:string;body?:unknown})=>call<Simulation>('/simulation/'+kind,'POST',body),
    onSuccess:data=>client.setQueryData(['/simulation/status'],data)})
  const [level,setLevel] = useState(5), [flow,setFlow] = useState(1)
  const state = simulation.data, v = state?.virtual
  const translations: Record<string,[string,string]> = {
    normal:['Niveau stable','مستوى مستقر'], slow_rise:['Montée lente','ارتفاع بطيء'], rapid_flood:['Crue rapide','فيضان سريع'],
    critical:['Crue critique','فيضان حرج'], recession:['Décrue','انحسار المياه'], sensor_disconnected:['Capteur déconnecté','مستشعر مفصول'],
    frozen:['Mesures figées','قراءات ثابتة'], invalid:['Mesures invalides','قراءات غير صالحة'], lora_loss:['Perte de LoRa','انقطاع LoRa'],
    lora_restored:['LoRa rétabli','استعادة LoRa'], low_battery:['Batterie faible','بطارية منخفضة'], power_loss:['Coupure secteur','انقطاع التغذية'],
    restart:['Redémarrage du firmware','إعادة تشغيل البرنامج الثابت'], prediction_unavailable:['Service de prévision indisponible','خدمة التوقع غير متاحة']
  }
  const send = (kind:string,body?:unknown)=>action.mutate({kind,body})
  const toggles = [
    ['sensor_valid',false,t('Fail sensor','Panne capteur','تعطيل المستشعر')],['sensor_valid',true,t('Restore sensor','Rétablir capteur','استعادة المستشعر')],
    ['lora_connected',false,t('Disconnect LoRa','Couper LoRa','قطع LoRa')],['lora_connected',true,t('Restore LoRa','Rétablir LoRa','استعادة LoRa')],
    ['mains_available',false,t('Cut power','Couper le secteur','قطع التغذية')],['mains_available',true,t('Restore power','Rétablir le secteur','استعادة التغذية')],
    ['low_battery',true,t('Low battery','Batterie faible','بطارية منخفضة')],['low_battery',false,t('Restore battery','Rétablir batterie','استعادة البطارية')]
  ] as const
  return <><State loading={simulation.isPending} error={simulation.error||scenarios.error||action.error}/>{state&&<div className="simulation-grid">
    <Card title={t('Simulator controls','Commandes du simulateur','التحكم بالمحاكي')} detail={state.status}>
      <div className="filters">{[['start',t('Start','Démarrer','بدء')],['pause',t('Pause','Pause','إيقاف مؤقت')],['stop',t('Stop','Arrêter','إيقاف')],['reset',t('Reset','Réinitialiser','إعادة ضبط')]].map(([k,label])=><button className={k==='start'?'primary':'secondary'} key={k} disabled={action.isPending} onClick={()=>send(k)}>{label}</button>)}</div>
      <div className="filters"><label>{t('Scenario','Scénario','السيناريو')}<select value={state.scenario} onChange={e=>send('scenario',{scenario:e.target.value})}>{Object.entries(scenarios.data||{}).map(([k,label])=><option key={k} value={k}>{t(label,...(translations[k]||[label,label]))}</option>)}</select></label>
      <label>{t('Speed','Vitesse','السرعة')}<select disabled={station?.public_demo} value={state.speed} onChange={e=>send('controls',{speed:Number(e.target.value)})}>{[.25,.5,1,2,5,10,20].map(n=><option key={n} value={n}>{n}×</option>)}</select></label></div>
      <form className="filters" onSubmit={e=>{e.preventDefault();send('controls',{water_level_cm:level,flow_rate_l_min:flow})}}>
        <label>{t('Water level (cm)','Niveau d’eau (cm)','مستوى المياه (سم)')}<input type="number" min="0" max="100" step=".1" value={level} onChange={e=>setLevel(Number(e.target.value))}/></label>
        <label>{t('Flow (L/min)','Débit (L/min)','التدفق (ل/د)')}<input type="number" min="0" max="100" step=".1" value={flow} onChange={e=>setFlow(Number(e.target.value))}/></label>
        <button className="primary" disabled={action.isPending}>{t('Apply readings','Appliquer les mesures','تطبيق القياسات')}</button>
      </form><div className="filters">{toggles.map(([k,b,label])=><button key={label} className="secondary" disabled={action.isPending} onClick={()=>send('controls',{[k]:b})}>{label}</button>)}</div>
    </Card><Card title={t('Virtual ESP32 station','Station ESP32 virtuelle','محطة ESP32 افتراضية')} detail={formatTime(v?.timestamp)}>
      <div className="tank" role="img" aria-label={t('Virtual water tank','Réservoir virtuel','خزان مياه افتراضي')}><div style={{height:Math.min(100,(v?.water_level_cm||0)/30*100)+'%'}}/><strong>{optional(v?.water_level_cm,' cm')}</strong></div>
      <dl className="details">
        <div><dt>LED</dt><dd><i className={'led '+(v?.led||'')}/> {optional(v?.led)}</dd></div><div><dt>{t('Buzzer','Avertisseur','الجرس')}</dt><dd>{optional(v?.buzzer)}</dd></div>
        <div><dt>{t('Flow','Débit','التدفق')}</dt><dd>{optional(v?.flow_rate_l_min,' L/min')}</dd></div><div><dt>{t('Battery','Batterie','البطارية')}</dt><dd>{optional(v?.battery_percent,'%')}</dd></div>
        <div><dt>{t('Sensor valid','Capteur valide','صلاحية المستشعر')}</dt><dd>{optional(v?.sensor_valid)}</dd></div><div><dt>LoRa</dt><dd>{optional(v?.lora_connected)}</dd></div>
        <div><dt>{t('External power','Secteur','التغذية الخارجية')}</dt><dd>{optional(v?.mains_available)}</dd></div><div><dt>{t('Buffered messages','Messages en attente','رسائل مخزنة')}</dt><dd>{optional(v?.buffered)}</dd></div>
      </dl>
    </Card>
  </div>}</>
}
