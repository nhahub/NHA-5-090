import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { GuardState } from '../../src/components'

describe('GuardState', () => {
  it.each(['allow', 'qualify', 'clarify', 'redirect', 'block'] as const)(
    'renders the %s decision',
    (decision) => {
      render(<GuardState decision={decision} locale="en" />)

      expect(screen.getByText(decision)).toBeInTheDocument()
    },
  )

  it('renders nothing before a decision exists', () => {
    const { container } = render(<GuardState locale="en" />)

    expect(container).toBeEmptyDOMElement()
  })

  it('describes the decision in Arabic', () => {
    render(<GuardState decision="redirect" locale="ar" />)

    expect(screen.getByText('خارج النطاق المعتمد')).toBeInTheDocument()
  })
})
