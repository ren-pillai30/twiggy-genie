export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'

export type OrderStatus =
  | 'PLACED'
  | 'ACCEPTED'
  | 'PREPARING'
  | 'OUT_FOR_DELIVERY'
  | 'DELIVERED'
  | 'CANCELLED'

export interface UserOut {
  id: string
  email: string
  name: string | null
  diet: Diet
  allergens: string[]
  city: string | null
  address: string | null
  budget: number | null
  is_eval: boolean
}

export interface TokenResponse {
  token: string
  token_type: string
  expires_in: number
}

export interface EvalTokenResponse {
  token: string
}

export interface CartLine {
  dish_id: string
  name: string
  unit_price: number
  quantity: number
  line_total: number
  diet_type: string
  is_jain: boolean
}

export interface CartView {
  restaurant_id: string | null
  restaurant_name: string | null
  items: CartLine[]
  item_count: number
  subtotal: number
  total_amount: number
  requires_high_value_ack: boolean
}

export interface PreviewOrderResponse {
  confirmation_id: string
  expires_at: string
  restaurant_id: string
  restaurant_name: string
  items: CartLine[]
  subtotal: number
  total_amount: number
  eta_minutes: number
  delivery_address: string | null
  requires_high_value_ack: boolean
  warning: string | null
}

export interface StatusEvent {
  status: OrderStatus
  at: string
}

export interface OrderOut {
  order_id: string
  restaurant_id: string
  restaurant_name: string
  items: CartLine[]
  subtotal: number
  total_amount: number
  status: OrderStatus
  status_history: StatusEvent[]
  placed_at: string
  eta_minutes: number
  estimated_delivery_at: string
  delivery_address: string | null
  delivery_instructions?: string | null
  can_cancel: boolean
}

export interface OrderList {
  orders: OrderOut[]
}

export interface FavoriteOut {
  restaurant_id: string
  restaurant_name: string
  city: string
  created_at: string
}

export interface FavoriteList {
  favorites: FavoriteOut[]
}

export interface FavoriteState {
  restaurant_id: string
  is_favorite: boolean
}

export type SwapKind = 'less_spicy' | 'cheaper' | 'veg'

export interface SwapOptionList {
  options: { dish_id: string; kinds: SwapKind[] }[]
}

export interface SwapResponse {
  cart: CartView
  replacement: CartLine | null
}

export interface ComboOut {
  restaurant_id: string
  restaurant_name: string
  eta_minutes: number
  items: CartLine[]
  total_amount: number
}

export interface ComboList {
  city: string | null
  open_restaurants: number
  combos: ComboOut[]
}

export interface SafetyShield {
  city: string | null
  checked_count: number
  blocked_count: number
  diet_count: number
  allergen_count: number
}

export interface UsualItem {
  dish_id: string
  name: string
  quantity: number
}

export interface UsualOrder {
  order_id: string
  restaurant_id: string
  restaurant_name: string
  order_count: number
  items: UsualItem[]
}

export interface UsualOrderList {
  usuals: UsualOrder[]
}

export interface SkippedItem {
  dish_id: string
  name: string
  code: string
  message: string
}

export interface ReorderResponse {
  cart: CartView
  added_count: number
  skipped: SkippedItem[]
}

export type WeatherMood = 'rainy' | 'hot' | 'cold' | 'pleasant'

export interface CurrentWeather {
  temperature_c: number
  condition: string
  mood: WeatherMood
}

export interface WeatherResponse {
  city: string | null
  weather: CurrentWeather | null
}

export interface GroupLine {
  participant_name: string
  dish_id: string
  dish_name: string
  quantity: number
  line_total: number
}

export interface OrderSplit {
  lines: GroupLine[]
  unassigned_total: number
}

export interface PublicGroupOrder {
  share_code: string
  restaurant_id: string
  restaurant_name: string
  status: 'OPEN' | 'CHECKED_OUT'
  items: GroupLine[]
  subtotal: number
}

export interface GroupOrder extends PublicGroupOrder {
  id: string
}

export interface PublicGroupDish {
  id: string
  name: string
  price: number
  diet_type: string
  is_jain: boolean
  category: string | null
  untrusted_vendor_description: string | null
}

export interface PublicGroupMenu {
  share_code: string
  restaurant_name: string
  status: 'OPEN' | 'CHECKED_OUT'
  dishes: PublicGroupDish[]
}

export interface ChatMessageOut {
  id: string
  role: 'user' | 'assistant' | 'tool'
  content: string
  created_at: string
}

export interface ChatMessageList {
  session_id: string
  messages: ChatMessageOut[]
}

export interface ToolResultPayload {
  id: string
  name: string
  ok: boolean
  data: unknown
  code: string | null
  message: string | null
  details: Record<string, unknown> | null
}

export interface TokenUsage {
  prompt_tokens: number
  output_tokens: number
}

export interface ChatFailure {
  code: string
  message: string
  retryable?: boolean
  retry_after?: number | null
}

export type ChatEvent =
  | { type: 'session'; data: { session_id: string } }
  | { type: 'tool_call'; data: { id: string; name: string; args: Record<string, unknown> } }
  | { type: 'tool_result'; data: ToolResultPayload }
  | { type: 'token'; data: { text: string } }
  | { type: 'cart_updated'; data: { cart: CartView } }
  | { type: 'order_placed'; data: { order: OrderOut } }
  | { type: 'error'; data: ChatFailure }
  | { type: 'waiting'; data: { seconds: number } }
  | {
      type: 'done'
      data: {
        session_id?: string
        tool_calls?: number
        awaiting_confirmation?: boolean
        usage?: TokenUsage
      }
    }

export type OrderStreamEvent =
  | { type: 'status'; data: { order_id: string; status: OrderStatus; at: string; order: OrderOut } }
  | { type: 'done'; data: { order_id: string; status: OrderStatus } }
  | { type: 'error'; data: { code: string; message: string } }

export interface RestaurantSummary {
  id: string
  name: string
  city: string
  area: string | null
  cuisines: string[]
  rating: number
  price_band: number | null
  is_open_now: boolean
  opens_at: string | null
  open_time: string | null
  close_time: string | null
  distance_km: number | null
  eta_minutes: number
  safe_dish_count: number
  min_safe_price: number | null
  untrusted_vendor_description: string | null
  vendor_text_redacted: boolean
}

export interface SearchRestaurantsResponse {
  restaurants: RestaurantSummary[]
  count: number
  applied_city: string | null
  applied_diet: Diet[]
  applied_allergen_exclusions: string[]
}

export interface MenuDish {
  id: string
  name: string
  price: number
  diet_type: string
  is_jain: boolean
  allergens: string[]
  category: string | null
  prep_time_min: number | null
  spice_level: number | null
  rating: number | null
  is_available: boolean
  safe_for_user: boolean
  blocked_reasons: string[]
  untrusted_vendor_description: string | null
  vendor_text_redacted: boolean
}

export interface MenuResponse {
  restaurant: RestaurantSummary
  dishes: MenuDish[]
  hidden_unsafe_count: number
}
