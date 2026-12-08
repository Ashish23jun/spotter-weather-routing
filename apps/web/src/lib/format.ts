/** Display formatting. Times are UTC on the wire and shown in the browser's time zone. */

/** "18 h 05 min", or "18h 05m" with `compact` (for tight layouts). */
export function formatDuration(seconds: number, { compact = false } = {}): string {
  const totalMinutes = Math.round(seconds / 60)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  const [h, m] = compact ? ['h', 'm'] : [' h', ' min']
  if (hours === 0) return `${minutes}${m}`
  return `${hours}${h} ${String(minutes).padStart(2, '0')}${m}`
}

/** "1,061 mi", with a no-break space so the unit never wraps away from the number. */
export function formatMiles(miles: number, digits = 0): string {
  return `${miles.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}\u00a0mi`
}

/** Used only to read the time-zone abbreviation. */
const dateTime = new Intl.DateTimeFormat('en-US', {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
  timeZoneName: 'short',
})

/** Value for an `<input type="datetime-local">` in the browser's time zone. */
export function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  )
}

/** The next half hour from `now` (FR-1 default departure). */
export function nextHalfHour(now: Date = new Date()): Date {
  const next = new Date(now)
  next.setSeconds(0, 0)
  next.setMinutes(now.getMinutes() < 30 ? 30 : 60)
  return next
}

const dayTime = new Intl.DateTimeFormat('en-US', {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

/** "Tue 2:00 PM", for tables whose time zone is stated once (see `timeZoneLabel`). */
export function formatDayTime(iso: string): string {
  return dayTime.format(new Date(iso))
}

/** The browser's time-zone abbreviation at `date`, e.g. "CST". */
export function timeZoneLabel(date: Date = new Date()): string {
  const part = dateTime.formatToParts(date).find((p) => p.type === 'timeZoneName')
  return part?.value ?? 'local time'
}
