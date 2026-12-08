import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'

import { DEFAULT_MAP_STYLE } from '../../lib/mapStyles'
import { LazyMapView } from './LazyMapView'

// MapLibre needs WebGL, which jsdom lacks: stand in for the map, failing on demand.
const map = vi.hoisted(() => ({ fail: false }))
vi.mock('./MapView', () => ({
  MapView: () => {
    if (map.fail) throw new Error('WebGL context lost')
    return <div>Map ready</div>
  },
}))

const props: ComponentProps<typeof LazyMapView> = {
  styleId: DEFAULT_MAP_STYLE,
  plan: undefined,
  heatmap: { field: null, visible: false },
}

describe('LazyMapView', () => {
  beforeEach(() => {
    map.fail = false
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })
  afterEach(() => vi.restoreAllMocks())

  it('shows a placeholder while the map code loads, then the map', async () => {
    render(<LazyMapView {...props} />)
    expect(screen.getByText('Loading the map…')).toBeInTheDocument()
    expect(await screen.findByText('Map ready')).toBeInTheDocument()
  })

  it('says the map failed, points to the planner and tries again', async () => {
    map.fail = true
    render(<LazyMapView {...props} />)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/map couldn't load.*in the planner/)

    map.fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Map ready')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
