import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { PlaceDetailPage } from '../../src/features/places/PlaceDetailPage'
import type { PlaceResponse } from '../../src/api/client'

function makePlaceResponse(overrides: Partial<PlaceResponse> = {}): PlaceResponse {
  return {
    contract_version: '1.0',
    request_id: '3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90',
    requested_locale: 'en',
    locale: 'en',
    locale_status: 'available',
    place: {
      place_id: 'hanging-obelisk',
      name: 'Hanging Obelisk',
      category: 'Forecourt Plaza',
      description: 'Monumental suspended obelisk at the entrance.',
      updated_at: '2026-11-20T10:00:00Z',
      is_stale: false,
      map_position: { status: 'approved', lat: 29.995, lng: 31.119 },
      neighbours: [
        { place_id: 'grand-hall', name: 'Grand Hall' },
        { place_id: 'khufus-boats-museum', name: "Khufu's Boats Museum" },
      ],
    },
    ...overrides,
  }
}

describe('PlaceDetailPage (UC-3)', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    vi.resetAllMocks()
  })

  it('UC3-FE-01: displays approved place details and neighbours in stored order', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(makePlaceResponse()), { status: 200 }),
    )
    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByRole('heading', { name: 'Hanging Obelisk' })).toBeInTheDocument()
    expect(screen.getByText('Forecourt Plaza')).toBeInTheDocument()
    expect(screen.getByText('Monumental suspended obelisk at the entrance.')).toBeInTheDocument()
    expect(screen.getByText(/29\.995, 31\.119/)).toBeInTheDocument()

    const neighbourButtons = screen.getAllByRole('button').slice(1)
    expect(neighbourButtons.map((b) => b.textContent)).toEqual([
      'Grand Hall',
      "Khufu's Boats Museum",
    ])
  })

  it('UC3-FE-02: displays missing optional fields as not available', async () => {
    const data = makePlaceResponse()
    data.place.category = 'not available'
    data.place.description = 'not available'
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(data), { status: 200 }))

    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByRole('heading', { name: 'Hanging Obelisk' })).toBeInTheDocument()
    expect(screen.getAllByText('not available')).toHaveLength(2)
  })

  it('UC3-FE-03: renders unavailable map position without coordinates', async () => {
    const data = makePlaceResponse()
    data.place.map_position = { status: 'unavailable' }
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(data), { status: 200 }))

    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByText('Map position is not available.')).toBeInTheDocument()
  })

  it('UC3-FE-04: renders empty nearby places state', async () => {
    const data = makePlaceResponse()
    data.place.neighbours = []
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(data), { status: 200 }))

    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByText('No nearby places listed.')).toBeInTheDocument()
  })

  it('UC3-FE-05: sets dir="rtl" for Arabic and dir="ltr" for English', async () => {
    const arData = makePlaceResponse({ requested_locale: 'ar', locale: 'ar' })
    arData.place.name = 'المسلة المُعلقة'
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(arData), { status: 200 }))

    const { rerender } = render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="ar"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByRole('heading', { name: 'المسلة المُعلقة' })).toBeInTheDocument()
    expect(screen.getByRole('main')).toHaveAttribute('dir', 'rtl')

    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(makePlaceResponse()), { status: 200 }),
    )
    rerender(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByRole('heading', { name: 'Hanging Obelisk' })).toBeInTheDocument()
    expect(screen.getByRole('main')).toHaveAttribute('dir', 'ltr')
  })

  it('UC3-FE-06: shows other_locale_only notice without machine translation', async () => {
    const data = makePlaceResponse({
      requested_locale: 'ar',
      locale: 'en',
      locale_status: 'other_locale_only',
    })
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(data), { status: 200 }))

    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="ar"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByRole('status')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Hanging Obelisk' })).toBeInTheDocument()
  })

  it('UC3-FE-07: displays updated_at without a visitor-facing stale warning', async () => {
    const data = makePlaceResponse()
    data.place.is_stale = true
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(data), { status: 200 }))

    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByText('2026-11-20T10:00:00Z')).toBeInTheDocument()
    expect(screen.queryByText(/stale/i)).not.toBeInTheDocument()
  })

  it('UC3-FE-08: displays 404 place not found with back action', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          contract_version: '1.0',
          request_id: 'req-404',
          error: { code: 'not_found', message: 'Place not found.' },
        }),
        { status: 404 },
      ),
    )

    render(
      <PlaceDetailPage
        placeId="unknown"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByRole('heading', { name: 'Place not found' })).toBeInTheDocument()
    expect(screen.getByText(/req-404/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Back' })).toBeInTheDocument()
  })

  it('UC3-FE-09: displays 503 service unavailable with request_id, never place not found', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          contract_version: '1.0',
          request_id: 'req-503',
          error: { code: 'service_unavailable', message: 'Unavailable' },
        }),
        { status: 503 },
      ),
    )

    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(
      await screen.findByRole('heading', { name: 'Service temporarily unavailable' }),
    ).toBeInTheDocument()
    expect(screen.getByText(/req-503/)).toBeInTheDocument()
    expect(screen.queryByText(/place not found/i)).not.toBeInTheDocument()
  })

  it('UC3-FE-10: handles 422 validation error and network failure', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: 'invalid', message: 'Bad locale' } }), {
        status: 422,
      }),
    )

    const { rerender } = render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByRole('heading', { name: 'Invalid request' })).toBeInTheDocument()

    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    rerender(
      <PlaceDetailPage
        placeId="grand-hall"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(await screen.findByRole('heading', { name: 'Network error' })).toBeInTheDocument()
  })

  it('UC3-FE-11: shows loading state while request is in flight', () => {
    fetchMock.mockReturnValueOnce(new Promise(() => {}))
    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    expect(screen.getByText('Loading place details...')).toBeInTheDocument()
  })

  it('UC3-FE-12: clicking a neighbour calls onSelectPlace with its place_id', async () => {
    const onSelectPlace = vi.fn()
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(makePlaceResponse()), { status: 200 }),
    )

    render(
      <PlaceDetailPage
        placeId="hanging-obelisk"
        locale="en"
        onSelectPlace={onSelectPlace}
        onBack={vi.fn()}
      />,
    )

    const user = userEvent.setup()
    const grandHallBtn = await screen.findByRole('button', { name: 'Grand Hall' })
    await user.click(grandHallBtn)

    await waitFor(() => {
      expect(onSelectPlace).toHaveBeenCalledWith('grand-hall')
    })
  })
})
