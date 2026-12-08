/** The browser's location, asked for only when the user chooses "My location" (design doc §12.2). */

export interface UserLocation {
  lat: number
  lon: number
  /** Radius of the 68% confidence circle, in metres. */
  accuracyM: number
}

export class LocationError extends Error {
  override name = 'LocationError'
}

const MESSAGES: Record<number, string> = {
  1: "Location access is blocked. Allow it in your browser's site settings, or type a place.",
  2: "Your location isn't available right now. Type a place or pick it on the map.",
  3: 'Finding your location took too long. Try again.',
}

export function canLocate(): boolean {
  return typeof navigator !== 'undefined' && 'geolocation' in navigator
}

export function currentLocation(): Promise<UserLocation> {
  if (!canLocate())
    return Promise.reject(new LocationError("This browser can't share your location."))
  if (typeof window !== 'undefined' && window.isSecureContext === false)
    return Promise.reject(new LocationError('Location needs a secure (https) connection.'))
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      ({ coords }) =>
        resolve({ lat: coords.latitude, lon: coords.longitude, accuracyM: coords.accuracy }),
      (error) => reject(new LocationError(MESSAGES[error.code] ?? MESSAGES[2])),
      // A city-level fix is enough for a trip's start; a fresh GPS fix can take a minute.
      { enableHighAccuracy: false, timeout: 15_000, maximumAge: 5 * 60_000 },
    )
  })
}

/** Whether the user already allowed location, so it can be used without a prompt. */
export async function locationAlreadyAllowed(): Promise<boolean> {
  try {
    const status = await navigator.permissions?.query({ name: 'geolocation' })
    return status?.state === 'granted'
  } catch {
    return false // Permissions API missing or the name unsupported: just don't assume.
  }
}
