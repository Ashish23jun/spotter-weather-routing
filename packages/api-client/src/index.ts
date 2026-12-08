/**
 * Typed API contract shared by the web app.
 * `schema.d.ts` is generated from the Django OpenAPI schema with `make client`;
 * CI fails if it is out of date.
 */
import type { components, paths } from './schema'

export type { components, paths }
export type Schemas = components['schemas']

// Named shapes the web app uses (design doc §10).
export type PlanRequest = Schemas['PlanRequest']
export type PlaceInput = Schemas['PlaceInputRequest']
export type PlanResponse = Schemas['PlanResponse']
export type Route = Schemas['Route']
export type Checkpoint = Schemas['Checkpoint']
export type Stop = Schemas['Stop']
export type RiskSegment = Schemas['RiskSegment']
export type Recommendation = Schemas['Recommendation']
export type Notice = Schemas['Notice']
export type HeatmapGrid = Schemas['HeatmapGrid']
export type HeatmapRequest = Schemas['HeatmapRequest']
export type HeatmapResponse = Schemas['HeatmapResponse']
export type Place = Schemas['Place']
export type GeocodeResponse = Schemas['GeocodeResponse']
export type ApiErrorBody = Schemas['Error']

/** Risk level index used everywhere: 0 Low … 4 No Travel (design doc §5). */
export type RiskLevel = 0 | 1 | 2 | 3 | 4
