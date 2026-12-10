import { useId } from 'react'
import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatTime } from './api'
import { metrics, State, type Metric } from './components'
import { useLocale } from './i18n'
import type { Reading, ScoreHistory, Settings } from './types'

export default function Chart({ rows, settings, metric = 'water_level_cm', meters = false, forecast, height = 275 }:
  { rows: Reading[]; settings?: Settings; metric?: Metric; meters?: boolean; forecast?: { target_timestamp: string; water_level_cm: number }[]; height?: number }) {
  const { t } = useLocale()
  const id = useId()
  const filtered = metric === 'water_level_filtered_cm'
  const levelMetric = filtered || metric === 'water_level_cm'
  const divisor = levelMetric && meters ? 100 : 1
  const unit = divisor === 100 ? 'm' : metrics[metric][3]
  const dates = [...rows].sort((a,b) => a.timestamp.localeCompare(b.timestamp))
  const data: { time: number; observed: number | null; imputed?: number; forecast?: number }[] = []
  for (const [index,r] of dates.entries()) {
    const time = Date.parse(r.timestamp)
    const prior = data.at(-1)
    if (prior) {
      const preceding = index > 1 ? Date.parse(dates[index-1].timestamp)-Date.parse(dates[index-2].timestamp) : 0
      const next = dates[index+1] ? Date.parse(dates[index+1].timestamp)-time : preceding
      const gap = r.gap_before ?? (r.source === 'HARDWARE' && settings
        ? time-prior.time >= settings.stale_seconds*1000
        : index > 1 && time-prior.time > Math.max(120000,preceding*4,next*4))
      if (gap || (filtered && r.filter_reset)) data.push({time:(time+prior.time)/2,observed:null})
    }
    const value = r[metric]
    const imputed = filtered && r.is_imputed && value != null ? value / divisor : undefined
    data.push({time, imputed, observed:value == null || (!r.sensor_valid && metric !== 'battery_percent' && metric !== 'rainfall_mm') ? null : value/divisor})
  }
  if (forecast?.length) {
    const latest = data.at(-1)
    if (latest?.observed != null) latest.forecast = latest.observed
    data.push(...forecast.map(p => ({ time:Date.parse(p.target_timestamp), forecast:p.water_level_cm/divisor, observed:null })))
  }
  const hasImputed = data.some(point => point.imputed != null)
  if (!hasImputed && !data.some(point => point.observed != null || point.forecast != null)) return <State empty/>
  return <div className="chart" role="img" aria-label={t('Measurement history chart','Graphique des mesures','رسم القياسات')} dir="ltr">
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top:14, right:20, bottom:4, left:3 }}>
        <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#00877d" stopOpacity={.18}/><stop offset="100%" stopColor="#00877d" stopOpacity={.01}/></linearGradient></defs>
        <CartesianGrid stroke="#d8e3ed" strokeDasharray="4 5" vertical={false}/>
        <XAxis dataKey="time" type="number" domain={['dataMin','dataMax']} tickFormatter={v => new Date(v).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})} tick={{fontSize:11}} minTickGap={32}/>
        <YAxis width={54} domain={[metric==='rise_rate_cm_per_min' ? 'auto' : 0, (max: number) => Math.max(max, settings && levelMetric ? settings.critical/divisor*1.13 : 1)]} tickFormatter={v => Number(v.toFixed(divisor===100?2:1))+' '+unit} tick={{fontSize:11}}/>
        <Tooltip labelFormatter={v => formatTime(new Date(Number(v)).toISOString())}/>
        {forecast?.length || hasImputed ? <Legend/> : null}
        {settings && levelMetric && <>
          <ReferenceLine y={settings.warning/divisor} stroke="#d88b00" strokeDasharray="6 5" label={{value:t('Warning','Vigilance','تحذير'), fill:'#9c6100', position:'insideBottomLeft', fontSize:11}}/>
          <ReferenceLine y={settings.critical/divisor} stroke="#dc3a48" strokeDasharray="6 5" label={{value:t('Critical','Critique','حرج'), fill:'#bb2538', position:'insideBottomLeft', fontSize:11}}/>
        </>}
        <Area name={filtered ? t('Filtered','Filtré','مصفّى') : t('Observed','Observé','مرصود')} isAnimationActive={false} type="monotone" dataKey="observed" stroke="#00877d" strokeWidth={3} fill={'url(#'+id+')'} connectNulls={false}/>
        {hasImputed && <Line name={t('Imputed · filtered','Imputé · filtré','مُقدّر · مصفّى')} dataKey="imputed" stroke="#a75f00" strokeWidth={0} dot={{r:3,fill:'#a75f00',stroke:'#a75f00'}} isAnimationActive={false}/>}
        <Line name={t('Forecast','Prévision','توقع')} isAnimationActive={false} dataKey="forecast" stroke="#227fc4" strokeDasharray="6 4" strokeWidth={2}/>
      </AreaChart>
    </ResponsiveContainer>
  </div>
}

export function ScoreChart({items, threshold}: {items: ScoreHistory['items']; threshold?: number | null}) {
  const {t, lang} = useLocale()
  const ordered = [...items].sort((a,b) => Date.parse(a.input_timestamp) - Date.parse(b.input_timestamp) || a.id-b.id)
  const data: {time:number; score:number | null}[] = []
  for (const item of ordered) {
    const time = Date.parse(item.input_timestamp)
    const prior = data.at(-1)
    if (prior && Math.floor(time/1000) - Math.floor(prior.time/1000) > 1) {
      data.push({time:(time+prior.time)/2, score:null})
    }
    data.push({time, score:item.score*100})
  }
  const asPercent = (value: number) => new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:1}).format(value/100)
  const boundary = threshold ?? ordered.at(-1)?.classification_threshold
  if (!data.length) return <State empty/>
  return <div className="chart" role="img" aria-label={t('Risk score history chart','Graphique de l’historique des scores de risque','رسم سجل درجات الخطر')} dir="ltr">
    <ResponsiveContainer width="100%" height={275}>
      <LineChart data={data} margin={{top:18,right:20,bottom:4,left:3}}>
        <CartesianGrid stroke="#d8e3ed" strokeDasharray="4 5" vertical={false}/>
        <XAxis dataKey="time" type="number" domain={['dataMin','dataMax']} tickFormatter={time => new Date(time).toLocaleTimeString(lang)} minTickGap={32} tick={{fontSize:11}}/>
        <YAxis width={54} domain={[0,100]} tickFormatter={asPercent} tick={{fontSize:11}}/>
        <Tooltip labelFormatter={time => formatTime(new Date(Number(time)).toISOString())}
          formatter={value => value == null ? '—' : asPercent(Number(value))}/>
        {boundary != null && <ReferenceLine y={boundary*100} stroke="#b16600" strokeDasharray="6 5"
          label={{value:t('Classification threshold','Seuil de classification','عتبة التصنيف')+' · '+asPercent(boundary*100),fill:'#885000',position:'insideTopLeft',fontSize:11}}/>}
        <Line name={t('Risk score','Score de risque','درجة الخطر')} type="linear" dataKey="score" stroke="#227fc4"
          strokeWidth={2} connectNulls={false} isAnimationActive={false} dot={ordered.length < 2}/>
      </LineChart>
    </ResponsiveContainer>
  </div>
}
