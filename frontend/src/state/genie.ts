import type {
  CartView,
  ChatEvent,
  ChatFailure,
  OrderOut,
  PreviewOrderResponse,
  TokenUsage,
} from '../api/types'

export interface ChatEntry {
  id: string
  role: 'user' | 'assistant' | 'notice'
  text: string
  tone: 'normal' | 'error'
  retryText?: string
  retryAfter?: number
}

export interface TraceEntry {
  id: string
  name: string
  args: Record<string, unknown>
  status: 'running' | 'ok' | 'error'
  code: string | null
  message: string | null
  startedAt: number
  durationMs: number | null
}

export type GenieActivity = { kind: 'connecting' } | { kind: 'thinking' } | { kind: 'waiting'; seconds: number } | { kind: 'tool'; name: string }

export interface GenieState {
  sessionId: string | null
  entries: ChatEntry[]
  trace: TraceEntry[]
  cart: CartView | null
  cartLoading: boolean
  preview: PreviewOrderResponse | null
  deliveryNote: string
  favoriteEdits: number
  order: OrderOut | null
  streaming: boolean
  activity: GenieActivity | null
  usage: TokenUsage
  turnUsage: TokenUsage
}

export type GenieAction =
  | { type: 'user_message'; id: string; replyId: string; text: string }
  | { type: 'retry_message'; noticeId: string; replyId: string }
  | { type: 'stream_event'; event: ChatEvent; at: number }
  | { type: 'stream_end' }
  | { type: 'notice'; id: string; text: string; tone: ChatEntry['tone']; retryText?: string }
  | { type: 'cart_loaded'; cart: CartView }
  | { type: 'cart_failed' }
  | { type: 'preview_loaded'; preview: PreviewOrderResponse }
  | { type: 'preview_cleared' }
  | { type: 'order_set'; order: OrderOut }
  | { type: 'order_confirmed'; order: OrderOut }
  | { type: 'reset' }

const FAVORITE_EDITS = new Set(['add_favorite', 'remove_favorite'])
const NO_USAGE: TokenUsage = { prompt_tokens: 0, output_tokens: 0 }

export const initialGenieState: GenieState = {
  sessionId: null,
  entries: [],
  trace: [],
  cart: null,
  cartLoading: true,
  preview: null,
  deliveryNote: '',
  favoriteEdits: 0,
  order: null,
  streaming: false,
  activity: null,
  usage: NO_USAGE,
  turnUsage: NO_USAGE,
}

function isPreview(value: unknown): value is PreviewOrderResponse {
  return (
    typeof value === 'object' &&
    value !== null &&
    'confirmation_id' in value &&
    'items' in value &&
    'total_amount' in value
  )
}

function noteFrom(value: unknown): string {
  return typeof value === 'object' &&
    value !== null &&
    'delivery_instructions' in value &&
    typeof value.delivery_instructions === 'string'
    ? value.delivery_instructions
    : ''
}

function appendToReply(entries: ChatEntry[], text: string): ChatEntry[] {
  const last = entries.at(-1)
  if (last && last.role === 'assistant') {
    return [...entries.slice(0, -1), { ...last, text: last.text + text }]
  }
  return [...entries, { id: `reply-${entries.length}`, role: 'assistant', text, tone: 'normal' }]
}

function failureNotice(entries: ChatEntry[], failure: ChatFailure): ChatEntry {
  const asked = failure.retryable ? entries.findLast((entry) => entry.role === 'user') : undefined
  return {
    id: `error-${entries.length}`,
    role: 'notice',
    text: failure.message,
    tone: 'error',
    ...(asked ? { retryText: asked.text } : {}),
    ...(failure.retry_after ? { retryAfter: failure.retry_after } : {}),
  }
}

function withoutRetry(entries: ChatEntry[]): ChatEntry[] {
  return entries.map(({ id, role, text, tone }) => ({ id, role, text, tone }))
}

function withoutFailedReply(entries: ChatEntry[], noticeId: string): ChatEntry[] {
  const asked = entries.findLastIndex((entry) => entry.role === 'user')
  return entries.filter((entry, index) => index <= asked || (entry.role !== 'assistant' && entry.id !== noticeId))
}

