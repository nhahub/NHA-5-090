import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Chat } from '../../src/features/chat'

describe('chat keyboard accessibility', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    window.localStorage.clear()
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('lets a keyboard user reach the form controls in order', async () => {
    const user = userEvent.setup()
    render(<Chat />)

    await user.tab()
    expect(screen.getByRole('combobox', { name: 'Chat language' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('combobox', { name: 'Character Guide (optional)' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('textbox', { name: 'Your question' })).toHaveFocus()

    await user.type(screen.getByRole('textbox', { name: 'Your question' }), 'I want a museum tour.')
    await user.tab()
    expect(screen.getByRole('button', { name: 'Send question' })).toHaveFocus()
  })

  it('keeps citations and retry reachable after a keyboard submission', async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => ({
        request_id: 'aabbccdd-0000-4000-8000-000000000001',
        status: 'degraded',
        answer: { text: 'Approved answer.', locale: 'en', translation_status: 'original' },
        citations: [{
          citation_id: 'c1',
          title: 'Approved source',
          source_url: 'https://example.test/source',
          locale: 'en',
        }],
        guard: { decision: 'allow', reason_code: 'supported' },
        proposed_actions: [{ type: 'retry' }],
      }),
    }))
    vi.stubGlobal('fetch', fetchMock)
    const user = userEvent.setup()
    render(<Chat />)

    const question = screen.getByRole('textbox', { name: 'Your question' })
    await user.type(question, 'Tell me about Khufu.')
    await user.tab()
    await user.keyboard('{Enter}')
    await screen.findByText('Approved answer.')
    await waitFor(() => expect(question).toHaveFocus())

    await user.tab()
    expect(screen.getByRole('button', { name: 'Send question' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('link', { name: /Approved source/ })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Retry' })).toHaveFocus()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('keeps a visible keyboard-focus outline in the chat stylesheet', () => {
    const appStyles = readFileSync(resolve(process.cwd(), 'src/app/app.css'), 'utf8')
    expect(appStyles).toMatch(/:focus-visible\s*\{[^}]*outline:\s*3px solid (?:#[\da-f]{6}|var\(--[\w-]+\))[^}]*\}/i)
  })
})
