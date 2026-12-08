interface PhoneBarProps {
  title: string
  detail?: string
  onBack: () => void
}

/** The map screen's top bar on phones: the trip, and the way back to the form to change it. */
export function PhoneBar({ title, detail, onBack }: PhoneBarProps) {
  return (
    <header className="phone-bar">
      <button type="button" className="phone-bar__back" onClick={onBack}>
        <span aria-hidden="true">←</span> Edit
      </button>
      <div className="phone-bar__text">
        <p className="phone-bar__title" title={title}>
          {title}
        </p>
        {detail && (
          <p className="phone-bar__detail" title={detail}>
            {detail}
          </p>
        )}
      </div>
    </header>
  )
}
