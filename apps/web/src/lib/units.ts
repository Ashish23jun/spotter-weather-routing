/**
 * Display units (design doc §12.6). The brief's rules are in miles, pounds, mph and inches, and
 * the API keeps them; this only changes what is shown. Metric is the default outside the few
 * countries that use imperial units, and the user can switch either way (remembered).
 */
import { useSyncExternalStore } from 'react'

export type UnitSystem = 'imperial' | 'metric'

export const KM_PER_MI = 1.609344
export const KG_PER_LB = 0.45359237
const MM_PER_IN = 25.4
const STORAGE_KEY = 'units'
/** Countries whose road distances and loads are imperial: the US, Liberia and Myanmar. */
const IMPERIAL_REGIONS = new Set(['US', 'LR', 'MM'])

export function defaultUnits(language: string = navigator.language): UnitSystem {
  try {
    const region = new Intl.Locale(language).maximize().region
    return region && IMPERIAL_REGIONS.has(region) ? 'imperial' : 'metric'
  } catch {
    return 'metric'
  }
}

function stored(): UnitSystem | null {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    return value === 'imperial' || value === 'metric' ? value : null
  } catch {
    return null // storage blocked (private mode): just don't remember
  }
}

let current: UnitSystem | null = null
const listeners = new Set<() => void>()

function snapshot(): UnitSystem {
  current ??= stored() ?? defaultUnits()
  return current
}

export function setUnitSystem(system: UnitSystem): void {
  current = system
  try {
    localStorage.setItem(STORAGE_KEY, system)
  } catch {
    // not remembered; still applied
  }
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

const number = (value: number, digits = 0) =>
  value.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })

/** Formatters for one unit system. Values come in the API's (imperial) units. */
export interface Units {
  system: UnitSystem
  /** "mi" or "km": the unit of positions along a route. */
  distanceUnit: 'mi' | 'km'
  weightUnit: 'lb' | 'kg'
  /** Miles → a number in the display unit. */
  distanceValue: (miles: number) => number
  /** "1,061 mi" / "1,708 km", with a no-break space so the unit never wraps away. */
  distance: (miles: number, digits?: number) => string
  weight: (lb: number) => string
  speed: (mph: number, digits?: number) => string
  rate: (inPerHour: number) => string
  temperature: (fahrenheit: number) => string
  /** A place along a route: "mile 123" / "km 198". */
  position: (miles: number) => string
}

export function unitsFor(system: UnitSystem): Units {
  const metric = system === 'metric'
  const distanceValue = (miles: number) => (metric ? miles * KM_PER_MI : miles)
  return {
    system,
    distanceUnit: metric ? 'km' : 'mi',
    weightUnit: metric ? 'kg' : 'lb',
    distanceValue,
    distance: (miles, digits = 0) =>
      `${number(distanceValue(miles), digits)} ${metric ? 'km' : 'mi'}`,
    weight: (lb) => (metric ? `${number(lb * KG_PER_LB)} kg` : `${number(lb)} lb`),
    speed: (mph, digits = 0) =>
      metric ? `${number(mph * KM_PER_MI, digits)} km/h` : `${number(mph, digits)} mph`,
    rate: (inPerHour) =>
      metric ? `${number(inPerHour * MM_PER_IN, 1)} mm/hr` : `${number(inPerHour, 2)} in/hr`,
    temperature: (f) => (metric ? `${Math.round(((f - 32) * 5) / 9)}°C` : `${Math.round(f)}°F`),
    position: (miles) => `${metric ? 'km' : 'mile'} ${number(distanceValue(miles))}`,
  }
}

/** The current display units, and a way to switch. Re-renders users when the system changes. */
export function useUnits(): Units & { setSystem: (system: UnitSystem) => void } {
  const system = useSyncExternalStore(subscribe, snapshot, () => 'imperial' as const)
  return { ...unitsFor(system), setSystem: setUnitSystem }
}
