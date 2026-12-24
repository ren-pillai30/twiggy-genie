import { describe, expect, it } from 'vitest'
import type { CartView, ChatEvent, OrderOut, PreviewOrderResponse } from '../api/types'
import { genieReducer, initialGenieState, type GenieState } from './genie'

const cart: CartView = {
  restaurant_id: 'r1',
  restaurant_name: 'Kitchen',
  items: [
    { dish_id: 'd1', name: 'Thali', unit_price: 250, quantity: 2, line_total: 500, diet_type: 'veg', is_jain: false },
  ],
  item_count: 2,
  subtotal: 500,
  total_amount: 500,
  requires_high_value_ack: false,
}

const preview: PreviewOrderResponse = {
  confirmation_id: 'c1',
  expires_at: '2026-01-01T10:00:00Z',
  restaurant_id: 'r1',
  restaurant_name: 'Kitchen',
  items: cart.items,
  subtotal: 500,
  total_amount: 500,
  eta_minutes: 30,
  delivery_address: null,
  requires_high_value_ack: false,
  warning: null,
}

function run(events: ChatEvent[], start: GenieState = initialGenieState): GenieState {
  return events.reduce(
    (state, event, index) => genieReducer(state, { type: 'stream_event', event, at: index * 10 }),
    genieReducer(start, { type: 'user_message', id: 'u1', replyId: 'a1', text: 'thali please' }),
  )
}

describe('genieReducer', () => {
  it('streams tokens into one reply and records the session', () => {
    const state = run([
      { type: 'session', data: { session_id: 's1' } },
      { type: 'token', data: { text: 'Na' } },
      { type: 'token', data: { text: 'maste' } },
    ])
    expect(state.sessionId).toBe('s1')
    expect(state.entries.map((entry) => [entry.role, entry.text])).toEqual([
      ['user', 'thali please'],
      ['assistant', 'Namaste'],
    ])
  })

  it('reports what Genie is doing until the reply starts', () => {
    const call: ChatEvent = { type: 'tool_call', data: { id: 't1', name: 'get_menu', args: {} } }
    const result: ChatEvent = {
      type: 'tool_result',
      data: { id: 't1', name: 'get_menu', ok: true, data: null, code: null, message: null, details: null },
    }
    const session: ChatEvent = { type: 'session', data: { session_id: 's1' } }
    expect(run([]).activity).toEqual({ kind: 'connecting' })
    expect(run([session]).activity).toEqual({ kind: 'thinking' })
    expect(run([session, call]).activity).toEqual({ kind: 'tool', name: 'get_menu' })
    expect(run([session, call, result]).activity).toEqual({ kind: 'thinking' })
    expect(run([session, call, result, { type: 'token', data: { text: 'Hi' } }]).activity).toBeNull()
    expect(genieReducer(run([session, call]), { type: 'stream_end' }).activity).toBeNull()
  })

  it('traces tool calls with duration and errors', () => {
    const state = run([
      { type: 'tool_call', data: { id: 't1', name: 'add_to_cart', args: { dish_id: 'd1' } } },
      {
        type: 'tool_result',
        data: { id: 't1', name: 'add_to_cart', ok: false, data: null, code: 'DIET_VIOLATION', message: 'No', details: null },
      },
    ])
    expect(state.trace).toEqual([
      expect.objectContaining({ name: 'add_to_cart', status: 'error', code: 'DIET_VIOLATION', durationMs: 10 }),
    ])
  })

  it('captures preview, clears it on cart change, and sets the placed order', () => {
    const previewed = run([
      { type: 'tool_call', data: { id: 't1', name: 'preview_order', args: {} } },
      {
        type: 'tool_result',
        data: { id: 't1', name: 'preview_order', ok: true, data: preview, code: null, message: null, details: null },
      },
    ])
    expect(previewed.preview?.confirmation_id).toBe('c1')
    const edited = genieReducer(previewed, {
      type: 'stream_event',
      event: { type: 'cart_updated', data: { cart } },
      at: 50,
    })
    expect(edited.preview).toBeNull()
    expect(edited.cart).toEqual(cart)
    const order = { order_id: 'o1', status: 'PLACED' } as OrderOut
    const placed = genieReducer(previewed, {
      type: 'stream_event',
      event: { type: 'order_placed', data: { order } },
      at: 60,
    })
    expect(placed.order?.order_id).toBe('o1')
    expect(placed.preview).toBeNull()
  })

  it('keeps the delivery note until the order is placed and counts favorite edits', () => {
    const result = (name: string, ok: boolean, data: unknown) => ({
      type: 'tool_result' as const,
      data: { id: name, name, ok, data, code: null, message: null, details: null },
    })
    const state = run([
      result('set_delivery_instructions', true, { delivery_instructions: 'Ring twice' }),
      result('add_favorite', true, { restaurant_id: 'r1', is_favorite: true }),
      result('add_favorite', false, null),
    ])
    expect(state.deliveryNote).toBe('Ring twice')
    expect(state.favoriteEdits).toBe(1)
    const order = { order_id: 'o1', status: 'PLACED' } as OrderOut
    expect(genieReducer(state, { type: 'order_set', order }).deliveryNote).toBe('Ring twice')
    expect(genieReducer(state, { type: 'order_confirmed', order }).deliveryNote).toBe('')
    const cleared = run([result('set_delivery_instructions', true, { delivery_instructions: null })])
    expect(cleared.deliveryNote).toBe('')
  })

  it('drops empty replies and interrupts running tools when the stream ends', () => {
    const state = genieReducer(
      run([{ type: 'tool_call', data: { id: 't1', name: 'view_cart', args: {} } }]),
      { type: 'stream_end' },
    )
    expect(state.streaming).toBe(false)
    expect(state.entries.map((entry) => entry.role)).toEqual(['user'])
    expect(state.trace[0]?.code).toBe('INTERRUPTED')
  })

  it('accumulates token usage across turns', () => {
    const done: ChatEvent = { type: 'done', data: { usage: { prompt_tokens: 100, output_tokens: 10 } } }
    const twice = run([done], run([done]))
    expect(twice.usage).toEqual({ prompt_tokens: 200, output_tokens: 20 })
    expect(twice.turnUsage).toEqual({ prompt_tokens: 100, output_tokens: 10 })
  })
})
