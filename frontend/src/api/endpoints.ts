import type { Language } from '../i18n/strings'
import { ApiError, isRecord, request } from './client'
import { streamSse } from './sse'
import type {
  CartLine,
  CartView,
  ChatEvent,
  ChatMessageList,
  ComboList,
  Diet,
  EvalTokenResponse,
  FavoriteList,
  FavoriteState,
  GroupOrder,
  MenuResponse,
  OrderList,
  OrderOut,
  OrderSplit,
  OrderStreamEvent,
  PreviewOrderResponse,
  PublicGroupMenu,
  PublicGroupOrder,
  ReorderResponse,
  SafetyShield,
  SearchRestaurantsResponse,
  SwapKind,
  SwapOptionList,
  SwapResponse,
  TokenResponse,
  UserOut,
  UsualOrderList,
  WeatherResponse,
} from './types'

const CHAT_EVENTS = new Set<ChatEvent['type']>([
  'session',
  'tool_call',
  'tool_result',
  'token',
  'cart_updated',
  'order_placed',
  'waiting',
  'error',
  'done',
])
const ORDER_EVENTS = new Set<OrderStreamEvent['type']>(['status', 'done', 'error'])

export interface Preferences {
  diet: Diet
  allergens: string[]
  city: string | null
  address: string | null
  budget: number | null
}

export interface SignupInput extends Preferences {
  email: string
  password: string
  name: string | null
}

export interface RestaurantQuery {
  query: string
  diet: Diet | null
  excludeAllergens: string[]
  minRating: number | null
  maxPrice: number | null
  openNow: boolean
  favoritesOnly: boolean
  maxEta: number | null
  limit: number
}

function restaurantSearchPath(input: RestaurantQuery): string {
  const params = new URLSearchParams({ open_now: String(input.openNow), limit: String(input.limit) })
  const query = input.query.trim()
  if (query) {
    params.set('query', query.slice(0, 100))
  }
  if (input.favoritesOnly) {
    params.set('favorites_only', 'true')
  }
  if (input.diet) {
    params.set('diet', input.diet)
  }
  for (const allergen of input.excludeAllergens) {
    params.append('exclude_allergens', allergen)
  }
  if (input.minRating !== null) {
    params.set('min_rating', String(input.minRating))
  }
  if (input.maxPrice !== null) {
    params.set('max_price', String(input.maxPrice))
  }
  if (input.maxEta !== null) {
    params.set('max_eta_minutes', String(input.maxEta))
  }
  return `/api/restaurants?${params.toString()}`
}

function expectList<T extends object>(payload: T, key: keyof T & string): T {
  if (!Array.isArray(payload[key])) {
    throw new ApiError(200, 'BAD_RESPONSE', 'The server sent an unexpected response.', null)
  }
  return payload
}

export function asChatEvent(event: { type: string; data: unknown }): ChatEvent | null {
  if (!isRecord(event.data) || !CHAT_EVENTS.has(event.type as ChatEvent['type'])) {
    return null
  }
  return event as ChatEvent
}

export function asOrderEvent(event: { type: string; data: unknown }): OrderStreamEvent | null {
  if (!isRecord(event.data) || !ORDER_EVENTS.has(event.type as OrderStreamEvent['type'])) {
    return null
  }
  return event as OrderStreamEvent
}

function preferenceBody(input: Preferences): Record<string, unknown> {
  const body: Record<string, unknown> = { diet: input.diet, allergens: input.allergens }
  if (input.city) {
    body['city'] = input.city
  }
  if (input.address?.trim()) {
    body['address'] = input.address.trim()
  }
  if (input.budget !== null) {
    body['budget'] = input.budget
  }
  return body
}

