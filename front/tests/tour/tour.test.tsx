import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { TourFollower } from '../../src/features/tour'

const LIST = {
  contract_version: '1.0',
  request_id: 'r',
  requested_locale: 'en',
  locale: 'en',
  locale_status: 'available',
  next_cursor: null,
  items: [
    {
      tour_id: 'monumental-threshold',
      name: 'The Monumental Threshold',
      duration_minutes: 45,
      interests: ['architecture'],
      updated_at: '2026-11-27T09:14:00Z',
      is_stale: false,
    },
  ],
}

const DETAIL = {
  contract_version: '1.0',
  request_id: 'r',
  requested_locale: 'en',
  locale: 'en',
  locale_status: 'available',
  tour: {
    tour_id: 'monumental-threshold',
    name: 'The Monumental Threshold',
    duration_minutes: 45,
    interests: ['architecture'],
    updated_at: '2026-11-27T09:14:00Z',
    is_stale: false,
    stops: [
      { order: 1, place_id: 'hanging-obelisk', name: 'Hanging Obelisk', map_position: { status: 'unavailable' } },
      { order: 2, place_id: 'grand-hall', name: 'Grand Hall', map_position: { status: 'approved' } },
      { order: 3, place_id: 'grand-stairs', name: 'Grand Stairs', map_position: { status: 'unavailable' } },
    ],
  },
}

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  window.localStorage.clear()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) =>
      String(input).includes('/tours/') ? json(DETAIL) : json(LIST),
    ),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const stops = () => screen.getAllByRole('listitem')
const markButton = (index: number) =>
  within(stops()[index]).getByRole('button', { name: /Mark as visited|Remove mark/ })

describe('TourFollower', () => {
  it('lists the stops in the authored order', async () => {
    render(<TourFollower />)

    await screen.findByText('Hanging Obelisk')
    expect(stops().map((stop) => within(stop).getByText(/Obelisk|Hall|Stairs/).textContent)).toEqual([
      'Hanging Obelisk',
      'Grand Hall',
      'Grand Stairs',
    ])
  })

  it('notes only the stops that have no approved map position', async () => {
    render(<TourFollower />)

    await screen.findByText('Hanging Obelisk')
    expect(screen.getAllByText(/Map position is not available/)).toHaveLength(2)
  })

  it('counts a stop once it is marked and again when the mark is removed', async () => {
    render(<TourFollower />)
    await screen.findByText('Hanging Obelisk')
    expect(screen.getByText('0 of 3 stops')).toBeInTheDocument()

    await userEvent.click(markButton(0))
    expect(await screen.findByText('1 of 3 stops')).toBeInTheDocument()

    await userEvent.click(markButton(0))
    expect(await screen.findByText('0 of 3 stops')).toBeInTheDocument()
  })

  it('announces completion when the last unvisited stop is marked', async () => {
    render(<TourFollower />)
    await screen.findByText('Hanging Obelisk')

    for (const index of [0, 1, 2]) {
      await userEvent.click(markButton(index))
    }

    expect(await screen.findByText(/Tour complete/)).toBeInTheDocument()
    expect(screen.getByText('3 of 3 stops')).toBeInTheDocument()
  })

  it('shows no completion message while a stop is still unmarked', async () => {
    render(<TourFollower />)
    await screen.findByText('Hanging Obelisk')

    await userEvent.click(markButton(0))
    await userEvent.click(markButton(1))

    expect(await screen.findByText('2 of 3 stops')).toBeInTheDocument()
    expect(screen.queryByText(/Tour complete/)).not.toBeInTheDocument()
  })

  it('keeps progress in the browser for the current visit', async () => {
    const { unmount } = render(<TourFollower />)
    await screen.findByText('Hanging Obelisk')
    await userEvent.click(markButton(1))
    await screen.findByText('1 of 3 stops')

    await waitFor(() =>
      expect(window.localStorage.getItem('gem-tour-progress-monumental-threshold')).toBe('[2]'),
    )

    unmount()
    render(<TourFollower />)

    expect(await screen.findByText('1 of 3 stops')).toBeInTheDocument()
  })

  it('reports a failure instead of showing an empty tour', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new Error('offline'))))
    render(<TourFollower />)

    expect(await screen.findByRole('alert')).toHaveTextContent(/could not be loaded/)
  })
})
