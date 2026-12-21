import { useCallback, useEffect, useRef, useState } from 'react'

interface SpeechAlternative {
  transcript: string
}

interface SpeechResult {
  readonly length: number
  readonly isFinal: boolean
  [index: number]: SpeechAlternative
}

interface SpeechResultList {
  readonly length: number
  [index: number]: SpeechResult
}

interface SpeechEvent {
  results: SpeechResultList
}

interface Recognition {
  lang: string
  interimResults: boolean
  continuous: boolean
  onresult: ((event: SpeechEvent) => void) | null
  onend: (() => void) | null
  onerror: (() => void) | null
  start: () => void
  stop: () => void
}

type RecognitionConstructor = new () => Recognition

function recognitionConstructor(): RecognitionConstructor | null {
  const scope = window as unknown as Record<string, unknown>
  const candidate = scope['SpeechRecognition'] ?? scope['webkitSpeechRecognition']
  return typeof candidate === 'function' ? (candidate as RecognitionConstructor) : null
}

export interface Speech {
  supported: boolean
  listening: boolean
  start: () => void
  stop: () => void
}

export function useSpeech(locale: string, onTranscript: (text: string) => void): Speech {
  const [listening, setListening] = useState(false)
  const recognition = useRef<Recognition | null>(null)
  const supported = recognitionConstructor() !== null

  useEffect(() => () => recognition.current?.stop(), [])

  const start = useCallback(() => {
    const Constructor = recognitionConstructor()
    if (!Constructor || recognition.current) {
      return
    }
    const instance = new Constructor()
    instance.lang = locale
    instance.interimResults = false
    instance.continuous = false
    instance.onresult = (event) => {
      const transcript = Array.from({ length: event.results.length }, (_, index) => event.results[index]?.[0]?.transcript ?? '')
        .join(' ')
        .trim()
      if (transcript) {
        onTranscript(transcript)
      }
    }
    const finish = () => {
      recognition.current = null
      setListening(false)
    }
    instance.onend = finish
    instance.onerror = finish
    recognition.current = instance
    setListening(true)
    try {
      instance.start()
    } catch {
      finish()
    }
  }, [locale, onTranscript])

  const stop = useCallback(() => recognition.current?.stop(), [])

  return { supported, listening, start, stop }
}
