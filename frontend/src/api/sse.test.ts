import { describe, expect, it } from 'vitest'
import { asChatEvent } from './endpoints'
import { decodeEvent, SseParser } from './sse'

describe('SseParser', () => {
  it('parses events split across chunks and skips pings', () => {
    const parser = new SseParser()
    expect(parser.feed('event: token\ndata: {"te')).toEqual([])
    expect(parser.feed('xt":"Hi"}\n\n: ping\n\nevent: done\r\ndata: {}\r\n\r\n')).toEqual([
      { event: 'token', data: '{"text":"Hi"}' },
      { event: 'done', data: '{}' },
    ])
  })

  it('joins multi-line data fields', () => {
    const parser = new SseParser()
    expect(parser.feed('event: x\ndata: a\ndata: b\n\n')).toEqual([{ event: 'x', data: 'a\nb' }])
  })

  it('ignores malformed json and unknown event types', () => {
    expect(decodeEvent({ event: 'token', data: '{oops' })).toBeNull()
    expect(asChatEvent({ type: 'surprise', data: {} })).toBeNull()
    expect(asChatEvent({ type: 'token', data: 'not an object' })).toBeNull()
    expect(asChatEvent({ type: 'token', data: { text: 'ok' } })).toEqual({ type: 'token', data: { text: 'ok' } })
  })
})
