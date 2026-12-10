import { useEffect, useState, type ReactNode } from 'react'
import { CircleMarker, MapContainer, Polygon, Polyline, Popup, TileLayer, useMap } from 'react-leaflet'
import { Clock3, MapPin } from 'lucide-react'
import { formatTime, optional } from './api'
import { risks, useLocale } from './i18n'
import type { DemoRoute, Risk, Station } from './types'
import 'leaflet/dist/leaflet.css'

export const colors: Record<Risk, string> = { NORMAL:'#008b82', MODERATE:'#d98c00', HIGH:'#e7691a', CRITICAL:'#d92e42', UNKNOWN:'#718091' }

export function Status({ risk }: { risk: Risk }) {
  const { t } = useLocale()
  return <span className="status-chip" style={{ color: colors[risk] }}><i style={{ background: colors[risk] }}/>{t(...risks[risk])}</span>
}

export function State({ loading, error, empty }: { loading?: boolean; error?: Error | null; empty?: boolean }) {
  const { t } = useLocale()
  if (loading) return <p className="state" role="status">{t('Loading…','Chargement…','جارٍ التحميل…')}</p>
  if (error) return <p className="state error" role="alert">{error.message}</p>
  if (empty) return <p className="state">{t('No data available','Aucune donnée disponible','لا توجد بيانات')}</p>
  return null
}

export function Card({ title, detail, action, children, className = '' }: { title: string; detail?: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={'card ' + className}><header><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{action}</header>{children}</section>
}

const outline: [number, number][] = [[37.32,9.76],[37.28,10.12],[37.09,10.28],[37.03,11.05],[36.73,11.05],[36.35,10.74],[36.29,10.45],[35.67,10.7],[35.48,11.05],[34.72,10.88],[34.35,10.28],[33.84,10.13],[33.54,11.1],[33.16,11.53],[32.94,11.15],[32.11,10.11],[31.69,9.52],[30.24,9.57],[30.23,9.31],[31.15,9.06],[32.52,9.04],[33.67,7.52],[34.09,7.51],[34.75,8.23],[35.79,8.31],[36.91,8.62]]
function RouteView({ route }: { route?: DemoRoute }) {
  const map = useMap()
  const geometry = route?.geometry
  useEffect(() => { if (geometry) map.fitBounds(geometry, { padding: [22,22] }) }, [map,geometry])
  return null
}

export function RiskMap({ stations, route, full = false }: { stations: Station[]; route?: DemoRoute; full?: boolean }) {
  const { t } = useLocale()
  const [offline, setOffline] = useLocalMap()
  return <div className={'map-wrap ' + (full ? 'full-map' : '')}>
    <MapContainer center={full ? [35.25,9.9] : [36.28,9.92]} zoom={full ? 7 : 8} scrollWheelZoom={false}>
      <Polygon positions={outline} pathOptions={{ color:'#7d9ca0', fillColor:'#e7e8d7', fillOpacity:1, weight:1 }} />
      {!offline && <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" eventHandlers={{ tileerror: () => setOffline(true) }}/>}
      {route && <Polyline positions={route.geometry} pathOptions={{ color:'#176bb0', weight:5 }}/>}
      <RouteView route={route}/>
      {stations.map(s => s.latitude == null || s.longitude == null ? null : <CircleMarker key={s.id} center={[s.latitude,s.longitude]} radius={8} pathOptions={{ color:'#fff', weight:3, fillColor:colors[s.risk], fillOpacity:1 }}>
        <Popup><strong>{s.name}</strong><div>{s.region} · {s.id}</div><Status risk={s.risk}/>
          <div>{s.source === 'SIMULATED' ? t('Demo crossing','Passage simulé','معبر تجريبي') : t('Monitored crossing','Passage surveillé','معبر مراقب')}</div>
          <div>{t('Water level','Niveau d’eau','مستوى المياه')} {s.latest?.sensor_valid ? optional(s.latest.water_level_cm,' cm') : '—'} {s.stale ? t('(stale)','(périmé)','(قديم)') : ''}</div>
          <div>{formatTime(s.last_update)} · {s.health}</div><div>{s.active_alerts} {t('active alerts','alertes actives','تنبيهات نشطة')}</div>
          <div>{t('Authority road status','État officiel de la route','حالة الطريق الرسمية')} · {s.authority_road_status || t('Unavailable','Indisponible','غير متاح')}</div>
          {s.warnings?.map(w => <div key={w}>{w}</div>)}
        </Popup>
      </CircleMarker>)}
    </MapContainer>
    <div className="map-overlay"><span><MapPin size={13}/>{t('Crossings · Tunisia','Passages · Tunisie','المعابر · تونس')}</span><button type="button" onClick={() => setOffline(!offline)}>{offline ? t('Schematic','Schéma','خريطة تخطيطية') : 'OSM'}</button></div>
    <div className="map-legend">{(Object.keys(colors) as Risk[]).map(r => <Status key={r} risk={r}/>)}</div>
  </div>
}
function useLocalMap() {
  return useState(!navigator.onLine)
}

export type Metric = 'water_level_cm' | 'flow_rate_l_min' | 'rainfall_mm' | 'battery_percent' | 'rise_rate_cm_per_min'
export const metrics: Record<Metric, [string,string,string,string]> = {
  water_level_cm:['Water level','Niveau d’eau','مستوى المياه','cm'], flow_rate_l_min:['Flow rate','Débit','التدفق','L/min'],
  rainfall_mm:['Rainfall','Précipitations','الأمطار','mm'], battery_percent:['Battery','Batterie','البطارية','%'],
  rise_rate_cm_per_min:['Rise rate','Vitesse de montée','سرعة الارتفاع','cm/min']
}

export function Timestamp({ value }: { value?: string | null }) {
  return <span className="timestamp"><Clock3 size={14}/>{formatTime(value)}</span>
}
