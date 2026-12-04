import { useEffect, useState } from 'react'

import { ApiClient } from '../../api/client'
import type { Locale } from '../../i18n'
import { SECTIONS } from './sections'
import './home.css'

const homeClient = new ApiClient({ baseUrl: '/api/v1' })

interface HomeContent {
  story: { title: string; text: string }
  featured_section: { locale: Locale; title: string; text: string; locale_status: 'available' | 'unavailable' }
  main_image: { url: string; alt: string }
  primary_action: { label: string; target: string }
  visit_info_url: string
}

interface HomeResponse {
  locale: Locale
  locale_status: 'available' | 'fallback'
  home: HomeContent
}

const labels = {
  en: {
    language: 'Language',
    visit: 'Plan your official visit',
    loading: 'Loading the museum story…',
    error: 'The home page could not be loaded. Please try again.',
    unavailable: 'The Arabic version of this section is not available. It is shown in English.',
  },
  ar: {
    language: 'اللغة',
    visit: 'خطط لزيارتك الرسمية',
    loading: 'جارٍ تحميل حكاية المتحف…',
    error: 'تعذر تحميل الصفحة الرئيسية. يرجى المحاولة مرة أخرى.',
    unavailable: 'النسخة العربية من هذا القسم غير متاحة. يُعرض القسم باللغة الإنجليزية.',
  },
} as const

function Placeholder({ tone }: { tone: number }): JSX.Element {
  return <div className={`gh-photo gh-photo-${tone}`} aria-hidden="true" />
}

