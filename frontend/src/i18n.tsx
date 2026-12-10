import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'

type Lang = 'fr' | 'en' | 'ar'
type Translate = (en: string, fr?: string, ar?: string) => string

const Context = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: Translate }>({ lang: 'fr', setLang: () => {}, t: s => s })

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(() => {
    const value = localStorage.getItem('trikna-lang')
    return value === 'en' || value === 'ar' ? value : 'fr'
  })
  useEffect(() => {
    document.documentElement.lang = lang
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'
    localStorage.setItem('trikna-lang', lang)
  }, [lang])
  const t: Translate = (en, fr, ar) => (lang === 'fr' ? fr : lang === 'ar' ? ar : en) || en
  return <Context.Provider value={{ lang, setLang, t }}>{children}</Context.Provider>
}

export const useLocale = () => useContext(Context)

export function LanguagePicker() {
  const { lang, setLang } = useLocale()
  return <div className="languages" aria-label="Language">{(['fr', 'ar', 'en'] as const).map(value =>
    <button type="button" key={value} onClick={() => setLang(value)} aria-pressed={lang === value}>{value === 'ar' ? 'عربي' : value.toUpperCase()}</button>)}</div>
}

export const risks: Record<string, [string, string, string]> = {
  NORMAL: ['Normal','Normal','طبيعي'], MODERATE: ['Moderate','Modéré','متوسط'], HIGH: ['High','Élevé','مرتفع'],
  CRITICAL: ['Critical','Critique','حرج'], UNKNOWN: ['Unknown','Inconnu','غير معروف']
}

export const alertLabels: Record<string,[string,string,string]> = {
  rising_water:['Water level rising quickly','Montée rapide des eaux','ارتفاع سريع للمياه'],
  warning_threshold:['Warning threshold exceeded','Seuil de vigilance dépassé','تجاوز عتبة التحذير'],
  critical_threshold:['Critical threshold exceeded','Seuil critique dépassé','تجاوز العتبة الحرجة'],
  predicted_flood:['Crossing predicted within 30 seconds','Franchissement anticipé dans les 30 secondes','تجاوز متوقع خلال ٣٠ ثانية'],
  sensor_disconnected:['Water sensor disconnected','Capteur d’eau déconnecté','مستشعر المياه مفصول'],
  invalid_measurement:['Invalid water measurement','Mesure d’eau invalide','قياس المياه غير صالح'],
  frozen_sensor:['Frozen sensor values','Valeurs du capteur figées','قراءات المستشعر ثابتة'],
  low_battery:['Low battery','Batterie faible','بطارية منخفضة'],
  power_interruption:['External power interrupted','Alimentation secteur interrompue','انقطاع التغذية الخارجية'],
  communication_loss:['Station communication lost','Communication de la station perdue','انقطع الاتصال بالمحطة'],
  communication_restored:['Station communication restored','Communication de la station rétablie','استُعيد الاتصال بالمحطة'],
  firmware_restart:['Firmware restarted','Redémarrage du firmware','إعادة تشغيل البرنامج الثابت'],
  prediction_unavailable:['Prediction unavailable','Prévision indisponible','التوقع غير متاح']
}
