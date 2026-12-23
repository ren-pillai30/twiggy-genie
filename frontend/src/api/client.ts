import { fetchThroughRestart } from './retry'

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown> | null

  constructor(status: number, code: string, message: string, details: Record<string, unknown> | null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

export type HttpMethod = 'GET' | 'POST' | 'PATCH' | 'DELETE'

export interface RequestOptions {
  method?: HttpMethod
  body?: unknown
  token?: string | null
  headers?: Record<string, string>
  signal?: AbortSignal
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`
}

export function buildInit(options: RequestOptions, accept: string): RequestInit {
  const headers: Record<string, string> = { Accept: accept, ...options.headers }
  if (options.token) {
    headers['Authorization'] = `Bearer ${options.token}`
  }
  const init: RequestInit = { method: options.method ?? 'GET', headers }
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(options.body)
  }
  if (options.signal) {
    init.signal = options.signal
  }
  return init
}

let onUnauthorized: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler
}

export function noteUnauthorized(response: Response, options: RequestOptions): void {
  if (response.status === 401 && options.token) {
    onUnauthorized?.()
  }
}

export async function toApiError(response: Response): Promise<ApiError> {
  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }
  if (isRecord(payload)) {
    const code = typeof payload['code'] === 'string' ? payload['code'] : 'HTTP_ERROR'
    const message =
      typeof payload['message'] === 'string' ? payload['message'] : `Request failed (${response.status})`
    const details = isRecord(payload['details']) ? payload['details'] : null
    return new ApiError(response.status, code, message, details)
  }
  return new ApiError(response.status, 'HTTP_ERROR', `Request failed (${response.status})`, null)
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const init = buildInit(options, 'application/json')
  const send = init.method === 'GET' ? fetchThroughRestart : fetch
  const response = await send(apiUrl(path), init)
  if (!response.ok) {
    noteUnauthorized(response, options)
    throw await toApiError(response)
  }
  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    throw new ApiError(response.status, 'BAD_RESPONSE', 'The server sent an unexpected response.', null)
  }
  return payload as T
}
