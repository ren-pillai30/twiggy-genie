import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { StageLabel } from './StageLabel'

afterEach(cleanup)

it('stays still on first load', () => {
  const { container } = render(<StageLabel text="Preparing" />)
  expect(container.querySelector('[class*="animate-"]')).toBeNull()
})

it('swaps to the new stage at once and drops the old one after it fades', () => {
  const { rerender } = render(<StageLabel text="Preparing" />)
  rerender(<StageLabel text="Delivered" />)
  expect(screen.getByText('Delivered').className).toContain('animate-stage-in')
  const old = screen.getByText('Preparing')
  expect(old.getAttribute('aria-hidden')).toBe('true')
  fireEvent(old, new Event('AnimationEvent' in window ? 'animationend' : 'webkitAnimationEnd', { bubbles: true }))
  expect(screen.queryByText('Preparing')).toBeNull()
  expect(screen.getByText('Delivered')).toBeTruthy()
})
