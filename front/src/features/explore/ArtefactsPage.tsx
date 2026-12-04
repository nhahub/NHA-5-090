import React, { useEffect, useState } from 'react'

import { apiClient } from '../../api/client'
import type { Locale } from '../../i18n'

export interface ArtefactSummary {
  artefact_id: string
  slug: string
  name: string
  era_name: string
  location_name: string
  image_url: string | null
}

interface ArtefactsListResponse {
  items: ArtefactSummary[]
}

export const ArtefactsPage: React.FC<{ locale?: Locale }> = ({ locale = 'en' }) => {
  const [items, setItems] = useState<ArtefactSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(false)
    apiClient
      .getJson<ArtefactsListResponse>(`/v1/artefacts?locale=${locale}`)
      .then((res) => {
        if (active) setItems(res.items || [])
      })
      .catch(() => {
        if (active) setError(true)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [locale])

  return (
    <main dir={locale === 'ar' ? 'rtl' : 'ltr'} style={{ background: 'var(--gem-bg, #faf6ee)', padding: '1rem' }}>
      <section style={{ maxWidth: '900px', margin: '0 auto' }}>
        <h1 style={{ fontFamily: 'var(--gem-serif, Georgia, serif)', color: 'var(--gem-navy, #1e3a5a)' }}>
          {locale === 'ar' ? 'القطع الأثرية' : 'Artefacts'}
        </h1>
        {loading && <p>Loading artefacts...</p>}
        {error && <p role="alert">Unable to load artefacts.</p>}
        {!loading && !error && items.length === 0 && <p>No artefacts available.</p>}
        <div style={{ display: 'grid', gap: '1rem', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))' }}>
          {items.map((item) => (
            <article
              key={item.artefact_id}
              style={{
                background: 'var(--gem-surface, #ffffff)',
                border: '1px solid var(--gem-border, #e4dac6)',
                borderRadius: 'var(--gem-radius, 10px)',
                padding: '1rem',
              }}
            >
              {item.image_url ? (
                <img
                  src={item.image_url}
                  alt={item.name}
                  style={{ width: '100%', height: '180px', objectFit: 'cover', borderRadius: '6px' }}
                />
              ) : (
                <div
                  style={{
                    width: '100%',
                    height: '180px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    background: 'var(--gem-bg-alt, #f3ece0)',
                    color: 'var(--gem-ink-muted, #5d5546)',
                    borderRadius: '6px',
                  }}
                >
                  {locale === 'ar' ? 'لا توجد صورة متاحة' : 'No image available'}
                </div>
              )}
              <h2 style={{ fontFamily: 'var(--gem-serif, Georgia, serif)', fontSize: '1.1rem', margin: '0.75rem 0 0.25rem' }}>
                {item.name}
              </h2>
              <p style={{ margin: 0, color: 'var(--gem-ink-muted, #5d5546)', fontSize: '0.9rem' }}>
                {item.era_name} · {item.location_name}
              </p>
            </article>
          ))}
        </div>
      </section>
    </main>
  )
}
