import { type PointerEvent, type ReactNode, useEffect, useId, useRef } from 'react'

/** Small shows the verdict, half the route cards, full the checkpoint list. */
export type SheetSnap = 'peek' | 'half' | 'full'

const ORDER: readonly SheetSnap[] = ['peek', 'half', 'full']
const NEXT: Record<SheetSnap, SheetSnap> = { peek: 'half', half: 'full', full: 'peek' }
/** A press that moves less than this is a tap, not a drag. */
const DRAG_THRESHOLD_PX = 6
/** How far a release "throws" the sheet: velocity (px/ms) times this, in ms. */
const THROW_MS = 200

interface BottomSheetProps {
  snap: SheetSnap
  onSnap: (snap: SheetSnap) => void
  label: string
  children: ReactNode
}

interface Drag {
  startY: number
  startHeight: number
  lastY: number
  lastTime: number
  velocity: number
  moved: boolean
}

/**
 * The phone's pull-up sheet over the map (design doc §12.2). Heights come from CSS (a fixed
 * peek, 55% and full height of the map area); dragging sets the height directly, without React
 * renders, and the release snaps to the nearest height in the direction of the throw. Dragging
 * is never the only way: the handle is a button that steps through the heights, and Escape
 * shrinks the sheet back.
 */
export function BottomSheet({ snap, onSnap, label, children }: BottomSheetProps) {
  const sheet = useRef<HTMLElement>(null)
  const drag = useRef<Drag | null>(null)
  const dragged = useRef(false)
  const bodyId = useId()

  // Escape shrinks an open sheet (focus anywhere inside it).
  useEffect(() => {
    const el = sheet.current
    if (!el || snap === 'peek') return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.stopPropagation()
      onSnap('peek')
    }
    el.addEventListener('keydown', onKey)
    return () => el.removeEventListener('keydown', onKey)
  }, [snap, onSnap])

  function heights(): Record<SheetSnap, number> {
    const el = sheet.current
    const area = el?.parentElement?.clientHeight ?? 0
    const css = el ? getComputedStyle(el) : null
    const peek = parseFloat(css?.getPropertyValue('--sheet-peek') ?? '') || 160
    const top = parseFloat(css?.getPropertyValue('--sheet-top') ?? '') || 72
    return { peek, half: area * 0.55, full: Math.max(peek, area - top) }
  }

  function onPointerDown(event: PointerEvent<HTMLButtonElement>) {
    const el = sheet.current
    if (!el || event.button !== 0) return
    event.currentTarget.setPointerCapture?.(event.pointerId) // missing in some test DOMs
    const height = el.getBoundingClientRect().height
    drag.current = {
      startY: event.clientY,
      startHeight: height,
      lastY: event.clientY,
      lastTime: event.timeStamp,
      velocity: 0,
      moved: false,
    }
  }

  function onPointerMove(event: PointerEvent<HTMLButtonElement>) {
    const d = drag.current
    const el = sheet.current
    if (!d || !el) return
    const up = d.startY - event.clientY
    if (!d.moved && Math.abs(up) < DRAG_THRESHOLD_PX) return
    d.moved = true
    const { peek, full } = heights()
    el.dataset.dragging = 'true'
    el.style.height = `${Math.min(full, Math.max(peek, d.startHeight + up))}px`
    const dt = event.timeStamp - d.lastTime
    if (dt > 0) d.velocity = (d.lastY - event.clientY) / dt
    d.lastY = event.clientY
    d.lastTime = event.timeStamp
  }

  function endDrag(snapToNearest: boolean) {
    const d = drag.current
    const el = sheet.current
    drag.current = null
    if (!d?.moved || !el) return
    dragged.current = true // the click that follows a drag is not a tap
    const target = el.getBoundingClientRect().height + d.velocity * THROW_MS
    const h = heights()
    const nearest = ORDER.reduce((best, s) =>
      Math.abs(h[s] - target) < Math.abs(h[best] - target) ? s : best,
    )
    // Hand the height back to CSS, which animates it to the chosen snap.
    delete el.dataset.dragging
    el.style.height = ''
    if (snapToNearest) onSnap(nearest)
  }

  return (
    <section ref={sheet} className="sheet" data-snap={snap} aria-label={label}>
      <button
        type="button"
        className="sheet__handle"
        aria-label={snap === 'full' ? 'Show less' : 'Show more details'}
        aria-expanded={snap !== 'peek'}
        aria-controls={bodyId}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={() => endDrag(true)}
        onPointerCancel={() => endDrag(false)}
        onClick={() => {
          if (dragged.current) {
            dragged.current = false
            return
          }
          onSnap(NEXT[snap])
        }}
      >
        <span className="sheet__grip" aria-hidden="true" />
      </button>
      <div id={bodyId} className="sheet__body">
        {children}
      </div>
    </section>
  )
}
