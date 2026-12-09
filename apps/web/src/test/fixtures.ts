import type { Checkpoint, PlanResponse, Route } from '@spotter/api-client'

export function checkpoint(overrides: Partial<Checkpoint> = {}): Checkpoint {
  return {
    seq: 0,
    mile: 0,
    lat: 40,
    lon: -100,
    eta: '2026-12-09T14:00:00Z',
    coverage_mi: [0, 12.5],
    weather: {
      wind_mph: 12,
      gust_mph: 20,
      rain_in_hr: 0,
      snow_in_hr: 0,
      temp_f: 41,
      code: 3,
      summary: 'Overcast',
    },
    level: 0,
    dominant: 'wind',
    factors: [
      { condition: 'wind', value: 12, level: 0, rule: 'THRESHOLD' },
      { condition: 'rain', value: 0, level: 0, rule: 'THRESHOLD' },
      { condition: 'snow', value: 0, level: 0, rule: 'THRESHOLD' },
    ],
    ...overrides,
  }
}

function route(id: string, rank: number, overrides: Partial<Route> = {}): Route {
  return {
    id,
    via: `I ${rank}0`,
    distance_mi: 240 + rank * 10,
    drive_seconds: 13_680 + rank * 600,
    total_seconds: 13_680 + rank * 600,
    arrival: '2026-12-09T17:48:00Z',
    geometry: [
      [-100, 40],
      [-99, 40],
    ],
    vertex_offsets_s: [0, 13_680],
    risk_segments: [
      {
        level: 0,
        coords: [
          [-100, 40],
          [-99, 40],
        ],
      },
    ],
    checkpoints: [
      checkpoint(),
      checkpoint({ seq: 1, mile: 25, eta: '2026-12-09T14:25:00Z' }),
      checkpoint({ seq: 2, mile: 50, eta: '2026-12-09T14:50:00Z' }),
    ],
    stops: [],
    metrics: {
      miles_by_level: { low: 240, moderate: 0, high: 0, severe: 0, no_travel: 0 },
      avg_risk: 0,
      max_level: 0,
      worst_checkpoint_seq: 0,
    },
    rank,
    recommended: rank === 1,
    ...overrides,
  }
}

/** A Dallas → Houston plan where Route B is windy (Severe for this load) and ranked last. */
export function planFixture(): PlanResponse {
  const windy = checkpoint({
    seq: 1,
    mile: 25,
    eta: '2026-12-09T14:25:00Z',
    level: 3,
    weather: { ...checkpoint().weather, wind_mph: 38, gust_mph: 52 },
    factors: [
      { condition: 'wind', value: 38, level: 3, rule: 'LOAD_WIND_35_44_OVER_40000_LB' },
      { condition: 'rain', value: 0, level: 0, rule: 'THRESHOLD' },
      { condition: 'snow', value: 0, level: 0, rule: 'THRESHOLD' },
    ],
  })
  return {
    origin: { label: 'Dallas, TX', lat: 32.78, lon: -96.8 },
    destination: { label: 'Houston, TX', lat: 29.76, lon: -95.37 },
    departure: '2026-12-09T14:00:00Z',
    load_lb: 42_000,
    interval_mi: 25,
    apply_hos: true,
    driving_rules: 'US',
    provider: 'valhalla',
    truck_aware: true,
    routes: [
      route('A', 1),
      route('B', 3, {
        checkpoints: [checkpoint(), windy, checkpoint({ seq: 2, mile: 50 })],
        stops: [
          {
            type: 'break',
            mile: 30,
            lat: 40,
            lon: -99.5,
            start: '2026-12-09T14:30:00Z',
            end: '2026-12-09T15:00:00Z',
          },
        ],
        metrics: {
          miles_by_level: { low: 225, moderate: 0, high: 0, severe: 25, no_travel: 0 },
          avg_risk: 0.31,
          max_level: 3,
          worst_checkpoint_seq: 1,
        },
      }),
      route('C', 2),
    ],
    recommendation: {
      route_id: 'A',
      verdict: 'CLEAR',
      criterion: 'severe_mi',
      reason: '0 Severe miles vs 25.0 on Route B',
      runner_up_id: 'C',
      winner_value: 0,
      runner_up_value: 0,
      ranking: ['A', 'C', 'B'],
    },
    heatmap_grid: { step_deg: 0.25, nodes: [[-100, 40]] },
    warnings: [
      {
        code: 'OVERWEIGHT',
        message: 'Load plus truck (85,000 lb) exceeds the 80,000 lb US federal limit.',
        gross_lb: 85_000,
        limit_lb: 80_000,
      },
    ],
  }
}

/** A fetch Response with a JSON body. */
export function jsonResponse(
  body: unknown,
  status = 200,
  headers: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}
