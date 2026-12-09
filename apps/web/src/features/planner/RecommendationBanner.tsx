import type { Notice, PlanResponse, Recommendation } from '@spotter/api-client'

import { useUnits } from '../../lib/units'
import { noticeText } from './notices'

const VERDICT: Record<
  Recommendation['verdict'],
  { tone: string; title: (id: string) => string; note?: string }
> = {
  CLEAR: { tone: 'clear', title: (id) => `Take Route ${id}: clear conditions` },
  CAUTION: {
    tone: 'caution',
    title: (id) => `Take Route ${id}, with caution`,
    note: 'Some stretches have High risk. Check the highlighted checkpoints.',
  },
  SEVERE: {
    tone: 'severe',
    title: (id) => `Route ${id} is the safest, but has severe weather`,
    note: 'Every option crosses Severe conditions. Consider a later departure.',
  },
  NO_SAFE_ROUTE: {
    tone: 'danger',
    title: () => 'No safe route at this departure time',
    note: 'Every route crosses No Travel conditions. Delay departure until conditions clear.',
  },
}

/** Verdicts where the next step is to see when the weather improves (design doc §13). */
const SUGGEST_WAITING: ReadonlySet<Recommendation['verdict']> = new Set(['SEVERE', 'NO_SAFE_ROUTE'])

interface RecommendationBannerProps {
  recommendation: Recommendation
  /** Shows the heatmap and plays the next 48 hours on the map. */
  onWatchWeather?: () => void
}

/** The verdict and the reason the winner beat the runner-up (FR-6). */
export function RecommendationBanner({
  recommendation,
  onWatchWeather,
}: RecommendationBannerProps) {
  const verdict = VERDICT[recommendation.verdict]
  return (
    <section className={`banner banner--${verdict.tone}`} aria-labelledby="recommendation-title">
      <h2 id="recommendation-title" className="banner__title">
        {verdict.title(recommendation.route_id)}
      </h2>
      <p className="banner__reason">{recommendation.reason}</p>
      {verdict.note && <p className="banner__note">{verdict.note}</p>}
      {onWatchWeather && SUGGEST_WAITING.has(recommendation.verdict) && (
        <button type="button" className="button button--secondary" onClick={onWatchWeather}>
          Watch the next 48 hours on the map
        </button>
      )}
    </section>
  )
}

/** Non-blocking warnings from the API (design doc §10.2). */
export function Notices({
  notices,
  rules,
}: {
  notices: readonly Notice[]
  /** Whose weight limit an OVERWEIGHT notice refers to. */
  rules: PlanResponse['driving_rules']
}) {
  const units = useUnits()
  if (notices.length === 0) return null
  return (
    <ul className="notices" aria-label="Notes about this plan">
      {notices.map((n) => (
        <li key={n.code} className="notice">
          {noticeText(n, units, rules)}
        </li>
      ))}
    </ul>
  )
}