function applyEvent(state: GenieState, event: ChatEvent, at: number): GenieState {
  switch (event.type) {
    case 'session':
      return { ...state, sessionId: event.data.session_id, activity: { kind: 'thinking' } }
    case 'waiting':
      return { ...state, activity: { kind: 'waiting', seconds: event.data.seconds } }
    case 'token':
      return { ...state, activity: null, entries: appendToReply(state.entries, event.data.text) }
    case 'tool_call':
      return {
        ...state,
        activity: { kind: 'tool', name: event.data.name },
        trace: [
          ...state.trace,
          {
            id: event.data.id,
            name: event.data.name,
            args: event.data.args,
            status: 'running',
            code: null,
            message: null,
            startedAt: at,
            durationMs: null,
          },
        ],
      }
    case 'tool_result': {
      const index = state.trace.findLastIndex(
        (entry) => entry.id === event.data.id && entry.status === 'running',
      )
      const trace = state.trace.map((entry, position) =>
        position === index
          ? {
              ...entry,
              status: event.data.ok ? ('ok' as const) : ('error' as const),
              code: event.data.code,
              message: event.data.message,
              durationMs: Math.max(0, Math.round(at - entry.startedAt)),
            }
          : entry,
      )
      const preview =
        event.data.name === 'preview_order' && event.data.ok && isPreview(event.data.data)
          ? event.data.data
          : state.preview
      const { name, ok, data } = event.data
      return {
        ...state,
        activity: { kind: 'thinking' },
        trace,
        preview,
        deliveryNote: ok && name === 'set_delivery_instructions' ? noteFrom(data) : state.deliveryNote,
        favoriteEdits: state.favoriteEdits + (ok && FAVORITE_EDITS.has(name) ? 1 : 0),
      }
    }
    case 'cart_updated':
      return { ...state, cart: event.data.cart, cartLoading: false, preview: null }
    case 'order_placed':
      return { ...state, order: event.data.order, preview: null, deliveryNote: '' }
    case 'error':
      return {
        ...state,
        entries: [
          ...state.entries,
          failureNotice(state.entries, event.data),
        ],
      }
    case 'done': {
      const usage = event.data.usage
      return {
        ...state,
        sessionId: event.data.session_id ?? state.sessionId,
        usage: usage
          ? {
              prompt_tokens: state.usage.prompt_tokens + usage.prompt_tokens,
              output_tokens: state.usage.output_tokens + usage.output_tokens,
            }
          : state.usage,
        turnUsage: usage ?? NO_USAGE,
      }
    }
  }
}

export function genieReducer(state: GenieState, action: GenieAction): GenieState {
  switch (action.type) {
    case 'user_message':
      return {
        ...state,
        streaming: true,
        activity: { kind: 'connecting' },
        entries: [
          ...withoutRetry(state.entries),
          { id: action.id, role: 'user', text: action.text, tone: 'normal' },
          { id: action.replyId, role: 'assistant', text: '', tone: 'normal' },
        ],
      }
    case 'retry_message':
      return {
        ...state,
        streaming: true,
        activity: { kind: 'connecting' },
        entries: [
          ...withoutFailedReply(state.entries, action.noticeId),
          { id: action.replyId, role: 'assistant', text: '', tone: 'normal' },
        ],
      }
    case 'stream_event':
      return applyEvent(state, action.event, action.at)
    case 'stream_end':
      return {
        ...state,
        streaming: false,
        activity: null,
        entries: state.entries.filter((entry) => entry.role !== 'assistant' || entry.text !== ''),
        trace: state.trace.map((entry) =>
          entry.status === 'running' ? { ...entry, status: 'error', code: 'INTERRUPTED' } : entry,
        ),
      }
    case 'notice':
      return {
        ...state,
        entries: [
          ...state.entries,
          {
            id: action.id,
            role: 'notice',
            text: action.text,
            tone: action.tone,
            ...(action.retryText === undefined ? {} : { retryText: action.retryText }),
          },
        ],
      }
    case 'cart_loaded':
      return { ...state, cart: action.cart, cartLoading: false }
    case 'cart_failed':
      return { ...state, cartLoading: false }
    case 'preview_loaded':
      return { ...state, preview: action.preview }
    case 'preview_cleared':
      return { ...state, preview: null }
    case 'order_set':
      return { ...state, order: action.order }
    case 'order_confirmed':
      return { ...state, order: action.order, preview: null, deliveryNote: '' }
    case 'reset':
      return initialGenieState
  }
}
