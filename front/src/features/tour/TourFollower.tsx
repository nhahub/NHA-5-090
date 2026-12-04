import React, { useCallback, useEffect, useRef, useState } from 'react'

import { ApiClient, ApiHttpError, fetchTourProgress, updateTourProgress } from '../../api/client'

type Locale = 'ar' | 'en'

interface MapPosition {
  status: 'approved' | 'unavailable'
}

interface TourStop {
  order: number
  place_id: string
  name: string
  map_position: MapPosition
}

interface TourSummary {
  tour_id: string
  name: string
  duration_minutes: number
  interests: string[]
  updated_at: string
  is_stale: boolean
}

interface TourDetail extends TourSummary {
  stops: TourStop[]
}

interface ListResponse {
  items: TourSummary[]
  next_cursor: string | null
}

interface DetailResponse {
  requested_locale: Locale
  locale: Locale
  locale_status: 'available' | 'other_locale_only'
  tour: TourDetail
}

const COPY = {
  en: {
    heading: 'Follow a tour',
    intro: 'Pick an authored tour, then mark each stop as you reach it.',
    language: 'Language',
    choose: 'Tour',
    minutes: 'min',
    stops: 'Stops',
    progress: (done: number, total: number) => `${done} of ${total} stops`,
    mark: 'Mark as visited',
    undo: 'Remove mark',
    visited: 'Visited',
    noPosition: 'Map position is not available for this stop.',
    complete: 'Tour complete. You have marked every stop.',
    localOnly: 'Progress is kept in this browser for the current visit.',
    otherLocale: 'Shown in another language; no approved translation is published for this tour.',
    stale: 'This tour record has not been updated recently.',
    empty: 'No approved tours are available.',
    failed: 'The tours could not be loaded. Please try again.',
    loading: 'Loading approved tours…',
  },
  ar: {
    heading: 'اتبع جولة',
    intro: 'اختر جولة معتمدة، ثم علّم كل محطة عند وصولك إليها.',
    language: 'اللغة',
    choose: 'الجولة',
    minutes: 'دقيقة',
    stops: 'المحطات',
    progress: (done: number, total: number) => `${done} من ${total} محطات`,
    mark: 'تعليم كمحطة تمت زيارتها',
    undo: 'إزالة العلامة',
    visited: 'تمت الزيارة',
    noPosition: 'موقع الخريطة غير متوفر لهذه المحطة.',
    complete: 'اكتملت الجولة. لقد علّمت جميع المحطات.',
    localOnly: 'يُحفظ التقدم في هذا المتصفح لهذه الزيارة فقط.',
    otherLocale: 'معروضة بلغة أخرى؛ لا توجد ترجمة معتمدة منشورة لهذه الجولة.',
    stale: 'لم يُحدَّث سجل هذه الجولة مؤخرًا.',
    empty: 'لا توجد جولات معتمدة متاحة.',
    failed: 'تعذر تحميل الجولات. يرجى المحاولة مرة أخرى.',
    loading: 'جارٍ تحميل الجولات المعتمدة…',
  },
}

const client = new ApiClient({ baseUrl: '/api/v1' })
const storageKey = (tourId: string): string => `gem-tour-progress-${tourId}`

const readProgress = (tourId: string): number[] => {
  try {
    const raw = window.localStorage.getItem(storageKey(tourId))
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed.filter((value) => typeof value === 'number') : []
  } catch {
    return []
  }
}

const writeProgress = (tourId: string, visited: number[]): void => {
  try {
    window.localStorage.setItem(storageKey(tourId), JSON.stringify(visited))
  } catch {
    return
  }
}

export interface TourFollowerProps {
  isAuthenticated?: boolean
  isFavouriteTour?: (tourId: string) => boolean
  onToggleFavouriteTour?: (tourId: string) => Promise<void> | void
  onUnauthorized?: () => void
}

