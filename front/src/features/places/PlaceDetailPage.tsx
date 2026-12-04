import React, { useEffect, useState } from 'react'

import { ApiHttpError, fetchPlace } from '../../api/client'
import type { PlaceResponse } from '../../api/client'
import type { Locale } from '../../i18n'

export interface PlaceDetailPageProps {
  placeId: string
  locale: Locale
  onSelectPlace: (placeId: string) => void
  onBack: () => void
  isAuthenticated?: boolean
  isFavourite?: boolean
  onToggleFavourite?: (placeId: string) => Promise<void> | void
}

type LoadState =
  | { status: 'loading' }
  | { status: 'loaded'; data: PlaceResponse }
  | { status: 'not_found'; requestId?: string }
  | { status: 'service_unavailable'; requestId?: string }
  | { status: 'validation_error'; message: string; requestId?: string }
  | { status: 'network_error' }

const COPY: Record<
  Locale,
  {
    loading: string
    back: string
    categoryLabel: string
    descriptionLabel: string
    locationLabel: string
    positionUnavailable: string
    coordinatesLabel: string
    updatedLabel: string
    nearbyHeading: string
    noNearby: string
    otherLocaleNotice: (actual: Locale) => string
    notFoundTitle: string
    notFoundBody: string
    unavailableTitle: string
    unavailableBody: string
    validationTitle: string
    networkTitle: string
    requestIdLabel: string
  }
> = {
  en: {
    loading: 'Loading place details...',
    back: 'Back',
    categoryLabel: 'Category',
    descriptionLabel: 'Description',
    locationLabel: 'Map position',
    positionUnavailable: 'Map position is not available.',
    coordinatesLabel: 'Approved coordinates',
    updatedLabel: 'Last updated',
    nearbyHeading: 'Nearby places',
    noNearby: 'No nearby places listed.',
    otherLocaleNotice: (actual) =>
      `Approved content is currently available only in ${actual === 'ar' ? 'Arabic' : 'English'}.`,
    notFoundTitle: 'Place not found',
    notFoundBody: 'This place could not be found or is not available.',
    unavailableTitle: 'Service temporarily unavailable',
    unavailableBody: 'The place service is temporarily unavailable. Please try again later.',
    validationTitle: 'Invalid request',
    networkTitle: 'Network error',
    requestIdLabel: 'Request ID',
  },
  ar: {
    loading: 'جاري تحميل تفاصيل المكان...',
    back: 'رجوع',
    categoryLabel: 'الفئة',
    descriptionLabel: 'الوصف',
    locationLabel: 'الموقع على الخريطة',
    positionUnavailable: 'الموقع على الخريطة غير متاح.',
    coordinatesLabel: 'الإحداثيات المعتمدة',
    updatedLabel: 'آخر تحديث',
    nearbyHeading: 'أماكن قريبة',
    noNearby: 'لا توجد أماكن قريبة مدرجة.',
    otherLocaleNotice: (actual) =>
      `المحتوى المعتمد متاح حالياً باللغة ${actual === 'ar' ? 'العربية' : 'الإنجليزية'} فقط.`,
    notFoundTitle: 'المكان غير موجود',
    notFoundBody: 'تعذر العثور على هذا المكان أو أنه غير متاح حالياً.',
    unavailableTitle: 'الخدمة غير متاحة مؤقتاً',
    unavailableBody: 'خدمة الأماكن غير متاحة مؤقتاً. يرجى المحاولة لاحقاً.',
    validationTitle: 'طلب غير صالح',
    networkTitle: 'خطأ في الشبكة',
    requestIdLabel: 'معرّف الطلب',
  },
}

