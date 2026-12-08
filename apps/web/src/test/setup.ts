import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'

import { setUnitSystem } from '../lib/units'

// Display units are remembered app-wide; each test starts in the jsdom locale's (en-US) units.
// Unmount first, so the reset doesn't re-render a finished test's components.
afterEach(() => {
  cleanup()
  setUnitSystem('imperial')
  localStorage.clear()
})
