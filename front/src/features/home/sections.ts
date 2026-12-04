// Static Figma content for the home page (English only for now).
export const SECTIONS = {
  nav: ['Discover', 'Museum Map', 'Artefacts', 'Historical Characters', 'Tours', 'Concierge'],
  arch: {
    lead: 'Conceived as a dialogue between modern engineering and ancient solar orientation, the structure harmonizes with the desert plateau.',
    items: [
      { roman: 'I.', tag: 'Monumental Axis', title: 'Giza Plateau Line', text: 'The plan is structured around fan-shaped radial lines originating directly from the apex of the three Giza pyramids, physically binding modern Cairo to antiquity.', foot: '↗ Radial geometric design' },
      { roman: 'II.', tag: 'Threshold', title: 'The Grand Atrium', text: 'A towering glass-canopied hall engineered to welcome natural desert light. It frames the colossal 3,200-year-old statue of Ramses II as an unshakeable guardian.', foot: '↗ Diffuse solar filtration' },
      { roman: 'III.', tag: 'Chronological Ascent', title: 'The Grand Staircase', text: 'A continuous chronological climb featuring monumental royal effigies, leading visitors up sixty-four stairs straight toward a panorama of the pyramids.', foot: '↗ Four sequential tiers' },
    ],
  },
  wings: [
    { level: 'Level 0 · Entrance', title: 'Grand Atrium', text: 'Houses the colossal 82-ton statue of Ramses II and the Victory Column of Merneptah in a soaring limestone hall.', time: '35 min visit', note: 'Wing Alpha' },
    { level: 'Levels 1 – 3', title: 'Grand Staircase', text: 'Four ascending galleries organized by Royal Image, Divine Places, The Gods, and Final Journeys.', time: '45 min visit', note: '64 Monumental Steps' },
    { level: 'Level 3 · Dedicated wing', title: 'Tutankhamun Galleries', text: "The first comprehensive unified display of the boy king's tomb assemblage including gold shrines, beds, and regalia.", time: '90 min visit', note: 'Tomb KV62 Collection' },
    { level: 'Separate specialized hall', title: 'Solar Boat Pavilion', text: 'Purpose-built structure safeguarding the reconstructed 4,600-year-old cedarwood vessel of King Khufu.', time: '40 min visit', note: 'Old Kingdom Cedar' },
  ],
  artefacts: {
    lead: 'Cross-referenced archaeological listings with accession records and academic provenance notes.',
    items: [
      { id: 'JE-60672', era: '18th Dynasty', material: 'Gold & semi-precious stone', place: 'KV62 / Valley of the Kings', title: 'The Golden Mask of Tutankhamun', text: 'Masterwork of royal metalworking representing the sovereign with idealized features, an osiride beard, and protective cobra and vulture nemes deities.', stat: '10.23 kg' },
      { id: 'CG-14', era: '4th Dynasty', material: 'Anorthosite gneiss', place: 'Valley Temple of Khafre', title: 'Khafre Enthroned', text: "Sublime Old Kingdom sculpture depicting Khafre protected by Horus, whose wings embrace the royal head, symbolizing the monarch's divine living legitimacy.", stat: '168 cm Height' },
      { id: 'EA-10470', era: '19th Dynasty', material: 'Pigment on papyrus', place: 'Theban Necropolis', title: 'Papyrus of Ani (Judgment Vignette)', text: "Exquisite manuscript fragment from the Egyptian Book of the Dead illustrating Ani's soul facing the scales of Ma'at before entering the eternal realm of Osiris.", stat: 'Illustrated Cursive' },
    ],
  },
  tours: {
    lead: 'Structured exploration tracks organized around historical themes, dynasties, and physical walking tempo.',
    items: [
      { track: 'Track 01', min: 60, stops: 8, title: "The Pharaoh's Legacy", text: 'A fast-paced journey connecting the ten most renowned monuments, from the Ramses II Colossus to the golden shrines.' },
      { track: 'Track 02', min: 110, stops: 14, title: 'Eternity & The Afterlife', text: 'Immerse in funerary beliefs, mummification rites, sarcophagi, and the complete Tutankhamun tomb inventory.' },
      { track: 'Track 03', min: 75, stops: 11, title: 'Queens, Priests & Power', text: 'Examine non-pharaonic authority, female rulers like Hatshepsut, royal scribes, and high priests of Amun.' },
      { track: 'Track 04', min: 90, stops: 10, title: 'Ancient Master Builders', text: 'Survey quarrying instruments, architectural papyri, astronomical alignments, and the cedar Khufu solar barque.' },
    ],
  },
  voices: {
    lead: 'Engage with pedagogical, role-play dialogues informed by primary texts and stone inscriptions.',
    items: [
      { era: 'Old Kingdom · 4th Dynasty', name: 'Khufu (Cheops)', reign: 'Reign: c. 2589–2566 BCE', text: 'Discuss the engineering logistics of the Giza Plateau, the sacred purpose of the solar boats, and stone transport along the Nile floodwaters.' },
      { era: 'New Kingdom · 18th Dynasty', name: 'Ahmose I', reign: 'Reign: c. 1550–1525 BCE', text: 'Explore the expulsion of the Hyksos invaders, the reunification of Upper and Lower Egypt, and the military innovations that birthed the New Kingdom.' },
      { era: 'Ptolemaic Kingdom', name: 'Cleopatra VII', reign: 'Reign: 51–30 BCE', text: 'Probe Mediterranean diplomacy, multilingual governance in Alexandria, and the fusion of Hellenistic Greek and sacred Egyptian traditions.' },
    ],
  },
  concierge: {
    lead: 'Need historical context or help locating an exhibit wing? Our educational concierge answers questions using grounded archaeological citations from peer-reviewed excavation catalogs.',
    prompts: ['"Where is the statue of Khafre?"', '"How heavy is the Ramses Colossus?"', '"Explain the Solar Boat discovery"'],
  },
  footer: ['Discover', 'Museum Map', 'Artefacts', 'Historical Characters', 'Curated Tours', 'Museum Concierge', 'Official Visit Info ↗', 'Privacy & Ethics'],
} as const
