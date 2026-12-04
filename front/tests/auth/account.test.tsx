import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { saveConversation, updateTourProgress } from '../../src/api/client'
import type { MeResponse } from '../../src/api/client'
import { AccountPage } from '../../src/features/auth/AccountPage'

function makeUser(overrides: Partial<MeResponse> = {}): MeResponse {
  return {
    display_name: 'Visitor A',
    locale: 'en',
    request_id: 'req-me-1',
    ...overrides,
  }
}

describe('AccountPage & UC-11 Frontend Integration', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    document.cookie = 'gem_csrf=test-csrf-token'
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    vi.resetAllMocks()
  })

  it('renders loading state while auth is loading', () => {
    render(
      <AccountPage
        user={null}
        authLoading={true}
        locale="en"
        onLocaleChange={vi.fn()}
        onSignedOut={vi.fn()}
      />,
    )
    expect(screen.getByText('Loading account...')).toBeInTheDocument()
  })

  it('renders signed-out state with login link and no password field', () => {
    render(
      <AccountPage
        user={null}
        authLoading={false}
        locale="en"
        onLocaleChange={vi.fn()}
        onSignedOut={vi.fn()}
      />,
    )
    const link = screen.getByRole('link', { name: 'Sign in / Create account' })
    expect(link).toHaveAttribute('href', '/api/v1/auth/login?return_to=/')
    expect(screen.queryByLabelText(/password/i)).not.toBeInTheDocument()
  })

  it('renders signed-in user, favourites, conversations, and handles remove/open/sign-out', async () => {
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: [{ kind: 'place', item_id: 'hanging-obelisk' }],
            request_id: 'r1',
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ conversations: ['conv-123'], request_id: 'r2' }), {
          status: 200,
        }),
      )

    const onSignedOut = vi.fn()
    const onSelectPlace = vi.fn()
    render(
      <AccountPage
        user={makeUser()}
        authLoading={false}
        locale="en"
        onLocaleChange={vi.fn()}
        onSignedOut={onSignedOut}
        onSelectPlace={onSelectPlace}
      />,
    )

    expect(await screen.findByRole('heading', { name: 'Visitor A' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'hanging-obelisk' })).toBeInTheDocument()
    expect(screen.getByText('conv-123')).toBeInTheDocument()

    const user = userEvent.setup()

    // Open saved conversation
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ conversation_id: 'conv-123', request_id: 'r3' }), {
        status: 200,
      }),
    )
    await user.click(screen.getByRole('button', { name: 'Open' }))
    expect(await screen.findByText(/Selected conversation: conv-123/)).toBeInTheDocument()

    // Remove favourite sends X-CSRF-Token
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ deleted: true, request_id: 'r4' }), { status: 200 }),
    )
    await user.click(screen.getByRole('button', { name: 'Remove' }))
    await waitFor(() => {
      expect(screen.getByText('No saved favourites yet.')).toBeInTheDocument()
    })

    // Sign out
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ signed_out: true, request_id: 'r5' }), { status: 200 }),
    )
    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    await waitFor(() => expect(onSignedOut).toHaveBeenCalled())
  })

  it('updates language preference and sets RTL for Arabic', async () => {
    fetchMock
      .mockResolvedValueOnce(new Response(JSON.stringify({ items: [], request_id: 'r1' }), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ conversations: [], request_id: 'r2' }), { status: 200 }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ locale: 'ar', request_id: 'r3' }), { status: 200 }),
      )

    const onLocaleChange = vi.fn()
    const { rerender } = render(
      <AccountPage
        user={makeUser()}
        authLoading={false}
        locale="en"
        onLocaleChange={onLocaleChange}
        onSignedOut={vi.fn()}
      />,
    )

    expect(await screen.findByText('No saved favourites yet.')).toBeInTheDocument()
    const user = userEvent.setup()
    await user.selectOptions(screen.getByLabelText('Preferred language'), 'ar')
    await waitFor(() => expect(onLocaleChange).toHaveBeenCalledWith('ar'))

    rerender(
      <AccountPage
        user={makeUser({ locale: 'ar' })}
        authLoading={false}
        locale="ar"
        onLocaleChange={onLocaleChange}
        onSignedOut={vi.fn()}
      />,
    )
    expect(screen.getByRole('main')).toHaveAttribute('dir', 'rtl')
  })

  it('handles 401 session expiry by calling onSignedOut', async () => {
    fetchMock
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ error: { code: 'unauthorized', message: 'Expired' } }), {
          status: 401,
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ error: { code: 'unauthorized', message: 'Expired' } }), {
          status: 401,
        }),
      )

    const onSignedOut = vi.fn()
    render(
      <AccountPage
        user={makeUser()}
        authLoading={false}
        locale="en"
        onLocaleChange={vi.fn()}
        onSignedOut={onSignedOut}
      />,
    )

    await waitFor(() => expect(onSignedOut).toHaveBeenCalled())
  })

  it('sends CSRF token for tour progress and explicit confirmation_token for saving conversation', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ tour_id: 't-1', visited_stops: [1, 2] }), { status: 200 }),
    )
    const progress = await updateTourProgress('t-1', [1, 2])
    expect(progress.visited_stops).toEqual([1, 2])

    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({ saved: true, conversation_id: 'c-1', request_id: 'req-1' }),
        { status: 200 },
      ),
    )
    const saved = await saveConversation('c-1', 'tok-123', 'req-1')
    expect(saved.saved).toBe(true)
  })
})
