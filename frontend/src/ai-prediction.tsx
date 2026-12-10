import { lazy, Suspense, useEffect, useState } from 'react'
import { formatTime, useApi } from './api'
import { Card, State } from './components'
import { useLocale } from './i18n'
import type { ClassifierPrediction, ScoreHistory, Station } from './types'

const ScoreChart = lazy(() => import('./chart').then(module => ({default:module.ScoreChart})))

type Props = { station: Station; polling?: number }

function useClassifier({station, polling}: Props) {
  const {t, lang} = useLocale()
  const path = '/stations/' + station.id + '/predictions'
  const query = useApi<ClassifierPrediction | null>(path, true, polling)
  const prediction = query.isError ? undefined : query.data
  const checkedAt = Date.parse(prediction?.checked_at ?? '')
  const inputAt = Date.parse(prediction?.input_timestamp ?? '')
  const expiry = Number.isFinite(checkedAt) && Number.isFinite(inputAt)
    ? query.dataUpdatedAt + station.settings.stale_seconds * 1000 - (checkedAt - inputAt)
    : undefined
  const [expiredAt, setExpiredAt] = useState<number>()
  useEffect(() => {
    if (!prediction?.available || expiry == null) return
    const timer = window.setTimeout(() => setExpiredAt(expiry), Math.max(0, expiry - Date.now()))
    return () => window.clearTimeout(timer)
  }, [expiry, prediction?.available])
  const expired = expiry != null && (Date.now() >= expiry || expiredAt === expiry)
  const disconnected = station.stale || station.communication_state === 'DISCONNECTED' || prediction?.reason_code === 'DISCONNECTED'
  const fault = station.health === 'FAULT' || prediction?.reason_code === 'SENSOR_FAULT'
  const critical = prediction?.event_threshold_cm ?? station.settings.critical
  const criticalReached = prediction?.reason_code === 'CRITICAL_REACHED' || (station.latest?.sensor_valid &&
    [station.latest.water_level_cm, station.latest.water_level_filtered_cm].some(level => level != null && level >= critical))
  const score = prediction?.model_available && prediction.available && !expired && !disconnected && !fault && !criticalReached
    && prediction.score != null && Number.isFinite(prediction.score) && prediction.score >= 0 && prediction.score <= 1
    ? prediction.score : null
  const confirmed = score != null && prediction?.anticipatory_alert_confirmed === true
  const confirming = score != null && !confirmed && (prediction?.confirmation_count ?? 0) > 0
  const statusLabels = {
    DISCONNECTED: t('Station disconnected','Station déconnectée','المحطة غير متصلة'),
    SENSOR_FAULT: t('Sensor fault','Capteur en défaut','عطل في المستشعر'),
    COLLECTING: t('Collecting 21 filtered readings','Collecte des 21 valeurs filtrées','جمع ٢١ قراءة مصفّاة'),
    CRITICAL_REACHED: t('Critical level already reached','Seuil critique déjà atteint','بلغ المستوى العتبة الحرجة بالفعل'),
    MODEL_UNAVAILABLE: t('Model unavailable','Modèle indisponible','النموذج غير متاح'),
    PREDICTION_UNAVAILABLE: t('Prediction unavailable','Prédiction indisponible','التوقع غير متاح'),
  }
  let label = statusLabels.PREDICTION_UNAVAILABLE
  if (disconnected) label = statusLabels.DISCONNECTED
  else if (fault) label = statusLabels.SENSOR_FAULT
  else if (criticalReached) label = statusLabels.CRITICAL_REACHED
  else if (query.isError) label = t('Prediction service unreachable','Service de prédiction inaccessible','خدمة التوقع غير قابلة للوصول')
  else if (query.isLoading) label = t('Loading prediction','Chargement de la prédiction','جارٍ تحميل التوقع')
  else if (confirmed) label = t('Anticipatory alert confirmed','Alerte anticipée confirmée','تأكد الإنذار الاستباقي')
  else if (confirming) label = t('Risk detected · confirming','Risque détecté · confirmation en cours','رُصد خطر · جارٍ التأكيد')
  else if (score != null) label = t('Prediction available','Prédiction disponible','التوقع متاح')
  else if (!expired && prediction?.reason_code) label = statusLabels[prediction.reason_code]
  const percent = (value: number) => new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:1}).format(value)
  return { path, query, prediction, score, confirmed, confirming, label, percent }
}

export function AiRiskSummary(props: Props) {
  const {t} = useLocale()
  const {score, label, percent, confirmed} = useClassifier(props)
  return <Card title={t('AI risk at 30 seconds','Risque anticipé par l’IA à 30 secondes','الخطر المتوقع بالذكاء الاصطناعي خلال ٣٠ ثانية')}>
    <div className="list-row" aria-live="polite">
      <strong>{score == null ? '—' : percent(score)}</strong>
      <span className={confirmed ? 'ai-alert-label' : undefined}>{label}</span>
    </div>
  </Card>
}

