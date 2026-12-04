import React, { useEffect, useState } from 'react'

import {
  ApiHttpError,
  fetchConversation,
  fetchConversations,
  fetchFavourites,
  removeFavourite,
  signOut,
  updatePreferences,
} from '../../api/client'
import type { FavouriteItem, FavouriteKind, MeResponse } from '../../api/client'
import type { Locale } from '../../i18n'

export interface AccountPageProps {
  user: MeResponse | null
  authLoading: boolean
  locale: Locale
  onLocaleChange: (locale: Locale) => void
  onSignedOut: () => void
  onSelectPlace?: (placeId: string) => void
  onFavouritesChange?: (items: FavouriteItem[]) => void
}

const COPY: Record<
  Locale,
  {
    signedOutTitle: string
    signedOutBody: string
    signInButton: string
    loading: string
    accountTitle: string
    languageLabel: string
    favouritesHeading: string
    emptyFavourites: string
    removeFavourite: string
    conversationsHeading: string
    emptyConversations: string
    openConversation: string
    selectedConversation: string
    signOutButton: string
    signingOut: string
    errorPrefix: string
    sessionExpired: string
  }
> = {
  en: {
    signedOutTitle: 'Visitor Account',
    signedOutBody:
      'Sign in or create an account securely through our identity provider to save favourites, tour progress, language preferences, and conversations.',
    signInButton: 'Sign in / Create account',
    loading: 'Loading account...',
    accountTitle: 'Your Account',
    languageLabel: 'Preferred language',
    favouritesHeading: 'Saved Favourites',
    emptyFavourites: 'No saved favourites yet.',
    removeFavourite: 'Remove',
    conversationsHeading: 'Saved Conversations',
    emptyConversations: 'No saved conversations yet.',
    openConversation: 'Open',
    selectedConversation: 'Selected conversation',
    signOutButton: 'Sign out',
    signingOut: 'Signing out...',
    errorPrefix: 'Unable to load account data',
    sessionExpired: 'Your session has expired. Please sign in again.',
  },
  ar: {
    signedOutTitle: 'حساب الزائر',
    signedOutBody:
      'سجّل الدخول أو أنشئ حساباً بأمان عبر مزوّد الهوية لحفظ المفضلة وتقدّم الجولات وتفضيلات اللغة والمحادثات.',
    signInButton: 'تسجيل الدخول / إنشاء حساب',
    loading: 'جاري تحميل الحساب...',
    accountTitle: 'حسابك',
    languageLabel: 'اللغة المفضلة',
    favouritesHeading: 'المفضلة المحفوظة',
    emptyFavourites: 'لا توجد عناصر مفضلة محفوظة بعد.',
    removeFavourite: 'إزالة',
    conversationsHeading: 'المحادثات المحفوظة',
    emptyConversations: 'لا توجد محادثات محفوظة بعد.',
    openConversation: 'فتح',
    selectedConversation: 'المحادثة المحددة',
    signOutButton: 'تسجيل الخروج',
    signingOut: 'جاري تسجيل الخروج...',
    errorPrefix: 'تعذر تحميل بيانات الحساب',
    sessionExpired: 'انتهت صلاحية الجلسة. يرجى تسجيل الدخول مرة أخرى.',
  },
}

