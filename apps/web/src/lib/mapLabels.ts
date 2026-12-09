/**
 * Map labels in one language (design doc FR-9). OpenFreeMap's styles print a place's Latin
 * name next to its local one ("Damascus دمشق"), so a trip across borders shows a different
 * script in every country. The vector tiles carry each place's name in about 80 languages; we
 * show the user's language, then English, then a Latin transliteration, then the local name.
 */
import type { ExpressionSpecification, StyleSpecification } from 'maplibre-gl'

/** OSM language keys that differ from what browsers report. */
const ALIASES: Record<string, string> = { nb: 'no', nn: 'no' }

/**
 * Tile language keys for a browser's languages, most wanted first: "en-IN" → ["en"],
 * "zh-TW" → ["zh-Hant", "zh"]. Always ends with English, the usual fallback.
 */
export function labelLanguages(locales: readonly string[] = browserLocales()): string[] {
  const keys: string[] = []
  const add = (key: string) => {
    if (!keys.includes(key)) keys.push(key)
  }
  for (const locale of locales) {
    let tag: Intl.Locale
    try {
      tag = new Intl.Locale(locale)
    } catch {
      continue // not a language tag
    }
    const language = ALIASES[tag.language] ?? tag.language
    if (language === 'zh') {
      const traditional = tag.maximize().script === 'Hant'
      add(traditional ? 'zh-Hant' : 'zh-Hans')
    }
    add(language)
  }
  add('en')
  return keys
}

function browserLocales(): readonly string[] {
  if (typeof navigator === 'undefined') return []
  return navigator.languages.length ? navigator.languages : [navigator.language]
}

/** A label's text: the first name the place has, in `languages` order, then any name at all. */
export function labelExpression(languages: readonly string[]): ExpressionSpecification {
  const fields = [...languages.map((l) => `name:${l}`), 'name_en', 'name:latin', 'name']
  return ['coalesce', ...fields.map((f): ExpressionSpecification => ['get', f])]
}

/**
 * True for a text field that prints a name, as an expression (`["get", "name:latin"]`) or a
 * token string (`"{name:latin}"`); road-number shields (`ref`) are left alone.
 */
function showsName(textField: unknown): boolean {
  return /\bname\b|\bname[:_]/.test(JSON.stringify(textField) ?? '')
}

/** The style with every name label in `languages`. A new object: the input is not changed. */
export function localizeStyle(
  style: StyleSpecification,
  languages: readonly string[],
): StyleSpecification {
  const text = labelExpression(languages)
  return {
    ...style,
    layers: style.layers.map((layer) =>
      layer.type === 'symbol' && layer.layout && showsName(layer.layout['text-field'])
        ? { ...layer, layout: { ...layer.layout, 'text-field': text } }
        : layer,
    ),
  }
}
