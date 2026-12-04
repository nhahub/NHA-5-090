import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Home } from '../../src/features/home'

const content = {
  en: {
    story: { title: 'Grand Egyptian Museum', text: 'Discover the stories of ancient Egypt.' },
    featured_section: { locale: 'en', title: 'A museum beside the pyramids', text: 'Explore Egypt heritage.', locale_status: 'available' },
    main_image: { url: 'https://example.test/gem.jpg', alt: 'Pyramids of Giza' },
    primary_action: { label: 'Explore the museum', target: '/map' },
    visit_info_url: 'https://gem.eg/en/visit/',
  },
  ar: {
    story: { title: 'المتحف المصري الكبير', text: 'اكتشف حكايات مصر القديمة.' },
    featured_section: { locale: 'en', title: 'A museum beside the pyramids', text: 'Explore Egypt heritage.', locale_status: 'unavailable' },
    main_image: { url: 'https://example.test/gem.jpg', alt: 'أهرامات الجيزة' },
    primary_action: { label: 'استكشف المتحف', target: '/map' },
    visit_info_url: 'https://gem.eg/visit/',
  },
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async (request: string) => {
    const locale = new URL(request, 'https://example.test').searchParams.get('locale') as 'en' | 'ar'
    return {
      ok: true,
      json: async () => ({ locale, locale_status: 'available', home: content[locale] }),
    }
  }))
})

afterEach(() => cleanup())

describe('UC-01 home page', () => {
  it('shows a main image, one primary action, and an external official visit handoff', async () => {
    const { container } = render(<Home />)

    await screen.findByRole('heading', { name: 'Grand Egyptian Museum' })
    expect(screen.getByRole('img', { name: 'Pyramids of Giza' })).toBeInTheDocument()
    expect(container.querySelectorAll('.home-primary-action')).toHaveLength(1)
    expect(screen.getByRole('link', { name: /Explore the museum/i })).toHaveAttribute('href', '/map')

    const visitLink = screen.getByRole('link', { name: /Plan your official visit/i })
    expect(visitLink).toHaveAttribute('href', 'https://gem.eg/en/visit/')
    expect(visitLink).toHaveAttribute('target', '_blank')
    expect(visitLink).toHaveAttribute('rel', 'noreferrer')
  })

  it('switches to Arabic content and RTL direction', async () => {
    const user = userEvent.setup()
    render(<Home />)

    await screen.findByRole('heading', { name: 'Grand Egyptian Museum' })
    await user.selectOptions(screen.getByLabelText('Language'), 'ar')

    await screen.findByRole('heading', { name: 'المتحف المصري الكبير' })
    expect(screen.getByRole('main')).toHaveAttribute('dir', 'rtl')
    expect(screen.getByRole('img', { name: 'أهرامات الجيزة' })).toBeInTheDocument()
    expect(screen.getByText('النسخة العربية من هذا القسم غير متاحة. يُعرض القسم باللغة الإنجليزية.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'A museum beside the pyramids' }).closest('section')).toHaveAttribute('lang', 'en')
  })
})