export const AccountPage: React.FC<AccountPageProps> = ({
  user,
  authLoading,
  locale,
  onLocaleChange,
  onSignedOut,
  onSelectPlace,
  onFavouritesChange,
}) => {
  const [favourites, setFavourites] = useState<FavouriteItem[]>([])
  const [conversations, setConversations] = useState<string[]>([])
  const [openedConvId, setOpenedConvId] = useState<string | null>(null)
  const [dataLoading, setDataLoading] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const t = COPY[locale]
  const dir = locale === 'ar' ? 'rtl' : 'ltr'

  useEffect(() => {
    if (!user) {
      setFavourites([])
      setConversations([])
      setOpenedConvId(null)
      return
    }
    let cancelled = false
    setDataLoading(true)
    setError(null)
    Promise.all([fetchFavourites(), fetchConversations()])
      .then(([favRes, convRes]) => {
        if (cancelled) return
        setFavourites(favRes.items)
        onFavouritesChange?.(favRes.items)
        setConversations(convRes.conversations)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        if (err instanceof ApiHttpError && err.status === 401) {
          setError(t.sessionExpired)
          onSignedOut()
          return
        }
        setError(t.errorPrefix)
      })
      .finally(() => {
        if (!cancelled) setDataLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [user, t.errorPrefix, t.sessionExpired, onSignedOut, onFavouritesChange])

  const handleRemoveFavourite = async (kind: FavouriteKind, itemId: string) => {
    try {
      await removeFavourite(kind, itemId)
      const next = favourites.filter((f) => !(f.kind === kind && f.item_id === itemId))
      setFavourites(next)
      onFavouritesChange?.(next)
    } catch (err: unknown) {
      if (err instanceof ApiHttpError && err.status === 401) {
        onSignedOut()
      } else {
        setError(t.errorPrefix)
      }
    }
  }

  const handleLocaleSelect = async (nextLocale: Locale) => {
    try {
      await updatePreferences(nextLocale)
      onLocaleChange(nextLocale)
    } catch (err: unknown) {
      if (err instanceof ApiHttpError && err.status === 401) {
        onSignedOut()
      } else {
        setError(t.errorPrefix)
      }
    }
  }

  const handleOpenConversation = async (convId: string) => {
    try {
      const detail = await fetchConversation(convId)
      setOpenedConvId(detail.conversation_id)
    } catch (err: unknown) {
      if (err instanceof ApiHttpError && err.status === 401) {
        onSignedOut()
      } else {
        setError(t.errorPrefix)
      }
    }
  }

  const handleSignOut = async () => {
    setSigningOut(true)
    try {
      await signOut()
    } finally {
      setSigningOut(false)
      onSignedOut()
    }
  }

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
      {authLoading ? (
        <section style={cardStyle} aria-busy="true">
          <p>{t.loading}</p>
        </section>
      ) : !user ? (
        <section style={cardStyle}>
          <h1 style={{ fontFamily: 'var(--gem-serif, Georgia, serif)', marginTop: 0 }}>
            {t.signedOutTitle}
          </h1>
          <p>{t.signedOutBody}</p>
          {error && (
            <p role="alert" style={{ color: 'var(--gem-block-ink, #9b2c2c)' }}>
              {error}
            </p>
          )}
          <a
            href="/api/v1/auth/login?return_to=/"
            style={{
              display: 'inline-block',
              background: 'var(--gem-navy, #1e3a5a)',
              color: '#ffffff',
              padding: '0.6rem 1.1rem',
              borderRadius: 'var(--gem-radius-sm, 6px)',
              textDecoration: 'none',
              fontWeight: 600,
            }}
          >
            {t.signInButton}
          </a>
        </section>
      ) : (
        <article style={cardStyle}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h1 style={{ fontFamily: 'var(--gem-serif, Georgia, serif)', marginTop: 0 }}>
              {user.display_name}
            </h1>
            <button
              type="button"
              disabled={signingOut}
              onClick={handleSignOut}
              style={{
                background: 'var(--gem-surface, #ffffff)',
                border: '1px solid var(--gem-border-strong, #cdbfa4)',
                borderRadius: 'var(--gem-radius-sm, 6px)',
                padding: '0.4rem 0.85rem',
                cursor: 'pointer',
              }}
            >
              {signingOut ? t.signingOut : t.signOutButton}
            </button>
          </div>

          {error && (
            <p role="alert" style={{ color: 'var(--gem-block-ink, #9b2c2c)' }}>
              {error}
            </p>
          )}

          <div style={{ marginBottom: '1rem' }}>
            <label htmlFor="uc11-locale-select" style={{ fontWeight: 600, marginInlineEnd: '0.5rem' }}>
              {t.languageLabel}
            </label>
            <select
              id="uc11-locale-select"
              value={locale}
              onChange={(e) => handleLocaleSelect(e.target.value as Locale)}
            >
              <option value="en">English</option>
              <option value="ar">العربية</option>
            </select>
          </div>

          {dataLoading ? (
            <p aria-busy="true">{t.loading}</p>
          ) : (
            <>
              <section aria-labelledby="uc11-fav-heading" style={{ marginBottom: '1.25rem' }}>
                <h2 id="uc11-fav-heading" style={{ fontFamily: 'var(--gem-serif, Georgia, serif)' }}>
                  {t.favouritesHeading}
                </h2>
                {favourites.length === 0 ? (
                  <p>{t.emptyFavourites}</p>
                ) : (
                  <ul>
                    {favourites.map((fav) => (
                      <li key={`${fav.kind}-${fav.item_id}`} style={{ marginBottom: '0.4rem' }}>
                        <span>
                          {fav.kind}:{' '}
                          {fav.kind === 'place' && onSelectPlace ? (
                            <button
                              type="button"
                              onClick={() => onSelectPlace(fav.item_id)}
                              style={{
                                background: 'none',
                                border: 'none',
                                padding: 0,
                                textDecoration: 'underline',
                                cursor: 'pointer',
                              }}
                            >
                              {fav.item_id}
                            </button>
                          ) : (
                            fav.item_id
                          )}
                        </span>{' '}
                        <button
                          type="button"
                          onClick={() => handleRemoveFavourite(fav.kind, fav.item_id)}
                        >
                          {t.removeFavourite}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section aria-labelledby="uc11-conv-heading">
                <h2 id="uc11-conv-heading" style={{ fontFamily: 'var(--gem-serif, Georgia, serif)' }}>
                  {t.conversationsHeading}
                </h2>
                {conversations.length === 0 ? (
                  <p>{t.emptyConversations}</p>
                ) : (
                  <ul>
                    {conversations.map((convId) => (
                      <li key={convId} style={{ marginBottom: '0.4rem' }}>
                        <span style={{ fontFamily: 'var(--gem-mono, monospace)' }}>{convId}</span>{' '}
                        <button type="button" onClick={() => handleOpenConversation(convId)}>
                          {t.openConversation}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {openedConvId && (
                  <p role="status" style={{ fontFamily: 'var(--gem-mono, monospace)' }}>
                    {t.selectedConversation}: {openedConvId}
                  </p>
                )}
              </section>
            </>
          )}
        </article>
      )}
    </main>
  )
}
