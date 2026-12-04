import { useEffect, useMemo, useState } from 'react'
import { ApiClient } from '../../api/client'
import type { Locale } from '../../i18n'

const api = new ApiClient({ baseUrl: '/api/v1' })
type Place = { place_id: string; name: string; category: string; area_id?: string | null; room_code?: string | null; description?: string | null; map_position: { status: 'approved' | 'unavailable'; map_x?: number; map_y?: number } }
type Response = { items: Place[]; categories?: string[] }
const copy = {
  en: { eyebrow: 'Museum guide', title: 'Explore the museum map', intro: 'Find galleries and visitor places. Browse the same results as a keyboard accessible list.', search: 'Search places', category: 'Category', all: 'All categories', loading: 'Loading places…', error: 'Places could not be loaded. Try again.', empty: 'No approved places are available yet.', count: 'places', unavailable: 'Map position unavailable', room: 'Room', map: 'Map preview', noMap: 'Verified map positions will appear here when available.', retry: 'Retry' },
  ar: { eyebrow: 'دليل المتحف', title: 'استكشف خريطة المتحف', intro: 'ابحث عن القاعات وأماكن الزيارة. يمكنك استعراض النتائج نفسها في قائمة سهلة الاستخدام بلوحة المفاتيح.', search: 'ابحث عن مكان', category: 'الفئة', all: 'كل الفئات', loading: 'جارٍ تحميل الأماكن…', error: 'تعذر تحميل الأماكن. حاول مرة أخرى.', empty: 'لا توجد أماكن معتمدة متاحة حتى الآن.', count: 'أماكن', unavailable: 'موقع الخريطة غير متاح', room: 'القاعة', map: 'معاينة الخريطة', noMap: 'ستظهر المواقع المعتمدة عند توفرها.', retry: 'إعادة المحاولة' },
} as const

export function MapExplorer(): JSX.Element {
  const [locale, setLocale] = useState<Locale>('en'); const [query, setQuery] = useState(''); const [category, setCategory] = useState('')
  const [items, setItems] = useState<Place[]>([]); const [state, setState] = useState<'loading'|'ready'|'error'>('loading'); const [reload, setReload] = useState(0)
  useEffect(() => { const controller = new AbortController(); setState('loading'); const params = new URLSearchParams({ locale }); if (query.trim()) params.set('q', query.trim()); if (category) params.set('category', category)
    api.get<Response>(`/places?${params}`).then(r => { if (!controller.signal.aborted) { setItems(r.items); setState('ready') } }).catch(() => { if (!controller.signal.aborted) setState('error') }); return () => controller.abort()
  }, [locale, query, category, reload])
  const categories = useMemo(() => [...new Set(items.map(p => p.category))], [items]); const t = copy[locale]
  return <main className="uc-shell" dir={locale === 'ar' ? 'rtl' : 'ltr'} lang={locale}>
    <header className="uc-header"><div><p className="eyebrow">{t.eyebrow} · UC-2</p><h1>{t.title}</h1><p>{t.intro}</p></div><label className="locale-control">Language<select value={locale} onChange={e => setLocale(e.target.value as Locale)}><option value="en">English</option><option value="ar">العربية</option></select></label></header>
    <section className="uc-toolbar" aria-label={locale === 'ar' ? 'البحث والتصفية' : 'Search and filters'}><label>{t.search}<input type="search" value={query} onChange={e => setQuery(e.target.value)} /></label><label>{t.category}<select value={category} onChange={e => setCategory(e.target.value)}><option value="">{t.all}</option>{categories.map(c => <option key={c}>{c}</option>)}</select></label></section>
    <section className="uc-map-layout"><div className="uc-map-placeholder" aria-label={t.map}><span aria-hidden="true">⌖</span><p>{t.noMap}</p></div><section className="uc-list" aria-label={locale === 'ar' ? 'الأماكن' : 'Places'}><h2>{state === 'ready' ? `${items.length} ${t.count}` : t.count}</h2>{state === 'loading' && <p role="status">{t.loading}</p>}{state === 'error' && <div role="alert">{t.error}<button onClick={() => setReload(n => n + 1)}>{t.retry}</button></div>}{state === 'ready' && !items.length && <p>{t.empty}</p>}<ul>{items.map(p => <li key={p.place_id} className="uc-place-card"><h3>{p.name}</h3><p>{p.category}{p.room_code ? ` · ${t.room} ${p.room_code}` : ''}</p>{p.description && <p>{p.description}</p>}{p.map_position.status !== 'approved' && <p className="uc-unavailable">{t.unavailable}</p>}</li>)}</ul></section></section>
  </main>
}
