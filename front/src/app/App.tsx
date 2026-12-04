
import React, { useEffect, useState } from 'react'

import { addFavourite, fetchMe, removeFavourite } from '../api/client'
import type { FavouriteItem, MeResponse } from '../api/client'
import { AccountPage } from '../features/auth'
import { Chat } from '../features/chat'
import { Home } from '../features/home'
import { MapExplorer } from '../features/map'
import { Explore } from '../features/explore'
import { PlaceDetailPage } from '../features/places'
import { TourFollower } from '../features/tour'
import { i18nConfig } from '../i18n'
import type { Locale } from '../i18n'

import './app.css'

type View = 'home' | 'map' | 'explore' | 'concierge' | 'tours' | 'account'

const TABS: Array<{ id: View; label: string }> = [
  { id: 'home', label: 'Home' },
  { id: 'map', label: 'Museum map' },
  { id: 'explore', label: 'Artefacts & eras' },
  { id: 'concierge', label: 'Concierge' },
  { id: 'tours', label: 'Tours' },
  { id: 'account', label: 'Account' },
]

export const App: React.FC = () => {
  const [view, setView] = useState<View>('home')
  const [locale, setLocale] = useState<Locale>(i18nConfig.defaultLocale)
  const [selectedPlaceId, setSelectedPlaceId] = useState<string | null>(null)
  const [user, setUser] = useState<MeResponse | null>(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [favourites, setFavourites] = useState<FavouriteItem[]>([])

  useEffect(() => {
    let cancelled = false

    fetchMe()
      .then((me) => {
        if (cancelled) return
        setUser(me)
        setLocale(me.locale)
      })
      .catch(() => {
        if (!cancelled) setUser(null)
      })
      .finally(() => {
        if (!cancelled) setAuthLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [])

  const handleTogglePlaceFavourite = async (placeId: string) => {
    const exists = favourites.some(
      (f) => f.kind === 'place' && f.item_id === placeId,
    )

    if (exists) {
      await removeFavourite('place', placeId)
      setFavourites((prev) =>
        prev.filter((f) => !(f.kind === 'place' && f.item_id === placeId)),
      )
    } else {
      await addFavourite('place', placeId)
      setFavourites((prev) => [...prev, { kind: 'place', item_id: placeId }])
    }
  }

  const handleToggleTourFavourite = async (tourId: string) => {
    const exists = favourites.some(
      (f) => f.kind === 'tour' && f.item_id === tourId,
    )

    if (exists) {
      await removeFavourite('tour', tourId)
      setFavourites((prev) =>
        prev.filter((f) => !(f.kind === 'tour' && f.item_id === tourId)),
      )
    } else {
      await addFavourite('tour', tourId)
      setFavourites((prev) => [...prev, { kind: 'tour', item_id: tourId }])
    }
  }

  const handleUnauthorized = () => {
    setUser(null)
    setFavourites([])
  }

  return (
    <div className="gem-app">
      <nav className="gem-nav" aria-label="Sections">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={
              selectedPlaceId === null && view === tab.id
                ? 'gem-nav-tab gem-nav-tab-active'
                : 'gem-nav-tab'
            }
            aria-current={
              selectedPlaceId === null && view === tab.id ? 'page' : undefined
            }
            onClick={() => {
              setSelectedPlaceId(null)
              setView(tab.id)
            }}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {selectedPlaceId !== null ? (
        <PlaceDetailPage
          placeId={selectedPlaceId}
          locale={locale}
          onSelectPlace={(id) => setSelectedPlaceId(id)}
          onBack={() => setSelectedPlaceId(null)}
          isAuthenticated={user !== null}
          isFavourite={favourites.some(
            (f) => f.kind === 'place' && f.item_id === selectedPlaceId,
          )}
          onToggleFavourite={handleTogglePlaceFavourite}
        />
      ) : (
        <>
          {view === 'home' && <Home />}
          {view === 'map' && <MapExplorer />}
          {view === 'explore' && <Explore />}
          {view === 'concierge' && <Chat />}

          {view === 'tours' && (
            <TourFollower
              isAuthenticated={user !== null}
              isFavouriteTour={(tourId) =>
                favourites.some(
                  (f) => f.kind === 'tour' && f.item_id === tourId,
                )
              }
              onToggleFavouriteTour={handleToggleTourFavourite}
              onUnauthorized={handleUnauthorized}
            />
          )}

          {view === 'account' && (
            <AccountPage
              user={user}
              authLoading={authLoading}
              locale={locale}
              onLocaleChange={setLocale}
              onSignedOut={handleUnauthorized}
              onSelectPlace={(id) => setSelectedPlaceId(id)}
              onFavouritesChange={setFavourites}
            />
          )}
        </>
      )}
    </div>
  )
}
