/** Whether the user asked the system for less motion (false where matchMedia is missing). */
export function prefersReducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}