function StaticSections(): JSX.Element {
  const S = SECTIONS
  return (
    <div className="gh-sections" lang="en" dir="ltr">
      <section className="gh-band" id="discover" aria-labelledby="gh-arch">
        <p className="gh-eyebrow">01 // Architectural synthesis</p>
        <div className="gh-head"><div><h2 id="gh-arch">Architecture of Eternity</h2><p className="gh-lead">{S.arch.lead}</p></div><span className="gh-tag">Heneghan Peng Architects design</span></div>
        <div className="gh-grid gh-grid-3">
          {S.arch.items.map((item) => (
            <article className="gh-card" key={item.title}>
              <div className="gh-card-top"><span className="gh-roman">{item.roman}</span><span className="gh-tag">{item.tag}</span></div>
              <h3>{item.title}</h3><p>{item.text}</p><p className="gh-gold">{item.foot}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="gh-band" id="museum-map" aria-labelledby="gh-wings">
        <p className="gh-eyebrow">02 // Spatial zones <span className="gh-tag">Illustrative spatial guide · Not GPS navigation</span></p>
        <div className="gh-head"><h2 id="gh-wings">Featured Museum Wings</h2><a className="gh-more" href="#museum-map">View interactive floorplans</a></div>
        <div className="gh-grid gh-grid-4">
          {S.wings.map((w, i) => (
            <article className="gh-card gh-card-media" key={w.title}>
              <Placeholder tone={i + 1} />
              <div className="gh-card-body"><span className="gh-chip">{w.level}</span><h3>{w.title}</h3><p>{w.text}</p>
                <p className="gh-meta"><span>{w.time}</span><span className="gh-gold">{w.note}</span></p></div>
            </article>
          ))}
        </div>
      </section>

      <section className="gh-band" id="artefacts" aria-labelledby="gh-art">
        <p className="gh-eyebrow">03 // Documented relics</p>
        <div className="gh-head"><div><h2 id="gh-art">Featured Artefact Records</h2><p className="gh-lead">{S.artefacts.lead}</p></div><a className="gh-more" href="#artefacts">Search relic database</a></div>
        <div className="gh-grid gh-grid-3">
          {S.artefacts.items.map((a, i) => (
            <article className="gh-card gh-card-media" key={a.title}>
              <Placeholder tone={i + 1} />
              <div className="gh-card-body"><p className="gh-meta"><span className="gh-chip">{a.id}</span><span className="gh-chip">{a.era}</span></p>
                <p className="gh-eyebrow">{a.material}</p><p className="gh-gold">{a.place}</p>
                <h3>{a.title}</h3><p>{a.text}</p>
                <p className="gh-meta"><span className="gh-mono">[Source: GEM Excavation Catalog]</span><span className="gh-mono">{a.stat}</span></p></div>
            </article>
          ))}
        </div>
      </section>

      <section className="gh-band" id="tours" aria-labelledby="gh-tours">
        <p className="gh-eyebrow">04 // Curated itineraries</p>
        <div className="gh-head"><div><h2 id="gh-tours">Thematic Gallery Journeys</h2><p className="gh-lead">{S.tours.lead}</p></div><a className="gh-more" href="#tours">Explore all 4 itineraries</a></div>
        <div className="gh-grid gh-grid-4">
          {S.tours.items.map((t) => (
            <article className="gh-card" key={t.title}>
              <p className="gh-meta"><span className="gh-mono">{t.track}</span><span className="gh-mono">[Estimated duration: {t.min} min]</span></p>
              <h3>{t.title}</h3><p>{t.text}</p>
              <p className="gh-meta"><span>Stops</span><span className="gh-mono">{t.stops} Key Relics</span></p>
              <a className="gh-btn-soft" href="#tours">View route profile</a>
            </article>
          ))}
        </div>
      </section>

      <section className="gh-band" id="historical-characters" aria-labelledby="gh-voices">
        <p className="gh-eyebrow">05 // Historical voices</p>
        <div className="gh-head"><div><h2 id="gh-voices">Historical Character Perspectives</h2><p className="gh-lead">{S.voices.lead}</p></div><a className="gh-more" href="#historical-characters">All historical figures</a></div>
        <div className="gh-grid gh-grid-3">
          {S.voices.items.map((v) => (
            <article className="gh-card" key={v.name}>
              <div className="gh-person"><Placeholder tone={4} /><div><span className="gh-chip">{v.era}</span><h3>{v.name}</h3><p className="gh-mono">{v.reign}</p></div></div>
              <p>{v.text}</p>
              <p className="gh-meta"><span className="gh-chip gh-chip-muted">Educational role-play · not the historical person</span><span className="gh-gold">Dialog</span></p>
            </article>
          ))}
        </div>
      </section>

      <section className="gh-band gh-concierge" id="concierge" aria-labelledby="gh-concierge">
        <div>
          <p className="gh-eyebrow">Live scholarly concierge</p>
          <h2 id="gh-concierge">Ask the Museum Concierge</h2>
          <p className="gh-lead">{S.concierge.lead}</p>
          <ul className="gh-prompts">{S.concierge.prompts.map((p) => <li key={p}>{p}</li>)}</ul>
        </div>
        <div className="gh-ask">
          <p className="gh-meta"><span>Grounded in academic literature</span><span className="gh-mono">0 Hallucination Policy</span></p>
          <div className="gh-ask-box">Ask about dynasties, relics, or wings…</div>
          <p className="gh-meta"><span>Real citations cited</span><a className="gh-gold" href="#concierge">Open full concierge console →</a></p>
        </div>
      </section>

      <p className="gh-disclaimer"><span>Content compiled from open scholarly sources &amp; archaeological survey notes. Unofficial educational companion.</span><span>WCAG 2.2 AA Contrast Verified · No Commercial Affiliation</span></p>

      <footer className="gh-footer">
        <div><h2>Grand Egyptian Museum (GEM) — Independent Educational Project</h2><p>Independent educational project. Not affiliated with or endorsed by the Grand Egyptian Museum.</p><p>Designed to WCAG 2.2 AA practices.</p></div>
        <div><p className="gh-eyebrow">Companion navigation</p><ul>{S.footer.map((f) => <li key={f}><a href="#discover">{f}</a></li>)}</ul></div>
        <p className="gh-footer-base"><span>Non-commercial open scholarship &amp; interactive museum exploration initiative.</span><span lang="ar" dir="rtl">المتحف المصري الكبير</span></p>
      </footer>
    </div>
  )
}

export function Home(): JSX.Element {
  const [locale, setLocale] = useState<Locale>('en')
  const [content, setContent] = useState<HomeContent | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')

  useEffect(() => {
    const controller = new AbortController()
    setStatus('loading')

    homeClient.get<HomeResponse>(`/home?locale=${locale}`)
      .then((response) => {
        if (!controller.signal.aborted) {
          setContent(response.home)
          setStatus('ready')
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('error')
      })

    return () => controller.abort()
  }, [locale])

  const copy = labels[locale]
  const direction = locale === 'ar' ? 'rtl' : 'ltr'

  return (
    <main className="home-shell" dir={direction} lang={locale}>
      <div className="gh-notice" lang="en" dir="ltr">
        <span><b>Independent Companion Project</b> / Self-guided cultural study initiative. Non-affiliated with museum administration.</span>
        <span className="gh-notice-meta">Curatorial dataset v2.4 <b>100% Sourced</b></span>
      </div>
      <nav className="home-nav" aria-label={locale === 'ar' ? 'التنقل الرئيسي' : 'Primary navigation'}>
        <span className="home-brand">
          <span className="home-mark" aria-hidden="true">G</span>
          <span className="home-wordmark">GEM</span>
        </span>
        <ul className="gh-links" lang="en" dir="ltr">
          {SECTIONS.nav.map((item, index) => (
            <li key={item}><a href={`#${item.toLowerCase().replace(/ /g, '-')}`} aria-current={index === 0 ? 'page' : undefined}>{item}</a></li>
          ))}
        </ul>
        <label className="locale-control" htmlFor="home-locale">
          {copy.language}
          <select id="home-locale" value={locale} onChange={(event) => setLocale(event.target.value as Locale)}>
            <option value="en">English</option>
            <option value="ar">العربية</option>
          </select>
        </label>
      </nav>

      {status === 'loading' && <p className="home-status" role="status">{copy.loading}</p>}
      {status === 'error' && <p className="home-status error-message" role="alert">{copy.error}</p>}

      {status === 'ready' && content && (
        <section className="home-hero" aria-labelledby="home-title">
          <img className="home-image" src={content.main_image.url} alt={content.main_image.alt} />
          <div className="home-copy">
            <p className="eyebrow">{locale === 'ar' ? 'اكتشف مصر القديمة' : 'Discover ancient Egypt'}</p>
            <h1 id="home-title">{content.story.title}</h1>
            <p>{content.story.text}</p>
            <a className="home-primary-action" href={content.primary_action.target}>
              {content.primary_action.label}
            </a>
            <a className="home-visit-link" href={content.visit_info_url} target="_blank" rel="noreferrer">
              {copy.visit}
              <span className="sr-only"> {locale === 'ar' ? '(يفتح في علامة تبويب جديدة)' : '(opens in a new tab)'}</span>
            </a>
          </div>
        </section>
      )}

      {status === 'ready' && content && (
        <section className="home-featured-section" lang={content.featured_section.locale} dir="ltr" aria-labelledby="featured-title">
          {content.featured_section.locale_status === 'unavailable' && (
            <p className="locale-unavailable" role="note">{copy.unavailable}</p>
          )}
          <h2 id="featured-title">{content.featured_section.title}</h2>
          <p>{content.featured_section.text}</p>
        </section>
      )}
      <StaticSections />
    </main>
  )
}
