import { isRecord } from './api/client'
import type { GroupOrder, OrderOut, ToolResultPayload } from './api/types'
import type { Language } from './i18n/strings'
import type { Theme } from './theme/context'

export interface AppActions {
  refreshProfile: () => void
  showOrder: (order: OrderOut) => void
  showGroup: (group: GroupOrder, checkedOutNow: boolean) => void
  setLanguage: (language: Language) => void
  setTheme: (theme: Theme) => void
}

function isOrder(value: unknown): value is OrderOut {
  return isRecord(value) && typeof value['order_id'] === 'string' && Array.isArray(value['status_history'])
}

function isOwnGroup(value: unknown): value is GroupOrder {
  return isRecord(value) && typeof value['id'] === 'string' && Array.isArray(value['items'])
}

export function applyToolResult({ name, ok, data }: ToolResultPayload, actions: AppActions): void {
  if (!ok || !isRecord(data)) {
    return
  }
  switch (name) {
    case 'update_profile':
      actions.refreshProfile()
      break
    case 'track_order':
    case 'cancel_order':
      if (isOrder(data)) {
        actions.showOrder(data)
      }
      break
    case 'start_group_order':
    case 'view_group_order':
    case 'add_to_group_order':
      if (isOwnGroup(data)) {
        actions.showGroup(data, false)
      }
      break
    case 'checkout_group_order':
      if (isOwnGroup(data['group'])) {
        actions.showGroup(data['group'], true)
      }
      break
    case 'change_app_setting':
      if (data['language'] === 'english' || data['language'] === 'hinglish') {
        actions.setLanguage(data['language'])
      }
      if (data['theme'] === 'light' || data['theme'] === 'dark') {
        actions.setTheme(data['theme'])
      }
      break
  }
}
