import type { ReactNode } from 'react'
import { Clock3 } from 'lucide-react'
import { formatTime } from './api'
import { risks, useLocale } from './i18n'
import type { Risk, Station } from './types'

const colors: Record<Risk, string> = { NORMAL:'#008b82', MODERATE:'#d98c00', HIGH:'#e7691a', CRITICAL:'#d92e42', UNKNOWN:'#718091' }

const anticipatedColors: Record<Risk, string> = {
  NORMAL:'#187246', MODERATE:'#916b00', HIGH:'#bb4d09', CRITICAL:'#c12436', UNKNOWN:'#647181'
}

export function Status({ risk, anticipated = false }: { risk: Risk; anticipated?: boolean }) {
  const { t } = useLocale()
  const color = (anticipated ? anticipatedColors : colors)[risk]
  return <span className="status-chip" style={{ color }}><i style={{ background: color }}/>{t(...risks[risk])}</span>
}

export function State({ loading, error, empty }: { loading?: boolean; error?: Error | null; empty?: boolean }) {
  const { t } = useLocale()
  if (loading) return <p className="state" role="status">{t('Loading…','Chargement…','جارٍ التحميل…')}</p>
  if (error) return <p className="state error" role="alert">{error.message}</p>
  if (empty) return <p className="state">{t('No data available','Aucune donnée disponible','لا توجد بيانات')}</p>
  return null
}

export function LoraModuleStatus({ station }: { station?: Station }) {
  const { t } = useLocale()
  const detected = station?.stale ? null : station?.lora_module_detected
  const label = detected === true ? t('Detected','Détecté','تم الكشف عنه')
    : detected === false ? t('Not detected','Non détecté','لم يُكتشف')
    : t('Unknown','Inconnu','غير معروف')
  return <span role="status">{label}</span>
}

export function Card({ title, detail, action, children, className = '' }: { title: string; detail?: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={'card ' + className}><header><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{action}</header>{children}</section>
}

export type Metric = 'water_level_cm' | 'water_level_filtered_cm' | 'flow_rate_l_min' | 'rainfall_mm' | 'battery_percent' | 'rise_rate_cm_per_min'
export const metrics: Record<Metric, [string,string,string,string]> = {
  water_level_cm:['Water level','Niveau d’eau','مستوى المياه','cm'], flow_rate_l_min:['Flow rate','Débit','التدفق','L/min'],
  water_level_filtered_cm:['Filtered water level','Niveau d’eau filtré','مستوى المياه المصفّى','cm'],
  rainfall_mm:['Rainfall','Précipitations','الأمطار','mm'], battery_percent:['Battery','Batterie','البطارية','%'],
  rise_rate_cm_per_min:['Water-level change rate','Vitesse de variation du niveau','سرعة تغير المستوى','cm/min']
}

export function Timestamp({ value }: { value?: string | null }) {
  return <span className="timestamp"><Clock3 size={14}/>{formatTime(value)}</span>
}
