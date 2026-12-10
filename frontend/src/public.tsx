import { useState, type FormEvent } from 'react'
import { Link, NavLink, Outlet, useOutletContext } from 'react-router-dom'
import { MapPin, Upload } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import { call, useApi, useStream } from './api'
import { Card, RiskMap, State, Status, Timestamp } from './components'
import { LanguagePicker, useLocale } from './i18n'
import type { Station } from './types'

export const categories = {
  flooded_road: ['Flooded road','Route inondée','طريق مغمور'], ford: ['Submerged ford','Gué submergé','معبر مغمور'],
  rising_oued: ['Rising oued',"Montée d’oued",'ارتفاع منسوب الوادي'], debris: ['Landslide / debris','Glissement / débris','انهيار / حطام'],
  bridge: ['Damaged bridge','Pont endommagé','جسر متضرر'], other: ['Other','Autre','أخرى']
} satisfies Record<string,[string,string,string]>

export function PublicLayout() {
  const { t } = useLocale()
  const connected = useStream(false)
  return <><header className="public-nav"><Link to="/" aria-label="TRIKNA"><img src="/logo-public.png" alt="TRIKNA"/></Link><nav>
    <NavLink end to="/">{t('Home','Accueil','الرئيسية')}</NavLink>
    <NavLink to="/map">{t('Flood map','Carte des crues','خريطة الفيضانات')}</NavLink>
    <NavLink to="/report">{t('Report danger','Signaler','الإبلاغ')}</NavLink>
    <NavLink to="/expert">{t('Expert area','Espace expert','مساحة الخبراء')}</NavLink>
  </nav><LanguagePicker/></header><Outlet context={connected}/></>
}

function usePublicStations() {
  const connected = useOutletContext<boolean>()
  return useApi<Station[]>('/public/stations', true, connected ? undefined : 5000)
}

function CrossingList({ stations }: { stations: Station[] }) {
  const { t } = useLocale()
  if (!stations.length) return <p className="state">{t('No public stations available','Aucune station publique disponible','لا توجد محطات عامة متاحة')}</p>
  return <>{stations.map(s => <div className="list-row" key={s.id}>
    <strong><MapPin size={16}/>{s.name}{s.source === 'SIMULATED' && <small>{t('Simulated crossing','Passage simulé','معبر تجريبي')}</small>}</strong>
    <Status risk={s.risk}/><Timestamp value={s.last_update}/>
  </div>)}</>
}

export function Home() {
  const { t } = useLocale()
  const stations = usePublicStations()
  return <main><section className="hero"><div className="hero-copy">
    <h1>{t('Flood monitoring','Surveillance des crues','مراقبة الفيضانات')}</h1>
    <p>{t('See reported conditions at monitored crossings and report a local hazard.',
      'Consultez les conditions signalées aux passages surveillés et signalez un danger.',
      'اطّلع على الحالات المبلغ عنها عند المعابر المراقبة وأبلغ عن خطر محلي.')}</p>
    <nav className="hero-actions">
      <Link to="/map">{t('Flood map','Carte des crues','خريطة الفيضانات')}</Link>
      <Link to="/report">{t('Report a danger','Signaler un danger','الإبلاغ عن خطر')}</Link>
    </nav>
  </div><Card title={t('Public stations','Stations publiques','المحطات العامة')}>
    <State loading={stations.isPending} error={stations.error}/>
    {stations.data && <CrossingList stations={stations.data}/>}
  </Card></section></main>
}

export function PublicMap() {
  const { t } = useLocale()
  const query = usePublicStations()
  return <main className="public-content"><h1>{t('Flood map','Carte des crues','خريطة الفيضانات')}</h1>
    <p>{t('Reported conditions at monitored crossings. Simulated stations are labeled.',
      'Conditions signalées aux passages surveillés. Les stations simulées sont identifiées.',
      'الحالات المبلغ عنها عند المعابر المراقبة. المحطات المحاكاة موسومة.')}</p>
    <State loading={query.isPending} error={query.error}/>
    {query.data && <><RiskMap stations={query.data} full/><CrossingList stations={query.data}/></>}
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
