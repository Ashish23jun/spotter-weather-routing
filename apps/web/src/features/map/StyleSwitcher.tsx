import { MAP_STYLES, type MapStyleId } from '../../lib/mapStyles'

interface StyleSwitcherProps {
  value: MapStyleId
  onChange: (id: MapStyleId) => void
}

/** Segmented control built on native radio inputs (keyboard + screen-reader friendly). */
export function StyleSwitcher({ value, onChange }: StyleSwitcherProps) {
  return (
    <fieldset className="style-switcher">
      <legend className="visually-hidden">Map style</legend>
      {MAP_STYLES.map((style) => (
        <label key={style.id} className={value === style.id ? 'is-active' : undefined}>
          <input
            type="radio"
            name="map-style"
            className="visually-hidden"
            value={style.id}
            checked={value === style.id}
            onChange={() => onChange(style.id)}
          />
          {style.label}
        </label>
      ))}
    </fieldset>
  )
}
