import { prefersReducedMotion } from './motion'

/**
 * Scroll an element into view only as far as needed (no jump when it is already visible),
 * smoothly unless the user asked for reduced motion. Safe where `scrollIntoView` is missing
 * (jsdom in tests).
 */
export function reveal(element: Element | null): void {
  if (!element?.scrollIntoView) return
  element.scrollIntoView({ block: 'nearest', behavior: prefersReducedMotion() ? 'auto' : 'smooth' })
}
