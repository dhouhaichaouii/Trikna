import { useId } from 'react'
import { Area, AreaChart, CartesianGrid, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatTime } from './api'
import { metrics, State, type Metric } from './components'
import { useLocale } from './i18n'
import type { Reading, Settings } from './types'

export default function Chart({ rows, settings, metric = 'water_level_cm', meters = false, forecast, height = 275 }:
  { rows: Reading[]; settings?: Settings; metric?: Metric; meters?: boolean; forecast?: { target_timestamp: string; water_level_cm: number }[]; height?: number }) {
  const { t } = useLocale()
  const id = useId()
  const divisor = metric === 'water_level_cm' && meters ? 100 : 1
  const unit = divisor === 100 ? 'm' : metrics[metric][3]
  const dates = [...rows].sort((a,b) => a.timestamp.localeCompare(b.timestamp))
  const data: { time: number; observed: number | null; forecast?: number }[] = []
  for (const [index,r] of dates.entries()) {
    const time = Date.parse(r.timestamp)
    const prior = data.at(-1)
    if (prior && index > 1) {
      const preceding = Date.parse(dates[index-1].timestamp)-Date.parse(dates[index-2].timestamp)
      const next = dates[index+1] ? Date.parse(dates[index+1].timestamp)-time : preceding
      if (time-prior.time > Math.max(120000,preceding*4,next*4)) data.push({time:(time+prior.time)/2,observed:null})
    }
    data.push({time, observed:r[metric] == null || (!r.sensor_valid && metric !== 'battery_percent' && metric !== 'rainfall_mm') ? null : r[metric]!/divisor})
  }
  if (forecast?.length) {
    const latest = data.at(-1)
    if (latest?.observed != null) latest.forecast = latest.observed
    data.push(...forecast.map(p => ({ time:Date.parse(p.target_timestamp), forecast:p.water_level_cm/divisor, observed:null })))
  }
  if (!data.length) return <State empty/>
  return <div className="chart" role="img" aria-label={t('Measurement history chart','Graphique des mesures','رسم القياسات')} dir="ltr">
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top:14, right:20, bottom:4, left:3 }}>
        <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#00877d" stopOpacity={.18}/><stop offset="100%" stopColor="#00877d" stopOpacity={.01}/></linearGradient></defs>
        <CartesianGrid stroke="#d8e3ed" strokeDasharray="4 5" vertical={false}/>
        <XAxis dataKey="time" type="number" domain={['dataMin','dataMax']} tickFormatter={v => new Date(v).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})} tick={{fontSize:11}} minTickGap={32}/>
        <YAxis width={54} domain={[metric==='rise_rate_cm_per_min' ? 'auto' : 0, (max: number) => Math.max(max, settings && metric === 'water_level_cm' ? settings.critical/divisor*1.13 : 1)]} tickFormatter={v => Number(v.toFixed(divisor===100?2:1))+' '+unit} tick={{fontSize:11}}/>
        <Tooltip labelFormatter={v => formatTime(new Date(Number(v)).toISOString())}/>
        {forecast?.length ? <Legend/> : null}
        {settings && metric === 'water_level_cm' && <>
          <ReferenceLine y={settings.warning/divisor} stroke="#d88b00" strokeDasharray="6 5" label={{value:t('Warning','Vigilance','تحذير'), fill:'#9c6100', position:'insideBottomLeft', fontSize:11}}/>
          <ReferenceLine y={settings.critical/divisor} stroke="#dc3a48" strokeDasharray="6 5" label={{value:t('Critical','Critique','حرج'), fill:'#bb2538', position:'insideBottomLeft', fontSize:11}}/>
        </>}
        <Area name={t('Observed','Observé','مرصود')} isAnimationActive={false} type="monotone" dataKey="observed" stroke="#00877d" strokeWidth={3} fill={'url(#'+id+')'} connectNulls={false}/>
        <Line name={t('Forecast','Prévision','توقع')} isAnimationActive={false} dataKey="forecast" stroke="#227fc4" strokeDasharray="6 4" strokeWidth={2}/>
      </AreaChart>
    </ResponsiveContainer>
  </div>
}

