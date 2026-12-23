import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, expect, it } from 'vitest'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { Dialog } from './Dialog'

afterEach(cleanup)

function Nested() {
  const [outer, setOuter] = useState(false)
  const [inner, setInner] = useState(false)
  return (
    <>
      <button onClick={() => setOuter(true)}>open outer</button>
      {outer && (
        <Dialog title="Outer" onClose={() => setOuter(false)}>
          <button onClick={() => setInner(true)}>open inner</button>
          <textarea aria-label="note" />
        </Dialog>
      )}
      {inner && (
        <Dialog title="Inner" onClose={() => setInner(false)}>
          body
        </Dialog>
      )}
    </>
  )
}

it('closes one dialog per Escape and hands focus back to each opener', async () => {
  const user = userEvent.setup()
  render(<Nested />, { wrapper: LanguageProvider })
  await user.click(screen.getByText('open outer'))
  await user.click(screen.getByText('open inner'))
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Inner' })).toBeNull()
  expect(screen.getByRole('dialog', { name: 'Outer' })).toBeTruthy()
  expect(document.activeElement).toBe(screen.getByText('open inner'))
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(document.activeElement).toBe(screen.getByText('open outer'))
})

it('keeps text areas inside the focus loop', async () => {
  const user = userEvent.setup()
  render(<Nested />, { wrapper: LanguageProvider })
  await user.click(screen.getByText('open outer'))
  await user.click(screen.getByLabelText('note'))
  await user.tab()
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Close' }))
})
