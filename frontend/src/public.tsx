import { useState, type FormEvent } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { Bike, Bus, CarFront, Footprints, MapPin, Upload } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import { call, formatTime, useApi, useStream } from './api'
import { Card, RiskMap, State, Status, Timestamp } from './components'
import { LanguagePicker, useLocale } from './i18n'
import type { DemoRoute, Station } from './types'

export const categories = {
  flooded_road: ['Flooded road','Route inondée','طريق مغمور'], ford: ['Submerged ford','Gué submergé','معبر مغمور'],
  rising_oued: ['Rising oued',"Montée d’oued",'ارتفاع منسوب الوادي'], debris: ['Landslide / debris','Glissement / débris','انهيار / حطام'],
  bridge: ['Damaged bridge','Pont endommagé','جسر متضرر'], other: ['Other','Autre','أخرى']
} satisfies Record<string,[string,string,string]>

export function PublicLayout() {
  const { t } = useLocale()
  useStream(false)
  return <><header className="public-nav"><Link to="/" aria-label="TRIKNA"><img src="/logo-public.png" alt="TRIKNA"/></Link><nav>
    <NavLink end to="/">{t('Home','Accueil','الرئيسية')}</NavLink>
    <NavLink to="/map">{t('Flood map','Carte des crues','خريطة الفيضانات')}</NavLink>
    <NavLink to="/report">{t('Report danger','Signaler','الإبلاغ')}</NavLink>
    <NavLink to="/expert">{t('Expert area','Espace expert','مساحة الخبراء')}</NavLink>
  </nav><LanguagePicker/></header><Outlet/></>
}

export function Home() {
  const { t } = useLocale()
  const places = useApi<{places:string[];source:string;available?:boolean}>('/routes/options')
  const stations = useApi<Station[]>('/public/stations')
  const [from, setFrom] = useState('Tunis'), [to, setTo] = useState('Nabeul')
  const [when, setWhen] = useState('0'), [mode, setMode] = useState('car'), [route, setRoute] = useState(0)
  const hardware = places.data?.source === 'HARDWARE'
  const trip = useMutation({ mutationFn: () => call<{routes:DemoRoute[];coverage:string;source:string}>('/routes/check','POST',{
    departure:from, destination:to, departure_time:new Date(Date.now()+Number(when)*60000).toISOString(), transport:mode
  }), onSuccess: () => setRoute(0) })
  const options = places.data?.places || []
  const latest = stations.data?.flatMap(s => s.last_update ? [s.last_update] : []).sort().at(-1)
  const checked = trip.data?.routes[route]
  const crossings = checked?.crossings.map(crossing => stations.data?.find(s => s.id===crossing.id) || crossing)
  const available = crossings?.filter(s => s.risk!=='UNKNOWN') || []
  const severity = ['UNKNOWN','NORMAL','MODERATE','HIGH','CRITICAL'] as const
  const selected = checked && crossings ? { ...checked, crossings, available:available.length>0,
    risk:severity[Math.max(0,...available.map(s => severity.indexOf(s.risk)))],
    last_update:crossings.flatMap(s => s.last_update?[s.last_update]:[]).sort().at(-1) || null
  } : undefined
  const transport = [
    ['car',CarFront,t('Car','Voiture','سيارة')], ['motorcycle',Bike,t('Motorcycle','Moto','دراجة نارية')],
    ['bicycle',Bike,t('Bicycle','Vélo','دراجة')], ['walking',Footprints,t('Walking','À pied','مشي')],
    ['public transport',Bus,t('Transit','Transport','نقل عام')]
  ] as const
  return <main><section className="hero"><div className="hero-copy">
    <span>{t('KNOW BEFORE YOU GO','KNOW BEFORE YOU GO','تحقق قبل الانطلاق')}</span>
    <h1>{t('Before you leave,','Avant de partir,','قبل الانطلاق،')}{' '}<br/>{t('check your route.','vérifiez votre trajet.','تحقق من مسارك.')}</h1>
    <p>{t('Check reported flood conditions at monitored crossings and explore demo alternatives before travelling.',
          'Évaluez les risques d’inondation, consultez l’état des passages et explorez les alternatives avant de voyager.',
          'تحقق من ظروف الفيضانات عند المعابر المراقبة واستكشف المسارات التجريبية قبل السفر.')}</p>
    </div><form className="public-form route-form" onSubmit={e => { e.preventDefault(); trip.mutate() }}>
      <label>{t('Departure','Départ','الانطلاق')}{hardware ? <input value={from} onChange={e=>setFrom(e.target.value)} minLength={2} maxLength={80} required/> : <select value={from} onChange={e => setFrom(e.target.value)}>{options.map(p => <option key={p}>{p}</option>)}</select>}</label>
      <label>{t('Destination','Destination','الوجهة')}{hardware ? <input value={to} onChange={e=>setTo(e.target.value)} minLength={2} maxLength={80} required/> : <select value={to} onChange={e => setTo(e.target.value)}>{options.map(p => <option key={p}>{p}</option>)}</select>}</label>
      <label>{t('Departure time','Heure de départ','وقت المغادرة')}<select value={when} onChange={e => setWhen(e.target.value)}>
        <option value="0">{t('Now','Maintenant','الآن')}</option><option value="30">{t('In 30 minutes','Dans 30 min','بعد ٣٠ دقيقة')}</option><option value="60">{t('In one hour','Dans une heure','بعد ساعة')}</option>
      </select></label>
      <div className="pills">{transport.filter(([key])=>!hardware||key!=='public transport').map(([key, Icon,title]) => <button type="button" key={key} aria-pressed={mode===key} onClick={() => setMode(key)}><Icon size={15}/>{title}</button>)}</div>
      <button className="primary" disabled={trip.isPending || (hardware ? !places.data?.available : !options.length) || from === to}>{t('Check my route','Vérifier mon trajet','تحقق من مساري')}</button>
      <State error={places.error || trip.error}/>
      {hardware ? <small>{places.data?.available ? t('No monitored roads','Aucune route surveillée','لا توجد طرق مراقبة') : t('Routing provider unavailable','Service d’itinéraire indisponible','خدمة المسار غير متاحة')}</small> :
        <small>{t('Demo data','Données démo','بيانات تجريبية')} · {formatTime(latest)}</small>}
    </form>
  </section>
  {selected && <section className="public-content route-result"><Card title={trip.data?.source === 'SIMULATED' ? t('Simulated routes','Trajets simulés','مسارات محاكاة') : t('Route','Itinéraire','المسار')}>
    <p>{t('Coverage is limited to the crossings listed below. Conditions may change before departure.',
      'La couverture se limite aux passages listés ci-dessous. Les conditions peuvent changer avant le départ.',
      'تقتصر التغطية على المعابر المدرجة وقد تتغير الظروف قبل المغادرة.')}</p>
    <div className="pills">{trip.data?.routes.map((r,i) => <button key={r.name} type="button" aria-pressed={i===route} onClick={() => setRoute(i)}>{r.name} · {i ? t('Alternative','Alternative','بديل') : t('Primary','Principal','رئيسي')}</button>)}</div>
    <RiskMap stations={selected.crossings} route={selected} full/>
    {selected.distance_m != null && selected.duration_seconds != null && <p>{(selected.distance_m/1000).toFixed(1)} km · {Math.round(selected.duration_seconds/60)} min</p>}
    <div className="list-row"><strong>{selected.name} <Status risk={selected.risk}/></strong><Timestamp value={selected.last_update}/></div>
    {!selected.available && <p>{t('Crossing conditions unavailable','Conditions des passages indisponibles','حالة المعابر غير متاحة')}</p>}
    {selected.crossings.map(s => <div className="list-row" key={s.id}><span>{s.name}</span><Status risk={s.risk}/><Timestamp value={s.last_update}/></div>)}
  </Card></section>}</main>
}