export const TourFollower: React.FC<TourFollowerProps> = ({
  isAuthenticated = false,
  isFavouriteTour,
  onToggleFavouriteTour,
  onUnauthorized,
}) => {
  const [locale, setLocale] = useState<Locale>('en')
  const [tours, setTours] = useState<TourSummary[]>([])
  const [selected, setSelected] = useState<string>('')
  const [detail, setDetail] = useState<DetailResponse | null>(null)
  const [visited, setVisited] = useState<number[]>([])
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [progressBusy, setProgressBusy] = useState(false)
  const [favBusy, setFavBusy] = useState(false)
  const [syncError, setSyncError] = useState<string | null>(null)
  const localDirtyRef = useRef(false)
  const copy = COPY[locale]

  useEffect(() => {
    let active = true
    setStatus('loading')
    client
      .get<ListResponse>(`/tours?locale=${locale}`)
      .then((result) => {
        if (!active) return
        setTours(result.items)
        setSelected((current) => current || result.items[0]?.tour_id || '')
        setStatus('ready')
      })
      .catch(() => active && setStatus('failed'))
    return () => {
      active = false
    }
  }, [locale])

  useEffect(() => {
    if (!selected) {
      setDetail(null)
      return
    }
    let active = true
    localDirtyRef.current = false
    setSyncError(null)
    client
      .get<DetailResponse>(`/tours/${selected}?locale=${locale}`)
      .then((result) => {
        if (!active) return
        setDetail(result)
        setVisited(readProgress(selected))
        if (isAuthenticated) {
          fetchTourProgress(selected)
            .then((prog) => {
              if (active && !localDirtyRef.current) {
                setVisited(prog.visited_stops)
              }
            })
            .catch((err: unknown) => {
              if (!active) return
              if (err instanceof ApiHttpError && err.status === 401) {
                onUnauthorized?.()
              } else {
                setSyncError('Unable to load saved tour progress.')
              }
            })
        }
      })
      .catch(() => active && setStatus('failed'))
    return () => {
      active = false
    }
  }, [selected, locale, isAuthenticated, onUnauthorized])

  const toggle = useCallback(
    (order: number) => {
      if (progressBusy) return
      localDirtyRef.current = true
      const next = visited.includes(order)
        ? visited.filter((value) => value !== order)
        : [...visited, order].sort((left, right) => left - right)
      setVisited(next)
      writeProgress(selected, next)
      if (isAuthenticated && selected) {
        setProgressBusy(true)
        setSyncError(null)
        updateTourProgress(selected, next)
          .catch((err: unknown) => {
            if (err instanceof ApiHttpError && err.status === 401) {
              onUnauthorized?.()
            } else {
              setSyncError('Unable to save tour progress.')
            }
          })
          .finally(() => setProgressBusy(false))
      }
    },
    [visited, selected, isAuthenticated, progressBusy, onUnauthorized],
  )

  const stops = detail?.tour.stops ?? []
  const done = stops.filter((stop) => visited.includes(stop.order)).length
  const complete = stops.length > 0 && done === stops.length

  return (
    <main className="gem-tour-shell" dir={locale === 'ar' ? 'rtl' : 'ltr'}>
      <section className="chat-card">
        <header className="chat-header">
          <div>
            <p className="eyebrow">Grand Egyptian Museum</p>
            <h1>{copy.heading}</h1>
            <p>{copy.intro}</p>
          </div>
          <label className="locale-control">
            <span>{copy.language}</span>
            <select
              value={locale}
              onChange={(event) => setLocale(event.target.value as Locale)}
              aria-label={copy.language}
            >
              <option value="en">English</option>
              <option value="ar">العربية</option>
            </select>
          </label>
        </header>

        {status === 'loading' && <p className="gem-place-note">{copy.loading}</p>}
        {status === 'failed' && <p className="error-message" role="alert">{copy.failed}</p>}
        {syncError && <p className="error-message" role="alert">{syncError}</p>}

        {status === 'ready' && tours.length === 0 && <p className="gem-place-note">{copy.empty}</p>}

        {status === 'ready' && tours.length > 0 && (
          <label className="character-control">
            <span>{copy.choose}</span>
            <select value={selected} onChange={(event) => setSelected(event.target.value)}>
              {tours.map((tour) => (
                <option key={tour.tour_id} value={tour.tour_id}>
                  {tour.name} · {tour.duration_minutes} {copy.minutes}
                </option>
              ))}
            </select>
          </label>
        )}

        {detail && (
          <section className="gem-tour" aria-label={detail.tour.name}>
            <header className="gem-place-head">
              <p className="gem-eyebrow">{copy.stops}</p>
              <h2 className="gem-place-name">{detail.tour.name}</h2>
              {isAuthenticated && onToggleFavouriteTour && (
                <button
                  type="button"
                  aria-pressed={isFavouriteTour ? isFavouriteTour(detail.tour.tour_id) : false}
                  disabled={favBusy}
                  onClick={async () => {
                    if (favBusy) return
                    setFavBusy(true)
                    setSyncError(null)
                    try {
                      await onToggleFavouriteTour(detail.tour.tour_id)
                    } catch {
                      setSyncError('Unable to update tour favourite.')
                    } finally {
                      setFavBusy(false)
                    }
                  }}
                >
                  {isFavouriteTour && isFavouriteTour(detail.tour.tour_id)
                    ? locale === 'ar'
                      ? 'إزالة الجولة من المفضلة'
                      : 'Saved tour to favourites'
                    : locale === 'ar'
                      ? 'حفظ الجولة في المفضلة'
                      : 'Save tour to favourites'}
                </button>
              )}
            </header>

            {detail.locale_status === 'other_locale_only' && (
              <p className="translation-label">{copy.otherLocale}</p>
            )}
            {detail.tour.is_stale && <p className="translation-label">{copy.stale}</p>}

            <p className="gem-tour-progress" aria-live="polite">
              {copy.progress(done, stops.length)}
            </p>
            <div
              className="gem-progress-track"
              role="progressbar"
              aria-valuenow={done}
              aria-valuemin={0}
              aria-valuemax={stops.length}
            >
              <span
                className="gem-progress-fill"
                style={{ width: stops.length ? `${(done / stops.length) * 100}%` : '0%' }}
              />
            </div>

            {complete && <p className="gem-tour-complete" role="status">{copy.complete}</p>}

            <ol className="gem-stop-list">
              {stops.map((stop) => {
                const isVisited = visited.includes(stop.order)
                return (
                  <li key={stop.place_id} className={isVisited ? 'gem-stop gem-stop-visited' : 'gem-stop'}>
                    <span className="gem-stop-order">{stop.order}</span>
                    <span className="gem-stop-body">
                      <span className="gem-stop-name">{stop.name}</span>
                      {stop.map_position.status === 'unavailable' && (
                        <span className="gem-place-note">{copy.noPosition}</span>
                      )}
                    </span>
                    <span className="gem-stop-actions">
                      {isVisited && <span className="gem-stop-flag">{copy.visited}</span>}
                      <button type="button" className="gem-chip" onClick={() => toggle(stop.order)}>
                        {isVisited ? copy.undo : copy.mark}
                      </button>
                    </span>
                  </li>
                )
              })}
            </ol>

            <p className="gem-place-note gem-place-footnote">{copy.localOnly}</p>
          </section>
        )}
      </section>
    </main>
  )
}
