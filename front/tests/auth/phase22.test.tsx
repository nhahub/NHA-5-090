import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Chat } from '../../src/features/chat'
import { PlaceDetailPage } from '../../src/features/places/PlaceDetailPage'
import { TourFollower } from '../../src/features/tour/TourFollower'

describe('UC-11 Phase 2.2 Integration', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    document.cookie = 'gem_csrf=csrf-22'
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    vi.resetAllMocks()
  })

  it('PlaceDetailPage disables favourite button while toggle is pending and prevents duplicate clicks', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          contract_version: '1.0',
          request_id: 'r1',
          requested_locale: 'en',
          locale: 'en',
          locale_status: 'available',
          place: {
            place_id: 'p1',
            name: 'Grand Hall',
            category: 'Hall',
            description: 'Main hall',
            updated_at: '2026-11-20T10:00:00Z',
            is_stale: false,
            map_position: { status: 'unavailable' },
            neighbours: [],
          },
        }),
        { status: 200 },
      ),
    )

    let resolveToggle!: () => void
    const onToggle = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveToggle = resolve
        }),
    )

    render(
      <PlaceDetailPage
        placeId="p1"
        locale="en"
        onSelectPlace={vi.fn()}
        onBack={vi.fn()}
        isAuthenticated={true}
        isFavourite={false}
        onToggleFavourite={onToggle}
      />,
    )

    const btn = await screen.findByRole('button', { name: 'Save to favourites' })
    const user = userEvent.setup()
    await user.click(btn)
    expect(btn).toBeDisabled()
    await user.click(btn)
    expect(onToggle).toHaveBeenCalledTimes(1)

    resolveToggle()
    await waitFor(() => expect(btn).not.toBeDisabled())
  })

  it('TourFollower loads and persists progress when authenticated and toggles tour favourite', async () => {
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: [
              {
                tour_id: 't-1',
                name: 'Highlights',
                duration_minutes: 30,
                interests: [],
                updated_at: '2026-11-20T10:00:00Z',
                is_stale: false,
              },
            ],
            next_cursor: null,
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            requested_locale: 'en',
            locale: 'en',
            locale_status: 'available',
            tour: {
              tour_id: 't-1',
              name: 'Highlights',
              duration_minutes: 30,
              interests: [],
              updated_at: '2026-11-20T10:00:00Z',
              is_stale: false,
              stops: [
                {
                  order: 1,
                  place_id: 'p-1',
                  name: 'Stop 1',
                  map_position: { status: 'unavailable' },
                },
              ],
            },
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ tour_id: 't-1', visited_stops: [1] }), { status: 200 }),
      )

    const onToggleFav = vi.fn().mockResolvedValue(undefined)
    render(
      <TourFollower
        isAuthenticated={true}
        isFavouriteTour={() => false}
        onToggleFavouriteTour={onToggleFav}
      />,
    )

    expect(await screen.findByText('1 of 1 stops')).toBeInTheDocument()

    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ tour_id: 't-1', visited_stops: [] }), { status: 200 }),
    )
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Remove mark' }))
    await waitFor(() => expect(screen.getByText('0 of 1 stops')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Save tour to favourites' }))
    expect(onToggleFav).toHaveBeenCalledWith('t-1')
  })

  it('Chat renders save_conversation only with confirmation_token and requires explicit click', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          request_id: 'req-chat-1',
          status: 'ok',
          answer: { text: 'Would you like to save?', locale: 'en', translation_status: 'original' },
          proposed_actions: [
            {
              action: 'save_conversation',
              requires_confirmation: true,
              conversation_id: 'conv-99',
              confirmation_token: 'tok-99',
            },
          ],
        }),
        { status: 200 },
      ),
    )

    render(<Chat />)
    const user = userEvent.setup()
    await user.type(screen.getByRole('textbox', { name: /question/i }), 'Save my chat')
    await user.click(screen.getByRole('button', { name: /send question/i }))

    const saveBtn = await screen.findByRole('button', { name: 'Save conversation' })
    expect(fetchMock).toHaveBeenCalledTimes(1)

    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({ saved: true, conversation_id: 'conv-99', request_id: 'req-chat-1' }),
        { status: 200 },
      ),
    )
    await user.click(saveBtn)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Conversation saved' })).toBeDisabled())
    expect(fetchMock).toHaveBeenCalledTimes(2)
    const [saveUrl, saveInit] = fetchMock.mock.calls[1]
    expect(saveUrl).toBe('/api/v1/me/conversations/conv-99/save')
    expect(JSON.parse(String(saveInit.body))).toEqual({
      request_id: 'req-chat-1',
      confirmation_token: 'tok-99',
    })
  })

  it('Chat does not send save request when request_id is missing and shows accessible error', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: 'ok',
          answer: { text: 'Would you like to save?', locale: 'en', translation_status: 'original' },
          proposed_actions: [
            {
              action: 'save_conversation',
              requires_confirmation: true,
              conversation_id: 'conv-100',
              confirmation_token: 'tok-100',
            },
          ],
        }),
        { status: 200 },
      ),
    )

    render(<Chat />)
    const user = userEvent.setup()
    await user.type(screen.getByRole('textbox', { name: /send|question/i }), 'Save my chat')
    await user.click(screen.getByRole('button', { name: /send question/i }))

    const saveBtn = await screen.findByRole('button', { name: 'Save conversation' })
    await user.click(saveBtn)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(await screen.findByRole('alert')).toHaveTextContent(/request information is unavailable/i)
  })
})