export function HardwarePredictionPage(props: Props) {
  const {t, lang} = useLocale()
  const {station, polling} = props
  const {path, query, prediction, score, confirmed, confirming, label, percent} = useClassifier(props)
  const history = useApi<ScoreHistory>(path+'/history', true, polling)
  const latest = station.latest
  const level = !station.stale && latest?.sensor_valid ? latest.water_level_filtered_cm : null
  const weather = prediction?.weather_assumptions
  const weatherValues = weather?.source === 'FIXED_DEMO_ASSUMPTION' ? Object.values(weather.features) : []
  const fixedRain = weatherValues.length === 4 && weatherValues.every(value => value === weatherValues[0]) ? weatherValues[0] : null
  const required = prediction?.confirmation_required
  const count = required == null ? '—' : Math.min(score == null ? 0 : prediction?.confirmation_count ?? 0, required)+'/'+required
  const threshold = prediction?.classification_threshold
  const lastScore = score != null ? prediction?.generated_at : history.data?.items.at(-1)?.generated_at
  const critical = prediction?.event_threshold_cm ?? station.settings.critical
  const cm = (value: number | null | undefined) => value == null ? '—' : new Intl.NumberFormat(lang, {maximumFractionDigits:2}).format(value)+' cm'
  return <>
    <Card title={t('XGBoost forecast','Prévisions XGBoost','توقعات XGBoost')}>
      <State loading={query.isLoading}/>
      <dl className="details">
        <div><dt>{t('Model','Modèle','النموذج')}</dt><dd>{prediction?.model_name ?? '—'}{prediction?.model_version && <small> · {prediction.model_version}</small>}</dd></div>
        <div><dt>{t('Model status','État du modèle','حالة النموذج')}</dt><dd>{query.isLoading || query.isError ? '—' : prediction?.model_available
          ? t('Model available','Modèle disponible','النموذج متاح') : t('Model unavailable','Modèle indisponible','النموذج غير متاح')}</dd></div>
        <div><dt>{t('Forecast status','État de la prédiction','حالة التوقع')}</dt><dd aria-live="polite">{label}</dd></div>
        <div><dt>{t('Current filtered water level','Niveau d’eau filtré actuel','مستوى المياه المصفّى الحالي')}</dt><dd>{cm(level)}</dd></div>
        <div><dt>{t('Critical water level','Seuil critique','المستوى الحرج')}</dt><dd>{cm(critical)}</dd></div>
        <div><dt>{t('Forecast horizon','Horizon de prédiction','أفق التوقع')}</dt><dd>{prediction?.horizon_seconds == null ? '—' : prediction.horizon_seconds+' s'}</dd></div>
        <div><dt>{t('Current risk score','Score de risque actuel','درجة الخطر الحالية')}</dt><dd>{score == null ? '—' : percent(score)}</dd></div>
        <div><dt>{t('Classification threshold','Seuil de classification','عتبة التصنيف')}</dt><dd>{threshold == null ? '—' : percent(threshold)}</dd></div>
        <div><dt>{t('Confirmation count','Compteur de confirmation','عدد التأكيدات')}</dt><dd>{count}</dd></div>
        <div><dt>{t('Anticipatory alert','Alerte anticipée','الإنذار الاستباقي')}</dt><dd>{score == null ? '—' : confirmed
          ? t('Confirmed','Confirmée','مؤكّد') : confirming ? t('Pending confirmation','En cours de confirmation','جارٍ التأكيد') : t('Not triggered','Non déclenchée','لم يُفعّل')}</dd></div>
        <div><dt>{t('Last scored prediction','Dernière prédiction avec score','آخر توقع محسوب')}</dt><dd>{formatTime(lastScore)}</dd></div>
        <div><dt>{t('Fixed weather assumption','Hypothèse météo fixe','افتراض طقس ثابت')}</dt><dd>{fixedRain == null ? '—' : new Intl.NumberFormat(lang).format(fixedRain)+' mm/h'}</dd></div>
      </dl>
      <p>{t('Classifier risk score. Its calibration as a probability is unverified.','Score de risque du classificateur. Sa calibration en tant que probabilité reste à vérifier.','درجة خطر المصنّف. لم تُتحقق معايرتها كاحتمال.')}</p>
    </Card>
    <Card title={t('Risk score history','Historique des scores de risque','سجل درجات الخطر')}>
      <State loading={history.isLoading} error={history.error ? new Error(t('Score history unavailable','Historique des scores indisponible','سجل الدرجات غير متاح')) : undefined}/>
      {history.data && <Suspense fallback={<State loading/>}><ScoreChart items={history.data.items} threshold={threshold}/></Suspense>}
    </Card>
  </>
}
