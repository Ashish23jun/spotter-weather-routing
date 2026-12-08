import type { Notice, Recommendation } from '@spotter/api-client'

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

/** The verdict and the reason the winner beat the runner-up (FR-6). */
export function RecommendationBanner({ recommendation }: { recommendation: Recommendation }) {
  const verdict = VERDICT[recommendation.verdict]
  return (
    <section className={`banner banner--${verdict.tone}`} aria-labelledby="recommendation-title">
      <h2 id="recommendation-title" className="banner__title">
        {verdict.title(recommendation.route_id)}
      </h2>
      <p className="banner__reason">{recommendation.reason}</p>
      {verdict.note && <p className="banner__note">{verdict.note}</p>}
    </section>
  )
}

/** Non-blocking warnings from the API (design doc §10.2). */
export function Notices({ notices }: { notices: readonly Notice[] }) {
  if (notices.length === 0) return null
  return (
    <ul className="notices" aria-label="Notes about this plan">
      {notices.map((n) => (
        <li key={n.code} className="notice">
          {n.message}
        </li>
      ))}
    </ul>
  )
}