export const PlaceDetailPage: React.FC<PlaceDetailPageProps> = ({
  placeId,
  locale,
  onSelectPlace,
  onBack,
  isAuthenticated = false,
  isFavourite = false,
  onToggleFavourite,
}) => {
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [favBusy, setFavBusy] = useState(false)
  const t = COPY[locale]
  const dir = locale === 'ar' ? 'rtl' : 'ltr'

  useEffect(() => {
    let cancelled = false
    setState({ status: 'loading' })

    fetchPlace(placeId, locale)
      .then((data) => {
        if (!cancelled) {
          setState({ status: 'loaded', data })
        }
      })
      .catch((err: unknown) => {
        if (cancelled) return
        if (err instanceof ApiHttpError) {
          if (err.status === 404 || err.code === 'not_found') {
            setState({ status: 'not_found', requestId: err.requestId })
          } else if (err.status === 503 || err.code === 'service_unavailable') {
            setState({ status: 'service_unavailable', requestId: err.requestId })
          } else if (err.status === 422) {
            setState({ status: 'validation_error', message: err.message, requestId: err.requestId })
          } else {
            setState({ status: 'service_unavailable', requestId: err.requestId })
          }
          return
        }
        setState({ status: 'network_error' })
      })

    return () => {
      cancelled = true
    }
  }, [placeId, locale])

  const cardStyle: React.CSSProperties = {
    background: 'var(--gem-surface, #ffffff)',
    border: '1px solid var(--gem-border, #e4dac6)',
    borderRadius: 'var(--gem-radius, 10px)',
    padding: '1.25rem',
    maxWidth: '760px',
    margin: '1rem auto',
    color: 'var(--gem-ink, #1b1b1d)',
    fontFamily: 'var(--gem-sans, sans-serif)',
  }

  return (
    <main dir={dir} lang={locale} style={{ background: 'var(--gem-bg, #faf6ee)', padding: '1rem' }}>
      <div style={{ maxWidth: '760px', margin: '0 auto 0.75rem' }}>
        <button
          type="button"
          onClick={onBack}
          style={{
            background: 'var(--gem-surface, #ffffff)',
            border: '1px solid var(--gem-border-strong, #cdbfa4)',
            borderRadius: 'var(--gem-radius-sm, 6px)',
            padding: '0.4rem 0.85rem',
            cursor: 'pointer',
            color: 'var(--gem-navy, #1e3a5a)',
            fontWeight: 600,
          }}
        >
          {t.back}
        </button>
      </div>

      {state.status === 'loading' && (
        <section style={cardStyle} aria-busy="true">
          <p>{t.loading}</p>
        </section>
      )}

      {state.status === 'not_found' && (
        <section
          role="alert"
          style={{
            ...cardStyle,
            background: 'var(--gem-block-bg, #f8dcd8)',
            color: 'var(--gem-block-ink, #9b2c2c)',
          }}
        >
          <h1 style={{ fontFamily: 'var(--gem-serif, Georgia, serif)', marginTop: 0 }}>
            {t.notFoundTitle}
          </h1>
          <p>{t.notFoundBody}</p>
          {state.requestId && (
            <p style={{ fontFamily: 'var(--gem-mono, monospace)', fontSize: '0.85rem' }}>
              {t.requestIdLabel}: {state.requestId}
            </p>
          )}
        </section>
      )}

      {state.status === 'service_unavailable' && (
        <section
          role="alert"
          style={{
            ...cardStyle,
            background: 'var(--gem-block-bg, #f8dcd8)',
            color: 'var(--gem-block-ink, #9b2c2c)',
          }}
        >
          <h1 style={{ fontFamily: 'var(--gem-serif, Georgia, serif)', marginTop: 0 }}>
            {t.unavailableTitle}
          </h1>
          <p>{t.unavailableBody}</p>
          {state.requestId && (
            <p style={{ fontFamily: 'var(--gem-mono, monospace)', fontSize: '0.85rem' }}>
              {t.requestIdLabel}: {state.requestId}
            </p>
          )}
        </section>
      )}

      {state.status === 'validation_error' && (
        <section
          role="alert"
          style={{
            ...cardStyle,
            background: 'var(--gem-block-bg, #f8dcd8)',
            color: 'var(--gem-block-ink, #9b2c2c)',
          }}
        >
          <h1 style={{ fontFamily: 'var(--gem-serif, Georgia, serif)', marginTop: 0 }}>
            {t.validationTitle}
          </h1>
          <p>{state.message}</p>
        </section>
      )}

      {state.status === 'network_error' && (
        <section
          role="alert"
          style={{
            ...cardStyle,
            background: 'var(--gem-block-bg, #f8dcd8)',
            color: 'var(--gem-block-ink, #9b2c2c)',
          }}
        >
          <h1 style={{ fontFamily: 'var(--gem-serif, Georgia, serif)', marginTop: 0 }}>
            {t.networkTitle}
          </h1>
          <p>{t.unavailableBody}</p>
        </section>
      )}

      {state.status === 'loaded' && (
        <article style={cardStyle}>
          {state.data.locale_status === 'other_locale_only' && (
            <div
              role="status"
              style={{
                background: 'var(--gem-caution-bg, #fbf0d6)',
                color: 'var(--gem-caution-ink, #8a6626)',
                borderRadius: 'var(--gem-radius-sm, 6px)',
                padding: '0.6rem 0.85rem',
                marginBottom: '1rem',
              }}
            >
              {t.otherLocaleNotice(state.data.locale)}
            </div>
          )}

          <h1
            style={{
              fontFamily: 'var(--gem-serif, Georgia, serif)',
              color: 'var(--gem-navy, #1e3a5a)',
              marginTop: 0,
            }}
          >
            {state.data.place.name}
          </h1>
          {isAuthenticated && onToggleFavourite && (
            <button
              type="button"
              aria-pressed={isFavourite}
              disabled={favBusy}
              onClick={async () => {
                if (favBusy) return
                setFavBusy(true)
                try {
                  await onToggleFavourite(state.data.place.place_id)
                } finally {
                  setFavBusy(false)
                }
              }}
              style={{
                marginBottom: '0.75rem',
                padding: '0.35rem 0.75rem',
                borderRadius: 'var(--gem-radius-sm, 6px)',
                border: '1px solid var(--gem-border-strong, #cdbfa4)',
                background: 'var(--gem-surface, #ffffff)',
                cursor: 'pointer',
              }}
            >
              {isFavourite
                ? locale === 'ar'
                  ? 'إزالة من المفضلة'
                  : 'Saved to favourites'
                : locale === 'ar'
                  ? 'حفظ في المفضلة'
                  : 'Save to favourites'}
            </button>
          )}

          <dl>
            <dt style={{ fontWeight: 600, color: 'var(--gem-ink-muted, #5d5546)' }}>
              {t.categoryLabel}
            </dt>
            <dd style={{ marginInlineStart: 0, marginBottom: '0.75rem' }}>
              {state.data.place.category}
            </dd>

            <dt style={{ fontWeight: 600, color: 'var(--gem-ink-muted, #5d5546)' }}>
              {t.descriptionLabel}
            </dt>
            <dd style={{ marginInlineStart: 0, marginBottom: '0.75rem' }}>
              {state.data.place.description}
            </dd>

            <dt style={{ fontWeight: 600, color: 'var(--gem-ink-muted, #5d5546)' }}>
              {t.locationLabel}
            </dt>
            <dd style={{ marginInlineStart: 0, marginBottom: '0.75rem' }}>
              {state.data.place.map_position.status === 'approved' ? (
                <span style={{ fontFamily: 'var(--gem-mono, monospace)' }}>
                  {t.coordinatesLabel}: {state.data.place.map_position.lat},{' '}
                  {state.data.place.map_position.lng}
                </span>
              ) : (
                <span>{t.positionUnavailable}</span>
              )}
            </dd>

            <dt style={{ fontWeight: 600, color: 'var(--gem-ink-muted, #5d5546)' }}>
              {t.updatedLabel}
            </dt>
            <dd
              style={{
                marginInlineStart: 0,
                marginBottom: '0.75rem',
                fontFamily: 'var(--gem-mono, monospace)',
                fontSize: '0.9rem',
              }}
            >
              {state.data.place.updated_at}
            </dd>
          </dl>

          <section aria-labelledby="nearby-places-heading">
            <h2
              id="nearby-places-heading"
              style={{
                fontFamily: 'var(--gem-serif, Georgia, serif)',
                color: 'var(--gem-navy, #1e3a5a)',
                fontSize: '1.15rem',
              }}
            >
              {t.nearbyHeading}
            </h2>
            {state.data.place.neighbours.length === 0 ? (
              <p>{t.noNearby}</p>
            ) : (
              <ul style={{ paddingInlineStart: '1.25rem', margin: 0 }}>
                {state.data.place.neighbours.map((neighbour) => (
                  <li key={neighbour.place_id} style={{ marginBottom: '0.4rem' }}>
                    <button
                      type="button"
                      onClick={() => onSelectPlace(neighbour.place_id)}
                      style={{
                        background: 'none',
                        border: 'none',
                        padding: 0,
                        color: 'var(--gem-gold-dark, #8a6626)',
                        textDecoration: 'underline',
                        cursor: 'pointer',
                        font: 'inherit',
                      }}
                    >
                      {neighbour.name}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </article>
      )}
    </main>
  )
}
