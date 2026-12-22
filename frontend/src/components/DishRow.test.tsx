import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { LanguageProvider } from '../i18n/LanguageProvider'
import { DishRow } from './DishRow'

afterEach(cleanup)

it('renders vendor markup as plain text', () => {
  const payload = '<img src=x onerror=alert(1)><script>alert(2)</script>'
  const { container } = render(
    <DishRow name={payload} price={10} dietType="veg" isJain={false} description={payload} tags={[payload]} action={null} />,
    { wrapper: LanguageProvider },
  )
  expect(screen.getAllByText(payload)).toHaveLength(3)
  expect(container.querySelector('img, script')).toBeNull()
})
