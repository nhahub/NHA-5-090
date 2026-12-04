import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Explore } from '../../src/features/explore'

const artefact = { artefact_id: 'a1', slug: 'mask', name: 'Golden Mask', description: 'A reviewed artefact.', era_slug: 'new-kingdom', era_name: 'New Kingdom' }
afterEach(() => vi.unstubAllGlobals())

describe('UC-4 explore', () => {
  it('browses eras, searches artefacts, and opens approved detail with unavailable location', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.includes('/eras')) return Promise.resolve({ ok: true, json: async () => ({ items: [{ era_id: 'e1', slug: 'new-kingdom', name: 'New Kingdom' }] }) } as Response)
      if (url.includes('/artefacts/a1')) return Promise.resolve({ ok: true, json: async () => ({ artefact: { artefact_id: 'a1', name: 'Golden Mask', description: 'Reviewed details.', era: { slug: 'new-kingdom', name: 'New Kingdom' }, location: { status: 'unavailable' }, related: [], updated_at: '2026-11-20T10:00:00Z', is_stale: true } }) } as Response)
      return Promise.resolve({ ok: true, json: async () => ({ items: [artefact] }) } as Response)
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<Explore />)
    expect(await screen.findByText('Golden Mask')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Browse by era'), { target: { value: 'new-kingdom' } })
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('era=new-kingdom')))
    fireEvent.click(screen.getByRole('button', { name: 'View artefact' }))
    expect(await screen.findByText('Reviewed details.')).toBeTruthy()
    expect(screen.getByText('Location unavailable')).toBeTruthy()
    expect(screen.getByText(/Last updated:/)).toBeTruthy()
    expect(screen.getByRole('status').textContent).toContain('This information may be out of date')
    expect(screen.getByText('No related items available.')).toBeTruthy()
  })

  it('shows an empty state when there are no approved artefacts', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ items: [] }) }))
    render(<Explore />)
    expect(await screen.findByText('No approved artefacts are available yet.')).toBeTruthy()
  })

  it('shows an error when artefact results cannot load', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    render(<Explore />)
    expect(await screen.findByRole('alert')).toBeTruthy()
  })
})
