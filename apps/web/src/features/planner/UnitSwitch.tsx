import { type UnitSystem, useUnits } from '../../lib/units'

const OPTIONS: readonly { system: UnitSystem; label: string; name: string }[] = [
  { system: 'imperial', label: 'mi · lb', name: 'Miles and pounds' },
  { system: 'metric', label: 'km · kg', name: 'Kilometres and kilograms' },
]

/** Display units for the whole app. The API's numbers stay imperial; only what is shown changes. */
export function UnitSwitch() {
  const { system, setSystem } = useUnits()
  return (
    <fieldset className="unit-switch">
      <legend className="visually-hidden">Units</legend>
      {OPTIONS.map((option) => (
        <label key={option.system} className={system === option.system ? 'is-active' : undefined}>
          <input
            type="radio"
            name="units"
            className="visually-hidden"
            checked={system === option.system}
            onChange={() => setSystem(option.system)}
            aria-label={option.name}
          />
          <span aria-hidden="true">{option.label}</span>
        </label>
      ))}
    </fieldset>
  )
}
