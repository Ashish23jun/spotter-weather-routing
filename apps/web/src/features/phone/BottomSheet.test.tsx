import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'

import { axeViolations } from '../../test/axe'
import { BottomSheet, type SheetSnap } from './BottomSheet'

function Harness({ initial = 'peek' }: { initial?: SheetSnap }) {
  const [snap, setSnap] = useState<SheetSnap>(initial)
  return (
    <BottomSheet snap={snap} onSnap={setSnap} label="Routes and checkpoints">
      <button type="button">Route A</button>
    </BottomSheet>
  )
}

const sheet = () => screen.getByRole('region', { name: 'Routes and checkpoints' })

describe('BottomSheet', () => {
  it('steps through its heights from the handle, without needing a drag', async () => {
    render(<Harness />)
    expect(sheet()).toHaveAttribute('data-snap', 'peek')
    const handle = screen.getByRole('button', { name: 'Show more details' })
    expect(handle).toHaveAttribute('aria-expanded', 'false')

    await userEvent.click(handle)
    expect(sheet()).toHaveAttribute('data-snap', 'half')
    expect(handle).toHaveAttribute('aria-expanded', 'true')

    await userEvent.click(handle)
    expect(sheet()).toHaveAttribute('data-snap', 'full')
    expect(handle).toHaveAccessibleName('Show less')

    await userEvent.click(handle)
    expect(sheet()).toHaveAttribute('data-snap', 'peek')
  })

  it('shrinks back with Escape from anywhere inside it', async () => {
    render(<Harness initial="full" />)
    await userEvent.click(screen.getByRole('button', { name: 'Route A' }))
    await userEvent.keyboard('{Escape}')
    expect(sheet()).toHaveAttribute('data-snap', 'peek')
  })

  it('has no accessibility violations', async () => {
    const { container } = render(<Harness initial="half" />)
    expect(await axeViolations(container)).toEqual([])
  })
})
