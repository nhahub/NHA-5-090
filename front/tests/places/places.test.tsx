import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { PlaceAnswer, type PlaceBlock } from '../../src/features/places'

const approved: PlaceBlock = {
  status: 'ok',
  place_id: 'grand-hall',
  name: 'Grand Hall',
  area_name: 'Main Entrance Concourse',
  room_code: null,
  location_status: 'approved',
  map_position: { status: 'unavailable', map_x: null, map_y: null },
  nearby: [
    { place_id: 'hanging-obelisk', name: 'Hanging Obelisk' },
    { place_id: 'grand-stairs', name: 'Grand Stairs' },
  ],
  candidates: [],
}

describe('PlaceAnswer', () => {
  it('shows the approved area and the stored neighbours in order', () => {
    render(<PlaceAnswer block={approved} locale="en" />)

    expect(screen.getByText('Main Entrance Concourse')).toBeInTheDocument()
    const names = screen.getAllByText(/^(Hanging Obelisk|Grand Stairs)$/)
    expect(names.map((node) => node.textContent)).toEqual(['Hanging Obelisk', 'Grand Stairs'])
  })

  it('reports an unmapped zone when no verified position is published', () => {
    render(<PlaceAnswer block={approved} locale="en" />)

    expect(screen.getByText(/Coordinates pending survey approval/)).toBeInTheDocument()
  })

  it('omits the unmapped notice when the position is approved', () => {
    render(
      <PlaceAnswer
        block={{ ...approved, map_position: { status: 'approved', map_x: 1, map_y: 2 } }}
        locale="en"
      />,
    )

    expect(screen.queryByText(/Coordinates pending survey approval/)).not.toBeInTheDocument()
  })

  it('states that no approved location exists rather than inventing one', () => {
    render(
      <PlaceAnswer
        block={{ ...approved, location_status: 'unavailable', area_name: null, nearby: [] }}
        locale="en"
      />,
    )

    expect(screen.getByText(/No approved location is published/)).toBeInTheDocument()
    expect(screen.getByText(/No approved neighbouring places/)).toBeInTheDocument()
  })

  it('renders nothing for a place that is not in approved content', () => {
    const { container } = render(
      <PlaceAnswer block={{ ...approved, status: 'not_found' }} locale="en" />,
    )

    expect(container).toBeEmptyDOMElement()
  })

  it('renders nothing when the answer carries no place block', () => {
    const { container } = render(<PlaceAnswer block={null} locale="en" />)

    expect(container).toBeEmptyDOMElement()
  })

  it('offers each candidate as a quick reply and re-asks for the chosen place', async () => {
    const onChoose = vi.fn()
    render(
      <PlaceAnswer
        locale="en"
        onChoose={onChoose}
        block={{
          ...approved,
          status: 'ambiguous',
          name: null,
          area_name: null,
          location_status: null,
          map_position: null,
          nearby: [],
          candidates: [
            { place_id: 'west', name: 'West Gallery' },
            { place_id: 'east', name: 'East Gallery' },
          ],
        }}
      />,
    )

    await userEvent.click(screen.getByRole('button', { name: 'West Gallery' }))

    expect(onChoose).toHaveBeenCalledWith('Where is West Gallery?')
  })

  it('renders Arabic copy without English scaffolding', () => {
    render(
      <PlaceAnswer
        locale="ar"
        block={{ ...approved, name: 'البهو العظيم', area_name: 'بهو المدخل الرئيس', nearby: [] }}
      />,
    )

    expect(screen.getByText('الموقع المكاني')).toBeInTheDocument()
    expect(screen.getByText('العلاقات المكانية')).toBeInTheDocument()
    expect(screen.queryByText(/Spatial/)).not.toBeInTheDocument()
  })
})
