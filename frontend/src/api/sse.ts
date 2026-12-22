import { apiUrl, buildInit, noteUnauthorized, toApiError, type RequestOptions } from './client'

export interface RawSseEvent {
  event: string
  data: string
}

export class SseParser {
  private buffer = ''

  feed(chunk: string): RawSseEvent[] {
    this.buffer += chunk.replace(/\r\n?/g, '\n')
    const events: RawSseEvent[] = []
    let boundary = this.buffer.indexOf('\n\n')
    while (boundary !== -1) {
      const block = this.buffer.slice(0, boundary)
      this.buffer = this.buffer.slice(boundary + 2)
      const parsed = parseBlock(block)
      if (parsed) {
        events.push(parsed)
      }
      boundary = this.buffer.indexOf('\n\n')
    }
    return events
  }
}

function parseBlock(block: string): RawSseEvent | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line === '' || line.startsWith(':')) {
      continue
    }
    const separator = line.indexOf(':')
    const field = separator === -1 ? line : line.slice(0, separator)
    const value = separator === -1 ? '' : line.slice(separator + 1).replace(/^ /, '')
    if (field === 'event') {
      event = value
    } else if (field === 'data') {
      data.push(value)
    }
  }
  return data.length > 0 ? { event, data: data.join('\n') } : null
}

export function decodeEvent(raw: RawSseEvent): { type: string; data: unknown } | null {
  try {
    const data: unknown = JSON.parse(raw.data)
    return { type: raw.event, data }
  } catch {
    return null
  }
}

export async function streamSse(
  path: string,
  options: RequestOptions,
  onEvent: (event: { type: string; data: unknown }) => void,
): Promise<void> {
  const response = await fetch(apiUrl(path), buildInit(options, 'text/event-stream'))
  if (!response.ok) {
    noteUnauthorized(response, options)
    throw await toApiError(response)
  }
  if (!response.body) {
    return
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  const parser = new SseParser()
  for (;;) {
    const { value, done } = await reader.read()
    if (done) {
      break
    }
    for (const raw of parser.feed(value)) {
      const decoded = decodeEvent(raw)
      if (decoded) {
        onEvent(decoded)
      }
    }
  }
}
