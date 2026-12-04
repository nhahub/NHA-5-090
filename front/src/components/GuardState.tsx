import React from 'react'

type Locale = 'ar' | 'en'
type Decision = 'allow' | 'qualify' | 'clarify' | 'redirect' | 'block'

const DESCRIPTOR: Record<Decision, Record<Locale, string>> = {
  allow: { en: 'Approved record · verified citation', ar: 'سجل معتمد · استشهاد موثق' },
  qualify: { en: 'Approved content does not cover this', ar: 'المحتوى المعتمد لا يغطي هذا' },
  clarify: { en: 'Disambiguation required', ar: 'مطلوب توضيح' },
  redirect: { en: 'Outside the curatorial scope', ar: 'خارج النطاق المعتمد' },
  block: { en: 'Blocked by the safety protocol', ar: 'محظور بموجب بروتوكول السلامة' },
}

const LABEL: Record<Locale, string> = { en: 'Guard state', ar: 'حالة الحارس' }

export const GuardState: React.FC<{ decision?: Decision; locale: Locale }> = ({ decision, locale }) => {
  if (!decision) return null
  return (
    <div className={`gem-state gem-state-${decision}`}>
      <span className="gem-state-label">{LABEL[locale]}</span>
      <span className="gem-state-pill">{decision}</span>
      <span className="gem-state-descriptor">{DESCRIPTOR[decision][locale]}</span>
    </div>
  )
}
