import type { Checkpoint, Route, Stop } from '@spotter/api-client'

export type TimelineRow =
  | { kind: 'checkpoint'; mile: number; checkpoint: Checkpoint }
  | { kind: 'stop'; mile: number; stop: Stop }

/** Checkpoints and HOS stops in driving order; a stop at a checkpoint's mile comes after it. */
export function timelineRows(route: Route): TimelineRow[] {
  const rows: TimelineRow[] = [
    ...route.checkpoints.map((checkpoint) => ({
      kind: 'checkpoint' as const,
      mile: checkpoint.mile,
      checkpoint,
    })),
    ...route.stops.map((stop) => ({ kind: 'stop' as const, mile: stop.mile, stop })),
  ]
  return rows.sort((a, b) => a.mile - b.mile || (a.kind === 'stop' ? 1 : -1))
}
