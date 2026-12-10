import { useState, type FormEvent } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { MapPin, Upload } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import { call, useApi, useStream } from './api'
import { BrandLink } from './brand'
import { Card, State, Status, Timestamp } from './components'
import { LanguagePicker, useLocale } from './i18n'
import type { PublicStation } from './types'

export const categories = {
  flooded_road: ['Flooded road','Route inondée','طريق مغمور'], ford: ['Submerged ford','Gué submergé','معبر مغمور'],
  rising_oued: ['Rising oued',"Montée d’oued",'ارتفاع منسوب الوادي'], debris: ['Landslide / debris','Glissement / débris','انهيار / حطام'],
  bridge: ['Damaged bridge','Pont endommagé','جسر متضرر'], other: ['Other','Autre','أخرى']
} satisfies Record<string,[string,string,string]>

export function PublicLayout() {
  const { t } = useLocale()
  useStream(false)
  return <><header className="public-nav"><BrandLink className="public-brand"/><nav>
    <NavLink end to="/">{t('Home','Accueil','الرئيسية')}</NavLink>
    <NavLink to="/report">{t('Report danger','Signaler','الإبلاغ')}</NavLink>
    <NavLink to="/expert">{t('Expert area','Espace expert','مساحة الخبراء')}</NavLink>
  </nav><LanguagePicker/></header><Outlet/></>
}

function CrossingList({ stations }: { stations: PublicStation[] }) {
  const { t, lang } = useLocale()
  if (!stations.length) return <p className="state">{t('No public stations available','Aucune station publique disponible','لا توجد محطات عامة متاحة')}</p>
  const unavailable = t('Unavailable','Indisponible','غير متاح')
  const levelFormat = new Intl.NumberFormat(lang, {maximumFractionDigits:2})
  return <>{stations.map(s => {
    const level = s.latest?.water_level_cm
    return <section className="public-station" key={s.id}>
      <div className="list-row">
        <strong><MapPin size={16}/>{s.name}{s.source === 'SIMULATED' && <small>{t('Simulated crossing','Passage simulé','معبر تجريبي')}</small>}</strong>
        <span>{s.available ? t('Available','Disponible','متاح') : unavailable}</span>
      </div>
      <dl className="details">
        <div><dt>{t('Current water level','Niveau d’eau actuel','مستوى المياه الحالي')}</dt><dd>{level == null ? unavailable : levelFormat.format(level)+' cm'}</dd></div>
        <div><dt>{t('Observed risk','Risque observé','الخطر المرصود')}</dt><dd><Status risk={s.risk}/></dd></div>
        <div><dt>{t('Anticipated risk','Risque anticipé','الخطر المتوقع')}</dt><dd><Status risk={s.predicted_risk_level} anticipated/></dd></div>
        <div><dt>{t('Last data update','Dernière mise à jour','آخر تحديث للبيانات')}</dt><dd><Timestamp value={s.last_update}/></dd></div>
      </dl>
      {s.anticipatory_alert_confirmed && <p className="ai-alert-label" role="status">{t('Anticipatory alert confirmed','Alerte anticipée confirmée','تأكد الإنذار الاستباقي')}</p>}
    </section>
  })}</>
}

export function Home() {
  const { t } = useLocale()
  // Predictions are calculated asynchronously, after the public telemetry event.
  const stations = useApi<PublicStation[]>('/public/stations', true, 5000)
  return <main><section className="hero"><div className="hero-copy">
    <h1>{t('Flood monitoring','Surveillance des crues','مراقبة الفيضانات')}</h1>
    <p>{t('See reported conditions at monitored crossings and report a local hazard.',
      'Consultez les conditions signalées aux passages surveillés et signalez un danger.',
      'اطّلع على الحالات المبلغ عنها عند المعابر المراقبة وأبلغ عن خطر محلي.')}</p>
    <nav className="hero-actions">
      <Link to="/report">{t('Report a danger','Signaler un danger','الإبلاغ عن خطر')}</Link>
    </nav>
  </div><Card title={t('Public stations','Stations publiques','المحطات العامة')}>
    <State loading={stations.isPending} error={stations.error}/>
    {!stations.isError && stations.data && <CrossingList stations={stations.data}/>}
  </Card></section></main>
}

export function ReportDanger() {
  const { t } = useLocale()
  const demo = useApi<{public_demo?: boolean}>('/health')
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
    {demo.data?.public_demo && <p>{t('Shared demo. Submit sample reports without personal information. Photos up to 1 MiB.',
      'Démo partagée. Envoyez des exemples sans données personnelles. Photos de 1 Mio maximum.',
      'عرض مشترك. أرسل أمثلة دون معلومات شخصية. الحد الأقصى للصور 1 ميبيبايت.')}</p>}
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
