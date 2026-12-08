import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { axeViolations } from '../../test/axe'
import { UnitSwitch } from './UnitSwitch'

describe('UnitSwitch', () => {
  it('switches the display units and remembers them', async () => {
    const { container } = render(<UnitSwitch />)
    expect(screen.getByRole('radio', { name: 'Miles and pounds' })).toBeChecked()
    await userEvent.click(screen.getByRole('radio', { name: 'Kilometres and kilograms' }))
    expect(screen.getByRole('radio', { name: 'Kilometres and kilograms' })).toBeChecked()
    expect(localStorage.getItem('units')).toBe('metric')
    expect(await axeViolations(container)).toEqual([])
  })
})
