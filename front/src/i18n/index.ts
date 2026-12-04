// Basic i18n initialization placeholder
export type Locale = 'en' | 'ar'

export interface I18nConfig {
  defaultLocale: Locale
  supportedLocales: Locale[]
}

export const i18nConfig: I18nConfig = {
  defaultLocale: 'en',
  supportedLocales: ['en', 'ar'],
}
