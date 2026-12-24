import { expect, it, vi } from 'vitest'
import type { ToolResultPayload } from './api/types'
import { applyToolResult, type AppActions } from './appActions'

function run(name: string, data: unknown, ok = true): AppActions {
  const actions: AppActions = {
    refreshProfile: vi.fn(),
    showOrder: vi.fn(),
    showGroup: vi.fn(),
    setLanguage: vi.fn(),
    setTheme: vi.fn(),
  }
  const result: ToolResultPayload = { id: 'c', name, ok, data, code: null, message: null, details: null }
  applyToolResult(result, actions)
  return actions
}

const GROUP = { id: 'g', items: [] }

it('refreshes the saved profile after Genie changes it, and not after a refusal', () => {
  expect(run('update_profile', { diet: 'veg' }).refreshProfile).toHaveBeenCalledOnce()
  expect(run('update_profile', null, false).refreshProfile).not.toHaveBeenCalled()
})

it('opens the tracked order', () => {
  const order = { order_id: 'o', status_history: [] }
  expect(run('track_order', order).showOrder).toHaveBeenCalledWith(order)
})

it('shows the user’s own group order but not a friend’s', () => {
  expect(run('start_group_order', GROUP).showGroup).toHaveBeenCalledWith(GROUP, false)
  expect(run('checkout_group_order', { cart: {}, group: GROUP }).showGroup).toHaveBeenCalledWith(GROUP, true)
  expect(run('view_group_order', { ...GROUP, id: null }).showGroup).not.toHaveBeenCalled()
})

it('changes only the setting that was asked for', () => {
  const actions = run('change_app_setting', { language: null, theme: 'dark' })
  expect(actions.setTheme).toHaveBeenCalledWith('dark')
  expect(actions.setLanguage).not.toHaveBeenCalled()
  expect(run('change_app_setting', { language: 'french', theme: null }).setLanguage).not.toHaveBeenCalled()
})
