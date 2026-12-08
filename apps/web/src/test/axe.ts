import axe from 'axe-core'

/**
 * Accessibility violations in a rendered tree (WCAG 2.2 A/AA and axe best practices).
 * Colour contrast is left out: jsdom computes no styles, so it is checked in a real browser
 * instead (design doc §12.5).
 */
export async function axeViolations(container: Element): Promise<string[]> {
  const result = await axe.run(container, {
    runOnly: {
      type: 'tag',
      values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'],
    },
    rules: { 'color-contrast': { enabled: false }, region: { enabled: false } },
  })
  return result.violations.map(
    (v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(' ')).join(', ')})`,
  )
}
