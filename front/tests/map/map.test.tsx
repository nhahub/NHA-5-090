import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MapExplorer } from '../../src/features/map'

const response = (items: unknown[], categories: string[] = []) => ({
  contract_version: '1.0', request_id: 'test-id', requested_locale: 'en', locale: 'en', locale_status: 'available', items, categories,
})
const place = (overrides: Record<string, unknown> = {}) => ({
  place_id: 'gallery-1', name: 'Grand Hall', category: 'gallery', map_position: { status: 'unavailable' }, ...overrides,
})

afterEach(() => vi.unstubAllGlobals())

describe('UC-2 map explorer', () => {
  it('loads places, category filters and count; reports unavailable positions', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => response([place()], ['gallery']) })
    vi.stubGlobal('fetch', fetchMock)
    render(<MapExplorer />)
    expect(await screen.findByText('Grand Hall')).toBeTruthy()
    expect(screen.getByText('Map position unavailable')).toBeTruthy()
    expect(screen.getByText('1 places')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'gallery' } })
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('category=gallery')))
  })

  it('shows an empty state when no approved places exist', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => response([]) }))
    render(<MapExplorer />)
    expect(await screen.findByText('No approved places are available yet.')).toBeTruthy()
  })

  it('shows a retryable error when places fail to load', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    render(<MapExplorer />)
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy()
  })
})
