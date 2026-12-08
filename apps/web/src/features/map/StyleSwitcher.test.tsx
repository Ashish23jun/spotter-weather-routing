import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { StyleSwitcher } from './StyleSwitcher'

describe('StyleSwitcher', () => {
  it('marks the active style and reports changes', async () => {
    const onChange = vi.fn<(id: string) => void>()
    render(<StyleSwitcher value="positron" onChange={onChange} />)

    expect(screen.getByRole('radio', { name: 'Positron' })).toBeChecked()
    await userEvent.click(screen.getByRole('radio', { name: 'Dark' }))
    expect(onChange).toHaveBeenCalledWith('dark')
  })
})
