// Centralized API client
import type { Locale } from '../i18n'

export interface ApiClientConfig {
  baseUrl: string
  timeoutMs?: number
}

export interface PlaceNeighbour {
  place_id: string
  name: string
}

export type MapPosition =
  | { status: 'approved'; lat: number; lng: number }
  | { status: 'unavailable' }

export interface PlaceDetail {
  place_id: string
  name: string
  category: string
  description: string
  updated_at: string
  is_stale: boolean
  map_position: MapPosition
  neighbours: PlaceNeighbour[]
}

export interface PlaceResponse {
  contract_version: string
  request_id: string
  requested_locale: Locale
  locale: Locale
  locale_status: 'available' | 'other_locale_only'
  place: PlaceDetail
}

export interface PlaceErrorResponse {
  contract_version?: string
  request_id?: string
  error?: {
    code: string
    message: string
  }
}

export type FavouriteKind = 'place' | 'artefact' | 'tour'

export interface FavouriteItem {
  kind: FavouriteKind
  item_id: string
}

export interface MeResponse {
  display_name: string
  locale: Locale
  request_id: string
}

export interface FavouritesResponse {
  items: FavouriteItem[]
  request_id: string
}

export interface PreferencesResponse {
  locale: Locale
  request_id: string
}

export interface TourProgressResponse {
  tour_id: string
  visited_stops: number[]
}

export interface ConversationsResponse {
  conversations: string[]
  request_id: string
}

export interface ConversationDetailResponse {
  conversation_id: string
  request_id: string
}

export interface SaveConversationResponse {
  saved: boolean
  conversation_id: string
  request_id: string
}

export class ApiHttpError extends Error {
  readonly status: number
  readonly code: string | undefined
  readonly requestId: string | undefined

  constructor(status: number, message: string, code?: string, requestId?: string) {
    super(message)
    this.name = 'ApiHttpError'
    this.status = status
    this.code = code
    this.requestId = requestId
  }
}

export function getCsrfToken(): string | undefined {
  if (typeof document === 'undefined') return undefined
  const match = document.cookie
    .split(';')
    .map((c) => c.trim())
    .find((c) => c.startsWith('gem_csrf='))
  return match ? decodeURIComponent(match.slice('gem_csrf='.length)) : undefined
}

export class ApiClient {
  private baseUrl: string

  constructor(config: ApiClientConfig = { baseUrl: '/api' }) {
    this.baseUrl = config.baseUrl
  }

  async get<T>(path: string): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`, {
      credentials: 'include',
    })
    if (!response.ok) {
      throw new Error(`API error: ${response.statusText}`)
    }
    return response.json() as Promise<T>
  }

  async requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
    const method = (init.method ?? 'GET').toUpperCase()
    const headers = new Headers(init.headers)
    if (init.body !== undefined && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json')
    }
    if (method !== 'GET' && method !== 'HEAD' && method !== 'OPTIONS') {
      const csrf = getCsrfToken()
      if (csrf) {
        headers.set('X-CSRF-Token', csrf)
      }
    }
    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      method,
      headers,
      credentials: 'include',
    })
    const data = (await response.json().catch(() => ({}))) as PlaceErrorResponse
    if (!response.ok) {
      throw new ApiHttpError(
        response.status,
        data.error?.message || `API error: ${response.statusText}`,
        data.error?.code,
        data.request_id,
      )
    }
    return data as T
  }

  async getJson<T>(path: string): Promise<T> {
    return this.requestJson<T>(path, { method: 'GET' })
  }

  async post<T>(path: string, body: unknown, headers: HeadersInit = {}): Promise<T> {
    const requestHeaders = new Headers(headers)
    requestHeaders.set('Content-Type', 'application/json')
    const response = await fetch(`${this.baseUrl}${path}`, {
      method: 'POST',
      headers: requestHeaders,
      credentials: 'include',
      body: JSON.stringify(body),
    })
    return response.json() as Promise<T>
  }
}

export const apiClient = new ApiClient()

export async function fetchPlace(placeId: string, locale: Locale): Promise<PlaceResponse> {
  const encodedId = encodeURIComponent(placeId)
  return apiClient.getJson<PlaceResponse>(`/v1/places/${encodedId}?locale=${locale}`)
}

export async function fetchMe(): Promise<MeResponse> {
  return apiClient.getJson<MeResponse>('/v1/me')
}

export async function signOut(): Promise<{ signed_out: boolean; request_id: string }> {
  return apiClient.requestJson('/v1/auth/sign-out', { method: 'POST' })
}

export async function fetchFavourites(): Promise<FavouritesResponse> {
  return apiClient.getJson<FavouritesResponse>('/v1/me/favourites')
}

export async function addFavourite(kind: FavouriteKind, itemId: string): Promise<void> {
  await apiClient.requestJson(`/v1/me/favourites/${kind}/${encodeURIComponent(itemId)}`, {
    method: 'PUT',
  })
}

export async function removeFavourite(kind: FavouriteKind, itemId: string): Promise<void> {
  await apiClient.requestJson(`/v1/me/favourites/${kind}/${encodeURIComponent(itemId)}`, {
    method: 'DELETE',
  })
}

export async function fetchPreferences(): Promise<PreferencesResponse> {
  return apiClient.getJson<PreferencesResponse>('/v1/me/preferences')
}

export async function updatePreferences(locale: Locale): Promise<PreferencesResponse> {
  return apiClient.requestJson<PreferencesResponse>('/v1/me/preferences', {
    method: 'PUT',
    body: JSON.stringify({ locale }),
  })
}

export async function fetchTourProgress(tourId: string): Promise<TourProgressResponse> {
  return apiClient.getJson<TourProgressResponse>(
    `/v1/me/tours/${encodeURIComponent(tourId)}/progress`,
  )
}

export async function updateTourProgress(
  tourId: string,
  visitedStops: number[],
): Promise<TourProgressResponse> {
  return apiClient.requestJson<TourProgressResponse>(
    `/v1/me/tours/${encodeURIComponent(tourId)}/progress`,
    {
      method: 'PUT',
      body: JSON.stringify({ visited_stops: visitedStops }),
    },
  )
}

export async function fetchConversations(): Promise<ConversationsResponse> {
  return apiClient.getJson<ConversationsResponse>('/v1/me/conversations')
}

export async function fetchConversation(convId: string): Promise<ConversationDetailResponse> {
  return apiClient.getJson<ConversationDetailResponse>(
    `/v1/me/conversations/${encodeURIComponent(convId)}`,
  )
}

export async function saveConversation(
  convId: string,
  confirmationToken: string,
  requestId: string,
): Promise<SaveConversationResponse> {
  return apiClient.requestJson<SaveConversationResponse>(
    `/v1/me/conversations/${encodeURIComponent(convId)}/save`,
    {
      method: 'POST',
      body: JSON.stringify({ request_id: requestId, confirmation_token: confirmationToken }),
    },
  )
}
