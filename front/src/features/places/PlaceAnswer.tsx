import React from 'react'

type Locale = 'ar' | 'en'

interface MapPosition {
  status: 'approved' | 'unavailable'
  map_x: number | null
  map_y: number | null
}

interface NearbyPlace {
  place_id: string
  name: string
}

export interface PlaceBlock {
  status: 'ok' | 'ambiguous' | 'not_found'
  place_id: string | null
  name: string | null
  area_name: string | null
  room_code: string | null
  location_status: 'approved' | 'unavailable' | null
  map_position: MapPosition | null
  nearby: NearbyPlace[]
  candidates: NearbyPlace[]
}

const COPY = {
  en: {
    placement: 'Spatial placement',
    relations: 'Spatial relationships',
    relationsNote: 'Topological orientation to adjoining places. Indoor positioning is not used.',
    area: 'Area',
    room: 'Room',
    unmapped: 'Unmapped zone',
    unmappedNote: 'Coordinates pending survey approval. No map position is published for this place.',
    unavailable: 'No approved location is published for this place.',
    noNeighbours: 'No approved neighbouring places are recorded.',
    choose: 'Which place do you mean?',
    chooseNote: 'Two approved places match that name.',
    ask: (name: string) => `Where is ${name}?`,
  },
  ar: {
    placement: 'الموقع المكاني',
    relations: 'العلاقات المكانية',
    relationsNote: 'توجيه مكاني للأماكن المجاورة. لا يُستخدم تحديد المواقع الداخلي.',
    area: 'المنطقة',
    room: 'الغرفة',
    unmapped: 'منطقة غير مرسومة',
    unmappedNote: 'الإحداثيات بانتظار اعتماد المسح. لا يوجد موقع منشور على الخريطة لهذا المكان.',
    unavailable: 'لا يوجد موقع معتمد منشور لهذا المكان.',
    noNeighbours: 'لا توجد أماكن مجاورة معتمدة مسجلة.',
    choose: 'أي مكان تقصد؟',
    chooseNote: 'يوجد مكانان معتمدان بهذا الاسم.',
    ask: (name: string) => `أين ${name}`,
  },
}

interface PlaceAnswerProps {
  block?: PlaceBlock | null
  locale: Locale
  onChoose?: (question: string) => void
}

export const PlaceAnswer: React.FC<PlaceAnswerProps> = ({ block, locale, onChoose }) => {
  if (!block || block.status === 'not_found') return null
  const copy = COPY[locale]

  if (block.status === 'ambiguous') {
    return (
      <section className="gem-place gem-place-clarify" aria-label={copy.choose}>
        <p className="gem-eyebrow">{copy.choose}</p>
        <p className="gem-place-note">{copy.chooseNote}</p>
        <ul className="gem-chip-row">
          {block.candidates.map((candidate) => (
            <li key={candidate.place_id}>
              <button type="button" className="gem-chip" onClick={() => onChoose?.(copy.ask(candidate.name))}>
                {candidate.name}
              </button>
            </li>
          ))}
        </ul>
      </section>
    )
  }

  const positioned = block.location_status === 'approved'
  return (
    <section className="gem-place" aria-label={copy.placement}>
      <header className="gem-place-head">
        <p className="gem-eyebrow">{copy.placement}</p>
        <h3 className="gem-place-name">{block.name}</h3>
      </header>

      {positioned ? (
        <dl className="gem-fact-row">
          {block.area_name && (
            <div className="gem-fact">
              <dt>{copy.area}</dt>
              <dd>{block.area_name}</dd>
            </div>
          )}
          {block.room_code && (
            <div className="gem-fact">
              <dt>{copy.room}</dt>
              <dd>{block.room_code}</dd>
            </div>
          )}
        </dl>
      ) : (
        <p className="gem-place-note gem-place-unavailable">{copy.unavailable}</p>
      )}

      {block.map_position?.status === 'unavailable' && (
        <aside className="gem-unmapped">
          <p className="gem-eyebrow">{copy.unmapped}</p>
          <p className="gem-place-note">{copy.unmappedNote}</p>
        </aside>
      )}

      <section className="gem-relations" aria-label={copy.relations}>
        <p className="gem-eyebrow">{copy.relations}</p>
        {block.nearby.length > 0 ? (
          <ul className="gem-relation-list">
            {block.nearby.map((neighbour) => (
              <li key={neighbour.place_id}>
                <span className="gem-relation-name">{neighbour.name}</span>
                {onChoose && (
                  <button
                    type="button"
                    className="gem-relation-link"
                    onClick={() => onChoose(copy.ask(neighbour.name))}
                  >
                    {copy.placement}
                  </button>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="gem-place-note">{copy.noNeighbours}</p>
        )}
        <p className="gem-place-note gem-place-footnote">{copy.relationsNote}</p>
      </section>
    </section>
  )
}