export const api = {
  signup: (input: SignupInput) =>
    request<TokenResponse>('/api/auth/signup', {
      method: 'POST',
      body: {
        ...preferenceBody(input),
        email: input.email,
        password: input.password,
        ...(input.name ? { name: input.name } : {}),
      },
    }),
  login: (email: string, password: string) =>
    request<TokenResponse>('/api/auth/login', { method: 'POST', body: { email, password } }),
  guestToken: (input: Preferences) =>
    request<EvalTokenResponse>('/api/eval/token', { method: 'POST', body: preferenceBody(input) }),
  me: (token: string) => request<UserOut>('/api/auth/me', { token }),
  updateProfile: (token: string, input: Preferences & { name: string | null }) =>
    request<UserOut>('/api/auth/me', {
      method: 'PATCH',
      token,
      body: {
        name: input.name?.trim() || null,
        diet: input.diet,
        allergens: input.allergens,
        city: input.city?.trim() || null,
        address: input.address?.trim() || null,
        budget: input.budget,
      },
    }),
  searchRestaurants: (token: string, input: RestaurantQuery, signal?: AbortSignal) =>
    request<SearchRestaurantsResponse>(restaurantSearchPath(input), { token, ...(signal ? { signal } : {}) }).then(
      (payload) => expectList(payload, 'restaurants'),
    ),
  menu: (token: string, restaurantId: string, signal?: AbortSignal) =>
    request<MenuResponse>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu?include_unsafe=true`, {
      token,
      ...(signal ? { signal } : {}),
    }).then((payload) => expectList(payload, 'dishes')),
  cart: (token: string) => request<CartView>('/api/cart', { token }),
  addToCart: (token: string, dishId: string, replaceCart: boolean) =>
    request<CartView>('/api/cart/items', {
      method: 'POST',
      token,
      body: { dish_id: dishId, quantity: 1, replace_cart: replaceCart },
    }),
  setQuantity: (token: string, dishId: string, quantity: number) =>
    request<CartView>(`/api/cart/items/${encodeURIComponent(dishId)}`, {
      method: 'PATCH',
      token,
      body: { quantity },
    }),
  swapOptions: (token: string, signal: AbortSignal) =>
    request<SwapOptionList>('/api/cart/swaps', { token, signal }).then((payload) => expectList(payload, 'options')),
  swapItem: (token: string, dishId: string, kind: SwapKind) =>
    request<SwapResponse>(`/api/cart/items/${encodeURIComponent(dishId)}/swap`, {
      method: 'POST',
      token,
      body: { kind },
    }),
  combos: (token: string, budget: number, people: number) =>
    request<ComboList>(`/api/combos?${new URLSearchParams({ budget: String(budget), people: String(people) }).toString()}`, {
      token,
    }).then((payload) => expectList(payload, 'combos')),
  addCombo: (token: string, items: CartLine[], replaceCart: boolean) =>
    request<CartView>('/api/combos/cart', {
      method: 'POST',
      token,
      body: {
        items: items.map((item) => ({ dish_id: item.dish_id, quantity: item.quantity })),
        replace_cart: replaceCart,
      },
    }),
  safetyShield: (token: string, signal: AbortSignal) => request<SafetyShield>('/api/safety-shield', { token, signal }),
  clearCart: (token: string) => request<CartView>('/api/cart', { method: 'DELETE', token }),
  preview: (token: string) =>
    request<PreviewOrderResponse>('/api/orders/preview', { method: 'POST', token }),
  placeOrder: (
    token: string,
    confirmationId: string,
    confirmHighValue: boolean,
    idempotencyKey: string,
    note: string,
  ) =>
    request<OrderOut>('/api/orders', {
      method: 'POST',
      token,
      body: {
        confirmation_id: confirmationId,
        confirm_high_value: confirmHighValue,
        ...(note ? { delivery_instructions: note } : {}),
      },
      headers: { 'Idempotency-Key': idempotencyKey },
    }),
  orders: (token: string, signal: AbortSignal) => request<OrderList>('/api/orders?limit=50', { token, signal }),
  favorites: (token: string, signal: AbortSignal) =>
    request<FavoriteList>('/api/favorites', { token, signal }).then((payload) => expectList(payload, 'favorites')),
  setFavorite: (token: string, restaurantId: string, saved: boolean) =>
    request<FavoriteState>(`/api/favorites/${encodeURIComponent(restaurantId)}`, {
      method: saved ? 'POST' : 'DELETE',
      token,
    }),
  usualOrders: (token: string, signal: AbortSignal) =>
    request<UsualOrderList>('/api/orders/usual', { token, signal }).then((payload) => expectList(payload, 'usuals')),
  reorder: (token: string, orderId: string, replaceCart: boolean) =>
    request<ReorderResponse>(`/api/orders/${encodeURIComponent(orderId)}/reorder`, {
      method: 'POST',
      token,
      body: { replace_cart: replaceCart },
    }),
  weather: (token: string, signal: AbortSignal) => request<WeatherResponse>('/api/weather', { token, signal }),
  orderSplit: (token: string, orderId: string, signal: AbortSignal) =>
    request<OrderSplit>(`/api/orders/${encodeURIComponent(orderId)}/split`, { token, signal }).then((payload) =>
      expectList(payload, 'lines'),
    ),
  cancelOrder: (token: string, orderId: string) =>
    request<OrderOut>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, {
      method: 'POST',
      token,
    }),
  sessionMessages: (token: string, sessionId: string) =>
    request<ChatMessageList>(`/api/chat/sessions/${encodeURIComponent(sessionId)}/messages`, {
      token,
    }),
  createGroup: (token: string, restaurantId: string) =>
    request<GroupOrder>('/api/group-orders', {
      method: 'POST',
      token,
      body: { restaurant_id: restaurantId },
    }),
  group: (token: string, groupId: string) =>
    request<GroupOrder>(`/api/group-orders/${encodeURIComponent(groupId)}`, { token }),
  checkoutGroup: (token: string, groupId: string) =>
    request<CartView>(`/api/group-orders/${encodeURIComponent(groupId)}/checkout`, {
      method: 'POST',
      token,
    }),
  publicGroup: (code: string) =>
    request<PublicGroupOrder>(`/api/public/group-orders/${encodeURIComponent(code)}`),
  publicGroupMenu: (code: string) =>
    request<PublicGroupMenu>(`/api/public/group-orders/${encodeURIComponent(code)}/menu`),
  addGroupItem: (code: string, participantName: string, dishId: string, quantity: number) =>
    request<PublicGroupOrder>(`/api/public/group-orders/${encodeURIComponent(code)}/items`, {
      method: 'POST',
      body: { participant_name: participantName, dish_id: dishId, quantity },
    }),
  chat: (
    token: string,
    message: string,
    sessionId: string | null,
    language: Language,
    signal: AbortSignal,
    onEvent: (event: ChatEvent) => void,
  ) =>
    streamSse(
      '/api/chat',
      { method: 'POST', token, signal, body: { message, language, ...(sessionId ? { session_id: sessionId } : {}) } },
      (raw) => {
        const event = asChatEvent(raw)
        if (event) {
          onEvent(event)
        }
      },
    ),
  orderEvents: (
    token: string,
    orderId: string,
    signal: AbortSignal,
    onEvent: (event: OrderStreamEvent) => void,
  ) =>
    streamSse(`/api/orders/${encodeURIComponent(orderId)}/events`, { token, signal }, (raw) => {
      const event = asOrderEvent(raw)
      if (event) {
        onEvent(event)
      }
    }),
}