export function PublicMap() {
  const { t } = useLocale()
  const query = useApi<Station[]>('/public/stations')
  return <main className="public-content"><h1>{t('Flood map','Carte des crues','خريطة الفيضانات')}</h1>
    <p>{t('Reported conditions at monitored crossings. Simulated stations are labeled.',
      'Conditions signalées aux passages surveillés. Les stations simulées sont identifiées.',
      'الحالات المبلغ عنها عند المعابر المراقبة. المحطات المحاكاة موسومة.')}</p>
    <State loading={query.isPending} empty={query.data?.length===0} error={query.error}/>
    {query.data && <><RiskMap stations={query.data} full/>{query.data.map(s => <div className="list-row" key={s.id}><strong><MapPin size={16}/>{s.name}</strong><Status risk={s.risk}/><Timestamp value={s.last_update}/></div>)}</>}
  </main>
}

export function ReportDanger() {
  const { t } = useLocale()
  const [category,setCategory] = useState<keyof typeof categories>('flooded_road')
  const submit = useMutation({ mutationFn:(body:FormData) => call<{id:number}>('/citizen-reports','POST',body) })
  const send = (event:FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    data.set('category',category)
    const photo = data.get('photo')
    if (photo instanceof File && !photo.size) data.delete('photo')
    submit.mutate(data,{onSuccess:() => form.reset()})
  }
  return <main className="report-page">
    <h1>{t('Report a danger','Signaler un danger','الإبلاغ عن خطر')}</h1>
    <p>{t('Describe a dangerous or flooded crossing for the monitoring team.','Décrivez un passage dangereux ou inondé à l’équipe de surveillance.','صف معبرًا خطيرًا أو مغمورًا لفريق المراقبة.')}</p>
    <form className="public-form" onSubmit={send}>
      <div className="categories">{(Object.keys(categories) as (keyof typeof categories)[]).map(key =>
        <button type="button" key={key} aria-pressed={key===category} onClick={() => setCategory(key)}>{t(...categories[key])}</button>)}</div>
      <label>{t('Location','Lieu','الموقع')}<input name="location" required minLength={3} maxLength={200} placeholder={t('Example: C35 road, Mornag exit','Ex. : route C35, sortie Mornag','مثال: طريق C35، مخرج مرناق')}/></label>
      <label>{t('Description','Description','الوصف')}<textarea name="description" required minLength={5} maxLength={2000} placeholder={t('Estimated water depth, obstructions…','Hauteur d’eau estimée, véhicules bloqués…','عمق الماء التقريبي والعوائق…')}/></label>
      <label>{t('Photo (optional)','Photo (facultatif)','صورة (اختيارية)')}<input name="photo" type="file" accept="image/png,image/jpeg,image/webp"/></label>
      <button className="primary" disabled={submit.isPending}><Upload size={18}/>{t('Submit report','Envoyer le signalement','إرسال البلاغ')}</button>
      <State error={submit.error}/>
      {submit.data && <p role="status">{t('Report received','Signalement reçu','تم استلام البلاغ')} · #{submit.data.id}</p>}
    </form>
  </main>
}
